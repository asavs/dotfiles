#!/bin/sh
# Draft Linux VM setup script (run as admin with sudo; not yet verified end-to-end
# on a fresh VM). Keeps admin for plain Linux maintenance (no Donna on admin),
# creates non-sudo /home/<username>, applies system-wide VM memory caps using
# root-owned logic only, and installs OMP + Donna into /home/<username>.
set -eu

DRY_RUN=0
USERNAME=""
REPO="${DONNA_DOTFILES_REPO:-asavs}"

usage() {
  echo "Usage: setup-vm-user.sh [--dry-run] <username>" >&2
  exit 2
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage ;;
    -*) usage ;;
    *)
      [ -z "$USERNAME" ] || usage
      USERNAME="$1"
      shift
      ;;
  esac
done

[ -n "$USERNAME" ] || usage

case "$USERNAME" in
  root|admin|ubuntu|ec2-user|opc|debian|nobody|daemon)
    echo "setup-vm-user: refuse reserved system/admin account '$USERNAME'; pick an everyday username (for example: asa)." >&2
    exit 2
    ;;
esac

if ! printf '%s' "$USERNAME" | grep -Eq '^[a-z_][a-z0-9_-]{0,31}$'; then
  echo "setup-vm-user: invalid Linux username '$USERNAME' (use lowercase letters, digits, _ or -)." >&2
  exit 2
fi

if ! printf '%s' "$REPO" | grep -Eq '^[A-Za-z0-9._/-]+$'; then
  echo "setup-vm-user: invalid dotfiles repository '$REPO'." >&2
  exit 2
fi

if [ "$DRY_RUN" -eq 1 ]; then
  echo "dry-run: user=$USERNAME home=/home/$USERNAME sudo=no repo=$REPO"
  echo "dry-run: dirs=/home/$USERNAME/{Downloads,Documents,Projects,biograph}"
  echo "dry-run: memory-cap=/etc/systemd/user/tern-remote.service.d/50-memory.conf (root-owned, inline)"
  echo "dry-run: install=omp + chezmoi init --apply --use-builtin-git=true $REPO (as $USERNAME)"
  exit 0
fi

if [ "$(uname -s)" != "Linux" ]; then
  echo "setup-vm-user: Linux hosts only." >&2
  exit 1
fi

if [ "$(id -u)" -ne 0 ]; then
  echo "setup-vm-user: run with sudo from your admin account." >&2
  exit 1
fi

clamp() {
  val="$1"; lo="$2"; hi="$3"
  [ "$val" -lt "$lo" ] && val="$lo"
  [ "$val" -gt "$hi" ] && val="$hi"
  echo "$val"
}

harden_vm_memory_as_root() {
  total_mb=$(awk '/^MemTotal:/ {print int($2/1024)}' /proc/meminfo)
  [ -n "$total_mb" ] && [ "$total_mb" -ge 256 ] || return 0
  zram_mb=$(clamp $((total_mb / 3)) 512 4096)
  tern_mem_mb=$(clamp $((total_mb * 50 / 100)) 512 $((total_mb - 256)))
  tern_swap_mb=$(clamp $((zram_mb / 2)) 256 2048)
  if [ "$total_mb" -ge 4096 ]; then
    slice_min_mb=384; ts_min_mb=128; ssh_min_mb=64
  else
    slice_min_mb=192; ts_min_mb=64; ssh_min_mb=32
  fi

  if command -v apt-get >/dev/null 2>&1; then
    dpkg -s systemd-zram-generator >/dev/null 2>&1 ||
      DEBIAN_FRONTEND=noninteractive apt-get install -y -q systemd-zram-generator
  fi
  install -D -m 644 /dev/stdin /etc/systemd/zram-generator.conf <<CONF
[zram0]
zram-size = ${zram_mb}
compression-algorithm = zstd
CONF
  install -D -m 644 /dev/stdin /etc/systemd/user/tern-remote.service.d/50-memory.conf <<CONF
[Service]
MemoryMax=${tern_mem_mb}M
MemorySwapMax=${tern_swap_mb}M
OOMPolicy=continue
CONF
  install -D -m 644 /dev/stdin /etc/systemd/system/system.slice.d/50-memory.conf <<CONF
[Slice]
MemoryMin=${slice_min_mb}M
CONF
  if systemctl cat tailscaled.service >/dev/null 2>&1; then
    install -D -m 644 /dev/stdin /etc/systemd/system/tailscaled.service.d/50-memory.conf <<CONF
[Service]
MemoryMin=${ts_min_mb}M
OOMScoreAdjust=-500
CONF
  fi
  if systemctl cat ssh.service >/dev/null 2>&1; then
    install -D -m 644 /dev/stdin /etc/systemd/system/ssh.service.d/50-memory.conf <<CONF
[Service]
MemoryMin=${ssh_min_mb}M
CONF
  fi
  systemctl daemon-reload
  systemctl start systemd-zram-setup@zram0.service 2>/dev/null || true
}

# 1. Create non-sudo everyday account if missing.
if ! id -u "$USERNAME" >/dev/null 2>&1; then
  useradd -m -s /bin/bash "$USERNAME"
  chmod 750 "/home/$USERNAME"
fi

# 2. Keep user services (like tern-remote) alive after disconnect.
if command -v loginctl >/dev/null 2>&1; then
  loginctl enable-linger "$USERNAME" >/dev/null 2>&1 || true
fi

# 3. Copy admin's SSH authorized_keys if the new user does not have any yet.
ADMIN_USER="${SUDO_USER:-}"
if [ -n "$ADMIN_USER" ] && [ "$ADMIN_USER" != "$USERNAME" ]; then
  ADMIN_HOME=$(getent passwd "$ADMIN_USER" | cut -d: -f6 || true)
  if [ -n "$ADMIN_HOME" ] && [ -f "$ADMIN_HOME/.ssh/authorized_keys" ] && [ ! -e "/home/$USERNAME/.ssh/authorized_keys" ]; then
    install -d -m 700 -o "$USERNAME" -g "$USERNAME" "/home/$USERNAME/.ssh"
    install -m 600 -o "$USERNAME" -g "$USERNAME" "$ADMIN_HOME/.ssh/authorized_keys" "/home/$USERNAME/.ssh/authorized_keys"
  fi
fi

# 4. Seed standard Unix folders inside /home/<username>.
for dir in Downloads Documents Projects; do
  install -d -m 700 -o "$USERNAME" -g "$USERNAME" "/home/$USERNAME/$dir"
done

# 5. Apply system-wide VM memory caps strictly from root-owned logic above (never exec user files as root).
harden_vm_memory_as_root

# 6. Install OMP and Donna dotfiles strictly inside /home/<username> (never admin).
su - "$USERNAME" -c "
  set -eu
  if [ -e \"\$HOME/.config/chezmoi\" ] || [ -e \"\$HOME/.local/share/chezmoi/.git\" ]; then
    echo 'chezmoi is already set up for $USERNAME; skipping init.'
  else
    curl -fsSL https://omp.sh/install | sh
    sh -c \"\$(curl -fsSL https://get.chezmoi.io)\" -- -b \"\$HOME/.local/bin\" init --apply --use-builtin-git=true '$REPO'
  fi
"

echo ""
echo "Done. Account '$USERNAME' is ready (no sudo; admin stays plain maintenance)."
echo "Next: connect as $USERNAME (for example: tern remote attach $USERNAME@$(hostname)) and type omp."

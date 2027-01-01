#!/bin/sh
# One-paste fresh Linux VM setup (run as admin with sudo).
# Keeps admin strictly for plain Linux maintenance (no Donna on admin).
# Creates a non-sudo everyday account /home/<username>, applies system-wide VM
# memory caps, and installs OMP + Donna (asavs/dotfiles) into /home/<username>.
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

if [ "$DRY_RUN" -eq 1 ]; then
  echo "dry-run: user=$USERNAME home=/home/$USERNAME sudo=no repo=$REPO"
  echo "dry-run: dirs=/home/$USERNAME/{Downloads,Documents,Projects,biograph}"
  echo "dry-run: memory-cap=/etc/systemd/user/tern-remote.service.d/50-memory.conf"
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

# 5. Install OMP and Donna dotfiles strictly inside /home/<username> (never admin).
su - "$USERNAME" -c "
  set -eu
  if [ -e \"\$HOME/.config/chezmoi\" ] || [ -e \"\$HOME/.local/share/chezmoi/.git\" ]; then
    echo 'chezmoi is already set up for $USERNAME; skipping init.'
  else
    curl -fsSL https://omp.sh/install | sh
    sh -c \"\$(curl -fsSL https://get.chezmoi.io)\" -- -b \"\$HOME/.local/bin\" init --apply --use-builtin-git=true '$REPO'
  fi
"

# 6. Apply system-wide VM memory caps (zram + /etc/systemd/user/tern-remote.service.d/).
HARDEN="/home/$USERNAME/.local/bin/harden-vm-memory"
if [ -x "$HARDEN" ]; then
  "$HARDEN"
fi

echo ""
echo "Done. Account '$USERNAME' is ready (no sudo; admin stays plain maintenance)."
echo "Next: connect as $USERNAME (for example: tern remote attach $USERNAME@$(hostname)) and type omp."

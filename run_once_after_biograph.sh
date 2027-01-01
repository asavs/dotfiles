#!/bin/sh
# Initialize ~/biograph as a local Git repository so the Biographer has revision
# history and can run as a persistent manager via `lead biograph`.
[ -d "$HOME/biograph" ] || exit 0
[ -e "$HOME/biograph/.git" ] && exit 0
command -v git >/dev/null 2>&1 || exit 0
git -C "$HOME/biograph" init -q >/dev/null 2>&1 || true

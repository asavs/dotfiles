#!/bin/sh
# Initialize ~/biograph as a local Git repository so the Biographer has revision
# history and can run as a persistent manager via `lead biograph`.
set -eu
bio="$HOME/biograph"
[ -d "$bio" ] && [ ! -L "$bio" ] && [ ! -L "$bio/.git" ] || exit 0
unset GIT_DIR GIT_WORK_TREE GIT_COMMON_DIR
if [ ! -e "$bio/.git" ]; then
    git -C "$bio" init -q
fi
# Respect a configured identity. Keep missing fields local to this wiki.
git -C "$bio" config --get user.name >/dev/null ||
    git -C "$bio" config --local user.name "Biographer"
git -C "$bio" config --get user.email >/dev/null ||
    git -C "$bio" config --local user.email "biographer@localhost"

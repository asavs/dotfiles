#!/bin/sh
# OMP's Python tool and the lead command need Python 3.8 or newer.
export PATH="$HOME/.local/bin:$PATH"

works() {
    python=$(command -v python3) || return 1
    # A new Mac's /usr/bin/python3 is a placeholder until Apple's developer tools are installed.
    if [ "$(uname)" = Darwin ] && [ "$python" = /usr/bin/python3 ]; then
        xcode-select -p >/dev/null 2>&1 || return 1
    fi
    "$python" -c 'import sys; sys.exit(sys.version_info < (3, 8))' 2>/dev/null
}

works && exit 0
echo "Installing Python..."
curl -LsSf https://astral.sh/uv/install.sh | UV_NO_MODIFY_PATH=1 sh >/dev/null 2>&1
uv python install --quiet --default 2>/dev/null
# Donna can start without it, so don't stop the setup.
works || echo "Python didn't install. Donna will start, but she can't open managers until it does."

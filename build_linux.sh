#!/usr/bin/env bash
# Builds the Linux version of the game: Chess-linux-<cpu>.tar.gz
# Run on a Linux computer (Ubuntu, Mint, Fedora, ...) from the chess folder:
#     bash build_linux.sh
# Build on an older Linux if you can (e.g. Ubuntu 22.04): the program then also runs
# on newer ones, but a program built on a very new Linux may not run on older ones.
set -e
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"
if ! command -v "$PY" >/dev/null; then
    echo "Python 3 is not installed. On Ubuntu/Mint: sudo apt install python3 python3-venv"
    exit 1
fi

if [ ! -x .venv-linux/bin/python ]; then
    echo "Setting up a Python environment in .venv-linux ..."
    "$PY" -m venv .venv-linux || {
        echo "Could not create it. On Ubuntu/Mint run: sudo apt install python3-venv"
        exit 1
    }
fi

.venv-linux/bin/python -m pip install --upgrade pip
.venv-linux/bin/python -m pip install ursina pyinstaller
.venv-linux/bin/python build_exe.py "$@"

ARCHIVE="Chess-linux-$(uname -m).tar.gz"
tar -czf "$ARCHIVE" -C dist Chess
echo
echo "Done!  Send this file:  $ARCHIVE"
echo "To play, the other person runs:"
echo "    tar -xzf $ARCHIVE && ./Chess"

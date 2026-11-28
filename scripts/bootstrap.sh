#!/bin/sh
# Portable POSIX entry point: offer a compatible interpreter if one is not already installed.
set -eu
cd "$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
find_python() {
    for candidate in python3.13 python3.12 python3 python; do
        if command -v "$candidate" >/dev/null 2>&1 &&
           "$candidate" -c 'import sys; assert sys.version_info >= (3,12)' >/dev/null 2>&1; then
            command -v "$candidate"
            return 0
        fi
    done
    if command -v brew >/dev/null 2>&1; then
        candidate="$(brew --prefix python@3.12 2>/dev/null || true)/bin/python3.12"
        if [ -x "$candidate" ]; then
            printf '%s\n' "$candidate"
            return 0
        fi
    fi
    return 1
}
if ! PYTHON=$(find_python); then
    case "$(uname -s)" in
        Darwin)
            command -v brew >/dev/null 2>&1 || { echo 'Install Python 3.12+ from python.org or Homebrew.' >&2; exit 1; }
            set -- brew install python@3.12 ;;
        Linux)
            if command -v apt-get >/dev/null 2>&1; then set -- apt-get install -y python3 python3-venv
            elif command -v dnf >/dev/null 2>&1; then set -- dnf install -y python3.12
            elif command -v pacman >/dev/null 2>&1; then set -- pacman -S --needed python
            elif command -v zypper >/dev/null 2>&1; then set -- zypper install python312
            elif command -v apk >/dev/null 2>&1; then set -- apk add python3 py3-pip
            else echo 'Install Python 3.12+ using your distribution package manager.' >&2; exit 1; fi
            if [ "$(id -u)" != 0 ]; then
                command -v sudo >/dev/null 2>&1 || { echo 'Package installation requires administrator access.' >&2; exit 1; }
                set -- sudo "$@"
            fi ;;
        FreeBSD)
            set -- pkg install -y python312
            if [ "$(id -u)" != 0 ]; then
                command -v sudo >/dev/null 2>&1 || { echo 'Package installation requires administrator access.' >&2; exit 1; }
                set -- sudo "$@"
            fi ;;
        *) echo 'Install Python 3.12+ from python.org, then rerun the bootstrap.' >&2; exit 1 ;;
    esac
    printf 'Proposed Python installation:'; printf ' %s' "$@"; printf '\n'
    if [ "${PYTHON_INSTALL_APPROVED:-0}" != 1 ]; then
        [ -t 0 ] || { echo 'Approval required. Set PYTHON_INSTALL_APPROVED=1 after reviewing.' >&2; exit 1; }
        printf 'Proceed? [y/N] '; read -r answer
        case "$answer" in y|Y|yes|YES) ;; *) exit 1 ;; esac
    fi
    "$@"
    PYTHON=$(find_python) || { echo 'Python 3.12+ still unavailable; install a compatible interpreter manually.' >&2; exit 1; }
fi
exec "$PYTHON" scripts/bootstrap.py run

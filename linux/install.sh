#!/bin/sh
# 명언알림 Linux install — Python 3.8 이상과 tkinter 가 필요합니다.
set -eu
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
script="$here/quote_popup.py"
[ -f "$script" ] || script="$here/../quote_popup.py"
for py in python3 python; do
    if command -v "$py" >/dev/null 2>&1 && "$py" -c 'import sys, tkinter; sys.exit(sys.version_info < (3, 8))' >/dev/null 2>&1; then
        exec "$py" "$script" install "$@"
    fi
done
echo 'Python 3.8 이상과 tkinter 가 필요합니다.' >&2
echo '  Debian/Ubuntu: sudo apt install python3 python3-tk' >&2
echo '  Fedora:        sudo dnf install python3 python3-tkinter' >&2
echo '  Arch:          sudo pacman -S python tk' >&2
exit 1

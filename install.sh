#!/bin/zsh
set -eu
SRC="$(cd "$(dirname "$0")" && pwd)"
source "$SRC/common.sh"
if (( $# > 2 )); then
    print -u2 '사용법: ./install.sh [간격(분)] [표시 시간(초)]'
    exit 2
fi
if [[ -e "$CLI_LINK" || -L "$CLI_LINK" ]]; then
    if [[ ! -L "$CLI_LINK" || "$(readlink "$CLI_LINK")" != "$CLI_TARGET" ]]; then
        print -u2 "기존 qp 명령을 보호하기 위해 설치를 중단했습니다: $CLI_LINK"
        exit 1
    fi
fi
interval="${1:-$DEFAULT_INTERVAL}"
duration="${2:-7}"
if (( $# == 0 )) && [[ -f "$PLIST" ]]; then
    interval="$(plutil -extract ProgramArguments.3 raw "$PLIST" 2>/dev/null)" || interval="$DEFAULT_INTERVAL"
    duration="$(plutil -extract ProgramArguments.4 raw "$PLIST" 2>/dev/null)" || duration=7
fi
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
prepare_binary "$tmp/QuotePopup"
if ! "$tmp/QuotePopup" --validate-settings "$interval" "$duration"; then
    print -u2 '간격(분)은 0 초과 1440 이하, 표시 시간(초)은 0 초과 3600 이하로 지정하세요.'
    exit 2
fi

plist="$tmp/agent.plist"
plutil -create xml1 "$plist"
plutil -insert Label -string "$LABEL" "$plist"
plutil -insert ProgramArguments -array "$plist"
plutil -insert ProgramArguments.0 -string "$DEST/QuotePopup" "$plist"
plutil -insert ProgramArguments.1 -string '--daemon' "$plist"
plutil -insert ProgramArguments.2 -string "$DEST" "$plist"
plutil -insert ProgramArguments.3 -string "$interval" "$plist"
plutil -insert ProgramArguments.4 -string "$duration" "$plist"
plutil -insert KeepAlive -bool true "$plist"
plutil -insert LimitLoadToSessionType -string Aqua "$plist"
plutil -lint "$plist"

mkdir -p "$DEST" "$(dirname "$PLIST")"
if [[ ! -e "$DEST/quotes.md" ]]; then
    cp "$SRC/quotes.md" "$DEST/quotes.md"
fi
install -m 755 "$tmp/QuotePopup" "$DEST/QuotePopup.new"
if launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1; then
    launchctl bootout "$DOMAIN/$LABEL"
fi
mv -f "$DEST/QuotePopup.new" "$DEST/QuotePopup"
if (( $# > 0 )); then
    "$DEST/QuotePopup" --timing "$DEST" set "$interval" "$duration" >/dev/null
fi
install -m 644 "$plist" "$PLIST"
launchctl bootstrap "$DOMAIN" "$PLIST"

install -m 755 "$SRC/quote-popup" "$CLI_TARGET"
install -m 644 "$SRC/common.sh" "$DEST/common.sh"
mkdir -p "$CLI_DIR"
if [[ ! -L "$CLI_LINK" ]]; then
    ln -s "$CLI_TARGET" "$CLI_LINK"
fi
if [[ ":$PATH:" != *":$CLI_DIR:"* ]]; then
    path_line='export PATH="$HOME/.local/bin:$PATH"'
    if ! /usr/bin/grep -Fxq "$path_line" "$ZSH_RC" 2>/dev/null; then
        printf '\n%s\n' "$path_line" >> "$ZSH_RC"
    fi
    print '새 터미널을 열면 qp 명령을 사용할 수 있습니다.'
fi
print '설치 완료.'
"$DEST/QuotePopup" --timing "$DEST" show "$interval" "$duration"

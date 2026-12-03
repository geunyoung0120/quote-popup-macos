#!/bin/zsh
set -eu
SRC="$(cd "$(dirname "$0")" && pwd)"
source "$SRC/common.sh"
if (( $# > 2 )); then
    print -u2 '사용법: ./install.sh [간격(분)] [표시 시간(초)]'
    exit 2
fi
interval="${1:-40}"
duration="${2:-7}"
if (( $# == 0 )) && [[ -f "$PLIST" ]]; then
    interval="$(plutil -extract ProgramArguments.3 raw "$PLIST" 2>/dev/null)" || interval=40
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
print '설치 완료.'
"$DEST/QuotePopup" --timing "$DEST" show "$interval" "$duration"

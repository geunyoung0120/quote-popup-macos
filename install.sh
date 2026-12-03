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
install -m 644 "$plist" "$PLIST"
launchctl bootstrap "$DOMAIN" "$PLIST"
print "설치 완료. 화면 사용 시간 기준 ${interval}분마다 ${duration}초 동안 표시합니다."

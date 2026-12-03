#!/bin/zsh
set -eu
SRC="$(cd "$(dirname "$0")" && pwd)"
source "$SRC/common.sh"
if launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1; then
    launchctl bootout "$DOMAIN/$LABEL"
fi
rm -f -- "$PLIST" "$DEST/QuotePopup" "$DEST/QuotePopup.new" "$DEST/.last"
print "자동 알림을 제거했습니다. 명언 목록은 $DEST 에 보관됩니다."

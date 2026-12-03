#!/bin/zsh
set -eu
SRC="$(cd "$(dirname "$0")" && pwd)"
source "$SRC/common.sh"
tmp="$(mktemp -d)"
trap 'rm -rf -- "$tmp"' EXIT
prepare_binary "$tmp/QuotePopup"
cp "$SRC/quotes.md" "$tmp/quotes.md"
"$tmp/QuotePopup" "$tmp" "${1:-7}"

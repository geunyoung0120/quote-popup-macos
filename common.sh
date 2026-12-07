# install.sh, preview.sh 및 uninstall.sh에서 공유하는 경로와 빌드 함수.
DEST="$HOME/Library/Application Support/Quote Popup"
DEFAULT_INTERVAL=25
LABEL="io.github.geunyoung0120.quote-popup-macos"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"
CLI_DIR="$HOME/.local/bin"
CLI_LINK="$CLI_DIR/qp"
CLI_TARGET="$DEST/quote-popup"
ZSH_RC="${ZDOTDIR:-$HOME}/.zshrc"

prepare_binary() {
    if [[ -x "$SRC/QuotePopup" ]]; then
        cp "$SRC/QuotePopup" "$1"
    else
        xcrun swiftc -O "$SRC/QuotePopup.swift" -o "$1"
    fi
}

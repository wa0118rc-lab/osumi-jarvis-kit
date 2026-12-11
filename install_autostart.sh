#!/bin/sh
# Install the login autostart (launchd) for the Osumi listener.
# Safe to run repeatedly: it unloads the old agent first.
set -e
cd "$(dirname "$0")"
KIT_DIR="$(pwd)"
PLIST_DST="$HOME/Library/LaunchAgents/com.osumi.listener.plist"

if [ ! -d "$KIT_DIR/OsumiListener.app" ]; then
  echo "待機アプリを作成します"
  sh "$KIT_DIR/build_app.sh"
fi

mkdir -p "$HOME/Library/LaunchAgents"
sed "s|__KIT_DIR__|$KIT_DIR|g" com.osumi.listener.plist.template > "$PLIST_DST"
echo "常駐設定を書き出しました: $PLIST_DST"

launchctl unload "$PLIST_DST" 2>/dev/null || true
launchctl load "$PLIST_DST"
echo "常駐を開始しました。次回ログイン時から自動で待機が始まります。"
echo "いま常駐版が動いているかは、少し待ってから「おすみ」と呼んで確認してください。"
echo "（ターミナル版が動いている場合は、先にそちらを Ctrl+C で止めてください。二重に動かすと二重に反応します）"

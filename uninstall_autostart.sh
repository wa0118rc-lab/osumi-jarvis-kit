#!/bin/sh
# Remove the login autostart for the Osumi listener.
PLIST_DST="$HOME/Library/LaunchAgents/com.osumi.listener.plist"
launchctl unload "$PLIST_DST" 2>/dev/null || true
rm -f "$PLIST_DST"
echo "常駐設定を外しました。"

#!/bin/sh
# Build OsumiListener.app: a small applet wrapper so macOS can grant
# microphone permission to a named app (bare Python started by launchd
# never appears in the privacy list and receives silent audio).
set -e
cd "$(dirname "$0")"
KIT_DIR="$(pwd)"
APP="$KIT_DIR/OsumiListener.app"
SRC="/tmp/osumi_applet.applescript"

cat > "$SRC" <<EOF
on run
    do shell script "cd '$KIT_DIR' && /bin/sh setup_and_run.sh >> listener.out.log 2>> listener.err.log"
end run
EOF

rm -rf "$APP"
osacompile -o "$APP" "$SRC"
rm -f "$SRC"

/usr/libexec/PlistBuddy -c "Add :NSMicrophoneUsageDescription string 「おすみ」の呼びかけを聞き取るためにマイクを使用します" "$APP/Contents/Info.plist" 2>/dev/null || true
codesign --force --deep --sign - "$APP" 2>/dev/null || true
echo "アプリを作成しました: $APP"

# OsumiDeliver.app: performs the paste keystrokes as an app, because
# macOS will not grant assistive (keyboard control) access to the bare
# osascript command (error -25211). The question text travels via the
# clipboard, so this applet needs no arguments.
DELIVER="$KIT_DIR/OsumiDeliver.app"
DSRC="/tmp/osumi_deliver.applescript"
cat > "$DSRC" <<'EOF'
on run
    tell application "Google Chrome"
        activate
        set found to false
        repeat with w in windows
            set i to 1
            repeat with t in tabs of w
                if URL of t contains "muse.ai" then
                    set active tab index of w to i
                    set index of w to 1
                    set found to true
                    exit repeat
                end if
                set i to i + 1
            end repeat
            if found then exit repeat
        end repeat
        if not found then open location "https://muse.ai"
    end tell
    delay 1.2
    tell application "Google Chrome"
        set b to bounds of front window
    end tell
    set cx to ((item 1 of b) + (item 3 of b)) div 2
    set cy to (item 4 of b) - 90
    tell application "System Events"
        click at {cx, cy}
        delay 0.4
        keystroke "v" using command down
        delay 0.5
        keystroke return
    end tell
end run
EOF

rm -rf "$DELIVER"
osacompile -o "$DELIVER" "$DSRC"
rm -f "$DSRC"
codesign --force --deep --sign - "$DELIVER" 2>/dev/null || true
echo "アプリを作成しました: $DELIVER"

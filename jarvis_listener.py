#!/usr/bin/env python3
"""Jarvis wake-word listener (M1 detection test, v1.1).

Listens to the microphone locally with Vosk (Japanese model, offline).
Detection is fuzzy: the small Japanese model often mis-hears the loanword
「ジャービス」 as じゃあビス / じゃあび etc., so both partial and final
transcriptions are normalized (katakana->hiragana, long-vowel marks and
voiced-mark variants folded) and matched against sound patterns.
No audio is recorded or sent anywhere; only detection timestamps are
written to detections.log.
"""
import json
import os
import queue
import re
import sys
import time
from datetime import datetime

# Normalized sound patterns that count as the wake word.
# Primary wake word is 「おすみ」 (decided 2026-12-12); 「ジャービス」
# patterns are kept as an alias.
WAKE_PATTERNS = ["おすみ", "おずみ",
                 "じゃあびす", "じゃあび", "じゃびす", "じゃーびす"]
COOLDOWN_SEC = 5.0

HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_DIR = os.path.join(HERE, "vosk-model-small-ja-0.22")
LOG_PATH = os.path.join(HERE, "detections.log")
QUESTION_LOG_PATH = os.path.join(HERE, "questions.log")

# --- HUD (v4): futuristic desktop display on http://localhost:8765 ---
HUD_STATE = {"state": "idle", "question": "", "answer": "", "log": ""}
_HUD_EVENTS: list = []


def hud_set(state=None, question=None, answer=None, event=None) -> None:
    if state is not None:
        HUD_STATE["state"] = state
    if question is not None:
        HUD_STATE["question"] = question
    if answer is not None:
        HUD_STATE["answer"] = answer
    if event:
        _HUD_EVENTS.append(event)
        del _HUD_EVENTS[:-6]
        HUD_STATE["log"] = "\n".join(_HUD_EVENTS)


def start_hud_server() -> None:
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    hud_file = os.path.join(HERE, "hud.html")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            if self.path.startswith("/state.json"):
                body = json.dumps(HUD_STATE, ensure_ascii=False).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                try:
                    with open(hud_file, "rb") as fh:
                        body = fh.read()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except OSError:
                    self.send_response(404)
                    self.end_headers()

        def log_message(self, *args):  # silence access logs
            pass

    def serve() -> None:
        try:
            ThreadingHTTPServer(("127.0.0.1", 8765), Handler).serve_forever()
        except OSError:
            pass

    threading.Thread(target=serve, daemon=True).start()
CAPTURE_TIMEOUT_SEC = 15.0

_KATAKANA = re.compile(r"[ァ-ヶ]")


def normalize(text: str) -> str:
    # katakana -> hiragana
    text = _KATAKANA.sub(lambda m: chr(ord(m.group(0)) - 0x60), text)
    # fold variants the small model produces
    text = text.replace("ゔ", "ぶ").replace("ー", "").replace(" ", "")
    text = text.replace("住み", "すみ").replace("炭", "すみ").replace("進み", "すみ").replace("済み", "すみ")
    return text


def is_wake(text: str) -> bool:
    n = normalize(text)
    return any(p.replace("ー", "") in n for p in WAKE_PATTERNS)


def is_wake_final(text: str) -> bool:
    """Looser matching for the wake word, applied to FINAL transcriptions
    only (user's suggestion 2026-12-12). When he calls 'osumi', the small
    model finals come out as お進み / 済み / を済み etc. Short finals that
    reduce to すみ count as a call; longer normal sentences do not."""
    n = normalize(text)
    for filler in ("えっと", "えーっと", "うーん", "あの"):
        if n.startswith(filler):
            n = n[len(filler):]
    if "すみません" in n:
        return False
    if is_wake(n):
        return True
    if n == "すみ":
        return True
    if len(n) <= 3 and n.endswith("すみ"):
        return True
    if n.startswith("おす") and "み" in n[:4]:
        return True
    return False


FRONT_SCRIPT = """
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
"""


def bring_muse_to_front() -> None:
    # Runs in a separate thread so listening never stalls.
    import subprocess
    import threading

    def run() -> None:
        try:
            subprocess.run(["osascript", "-e", FRONT_SCRIPT],
                           capture_output=True, timeout=15)
        except Exception:
            pass

    threading.Thread(target=run, daemon=True).start()


def log_detection(text: str) -> None:
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"{stamp} DETECTED: {text}"
    print("\n*** " + line + " ***", flush=True)
    hud_set(state="listening", event=line)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    os.system("afplay /System/Library/Sounds/Glass.aiff >/dev/null 2>&1 &")
    bring_muse_to_front()


PASTE_SCRIPT = """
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
"""


DELIVER_SCRIPT = """
on run argv
    set jsCode to item 1 of argv
    tell application "Google Chrome"
        activate
        repeat with w in windows
            set i to 1
            repeat with t in tabs of w
                if URL of t contains "muse.ai" then
                    set active tab index of w to i
                    set index of w to 1
                    delay 0.8
                    set r to execute t javascript jsCode
                    return (URL of t) & "|" & r
                end if
                set i to i + 1
            end repeat
        end repeat
        open location "https://muse.ai"
        return "opened"
    end tell
end run
"""


READ_SCRIPT = """
on run argv
    set jsCode to item 1 of argv
    set wantUrl to ""
    if (count of argv) > 1 then set wantUrl to item 2 of argv
    tell application "Google Chrome"
        repeat with w in windows
            repeat with t in tabs of w
                if wantUrl is not "" and (URL of t) is wantUrl then
                    return execute t javascript jsCode
                end if
            end repeat
        end repeat
        return "{}"
    end tell
end run
"""

DELIVERED_TAB = {"url": ""}

# While the Mac is speaking an answer, the microphone hears it back.
# Recognition is paused until this timestamp so the assistant does not
# transcribe (or react to) its own voice.
SPEAKING = {"until": 0.0}


def probe_answer(question: str) -> None:
    """v3: after a question is sent, poll the Muse tab's DOM, find the
    first substantial text block after the question element (that is
    the assistant's answer), wait until it stops changing, then speak
    it with `say`. Extraction evidence goes to answer_probe.log."""
    import re
    import subprocess

    probe_log = os.path.join(HERE, "answer_probe.log")
    q_json = json.dumps(question, ensure_ascii=False)
    js = (
        "(function(){"
        "var q=" + q_json + ";"
        "var all=Array.prototype.slice.call("
        "document.querySelectorAll('body *'));"
        "var els=[];"
        "all.forEach(function(e){"
        "if(['SCRIPT','STYLE','NOSCRIPT','LINK','META','TEMPLATE',"
        "'TEXTAREA','INPUT'].indexOf(e.tagName)>=0)return;"
        "var r=e.getBoundingClientRect();"
        "if(r.width<50||r.height<10)return;"
        "var t=(e.innerText||'').trim();"
        "if(t.length>=5&&t.length<=8000)els.push({e:e,t:t});});"
        "var qi=-1,qlen=1e9;"
        "els.forEach(function(o,i){"
        "if(o.e.closest('nav,aside'))return;"
        "if(o.t.indexOf(q)>=0&&o.t.length<=qlen){qlen=o.t.length;qi=i;}});"
        "if(qi<0)return JSON.stringify({found:false});"
        "for(var i=qi+1;i<els.length;i++){"
        "var t=els[i].t;"
        "if(els[i].e.closest('nav,aside'))continue;"
        "if(t.length>=10&&t.indexOf(q)<0){"
        "return JSON.stringify({found:true,text:t.slice(0,2000)});}}"
        "return JSON.stringify({found:false});})()"
    )
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open(probe_log, "a", encoding="utf-8") as f:
        f.write(f"\n=== ANSWER {stamp} Q: {question} ===\n")
    last_text = ""
    stable = 0
    for _ in range(70):
        time.sleep(0.6)
        try:
            argv = ["osascript", "-e", READ_SCRIPT, "--", js]
            if DELIVERED_TAB["url"]:
                argv.append(DELIVERED_TAB["url"])
            result = subprocess.run(
                argv,
                capture_output=True, timeout=20)
            out = result.stdout.decode("utf-8", "replace").strip()
            data = json.loads(out) if out.startswith("{") else {}
        except Exception:  # noqa: BLE001
            data = {}
        if not data.get("found"):
            continue
        text = data.get("text", "")
        if text == last_text:
            stable += 1
        else:
            last_text = text
            stable = 0
        if last_text and last_text.rstrip()[-1:] in "。！？":
            break  # sentence looks complete: speak immediately
        if stable >= 2 and last_text:
            break
    if not last_text:
        print("（回答が読み取れませんでした）", flush=True)
        return
    with open(probe_log, "a", encoding="utf-8") as f:
        f.write("SPOKE: " + last_text + "\n")
    speech = re.sub(r"[#*`>\[\]()]", "", last_text)
    # Status labels are for the text record; spoken aloud they sound
    # like paperwork, so the voice drops them.
    speech = re.sub(r"[（(]\s*(確認済み|推定|未確認)\s*[）)]", "", speech)
    speech = re.sub(r"\s+", " ", speech).strip()[:300]
    print("回答を読み上げます: " + speech[:60] + "…", flush=True)
    hud_set(state="speaking", answer=last_text)
    SPEAKING["until"] = time.time() + max(3.0, len(speech) / 5.0 + 2.0)
    said = subprocess.run(["say", "-v", "Kyoko", speech],
                          capture_output=True, timeout=120)
    if said.returncode != 0:
        subprocess.run(["say", speech], capture_output=True, timeout=120)
    SPEAKING["until"] = time.time() + 0.8
    hud_set(state="idle")


def deliver_question(text: str) -> None:
    """Copy the transcribed question to the clipboard, bring Muse to
    the front (already done at detection), then try to paste + send it.
    If the paste does not land (no Accessibility permission or the input
    box is not focused), the text stays in the clipboard for a manual
    paste, and the question is always recorded in questions.log."""
    import subprocess
    import threading

    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"{stamp} QUESTION: {text}"
    print("\n*** " + line + " ***", flush=True)
    hud_set(state="thinking", question=text, event=line)
    with open(QUESTION_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")

    js_text = json.dumps(text, ensure_ascii=False)
    js = (
        "(function(){"
        "var els=Array.prototype.slice.call("
        "document.querySelectorAll('textarea,[contenteditable=\"true\"]'))"
        ".filter(function(e){return e.offsetParent!==null;});"
        "var el=els[els.length-1];"
        "if(!el)return 'notfound';"
        "el.focus();"
        "var text=" + js_text + ";"
        "if(el.tagName==='TEXTAREA'){"
        "var s=Object.getOwnPropertyDescriptor("
        "window.HTMLTextAreaElement.prototype,'value').set;"
        "s.call(el,text);"
        "el.dispatchEvent(new Event('input',{bubbles:true}));"
        "}else{"
        "document.execCommand('selectAll',false,null);"
        "document.execCommand('insertText',false,text);"
        "}"
        "el.dispatchEvent(new KeyboardEvent('keydown',"
        "{key:'Enter',code:'Enter',keyCode:13,which:13,bubbles:true}));"
        "setTimeout(function(){"
        "var now=(el.tagName==='TEXTAREA'?el.value:"
        "(el.innerText||'')).trim();"
        "if(now===text.trim()){"
        "['keypress','keyup'].forEach(function(t){"
        "el.dispatchEvent(new KeyboardEvent(t,{key:'Enter',code:'Enter',"
        "keyCode:13,which:13,bubbles:true}));});}},700);"
        "return 'sent';})()"
    )

    def run() -> None:
        try:
            subprocess.run(["pbcopy"], input=text.encode("utf-8"),
                           timeout=10)
        except Exception:
            pass
        try:
            # Deliver via Chrome's Apple Events JavaScript: no synthetic
            # keystrokes, so no assistive-access (TCC) permission needed.
            result = subprocess.run(
                ["osascript", "-e", DELIVER_SCRIPT, "--", js],
                capture_output=True, timeout=25)
            out = result.stdout.decode("utf-8", "replace").strip()
            err = result.stderr.decode("utf-8", "replace").strip()
            if "|" in out:
                tab_url, _, out = out.partition("|")
                if tab_url.startswith("http"):
                    DELIVERED_TAB["url"] = tab_url
            if result.returncode != 0 or out == "notfound":
                print("自動の送信に失敗しました。質問はクリップボードに入っています。",
                      flush=True)
                if err:
                    print("エラー詳細: " + err, flush=True)
            elif out == "opened":
                print("Muse のタブが無かったので開きました。もう一度質問してください。",
                      flush=True)
            elif out == "sent":
                threading.Thread(target=probe_answer, args=(text,),
                                 daemon=True).start()
        except Exception:
            print("自動の送信に失敗しました。質問はクリップボードに入っています。",
                  flush=True)
        # No beep here: the detection beep is the single chime for the
        # whole interaction (a second chime at delivery was confusing).

    threading.Thread(target=run, daemon=True).start()


_LOCK_FH = None


def acquire_single_instance() -> bool:
    """Only one listener may run at a time. A resident (launchd) copy
    plus a terminal copy would each deliver the same spoken question,
    producing duplicate messages. The lock is held for the process
    lifetime via an open file handle."""
    global _LOCK_FH
    import fcntl

    try:
        fh = open(os.path.join(HERE, "listener.lock"), "w")
        fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    fh.write(str(os.getpid()))
    fh.flush()
    _LOCK_FH = fh
    return True


def main() -> int:
    if not acquire_single_instance():
        print("すでに別の待機プログラムが動いています。"
              "二重送信の原因になるので、こちらは終了します。")
        return 0
    try:
        import sounddevice as sd
        from vosk import KaldiRecognizer, Model, SetLogLevel
    except ImportError:
        print("必要なライブラリが入っていません。setup_and_run.sh を先に実行してください。")
        return 1

    if not os.path.isdir(MODEL_DIR):
        print(f"日本語モデルが見つかりません: {MODEL_DIR}")
        print("setup_and_run.sh を先に実行してください。")
        return 1

    SetLogLevel(-1)
    model = Model(MODEL_DIR)
    rec = KaldiRecognizer(model, 16000)
    rec.SetWords(False)
    # Question capture uses the large model when present: wake-word
    # detection stays on the small model (light, always on), questions
    # get the accurate model (short bursts only).
    large_dir = os.path.join(HERE, "vosk-model-ja-0.22")
    if os.path.isdir(large_dir):
        print("大きいモデルで質問を聞き取ります", flush=True)
        cap_model = Model(large_dir)
    else:
        cap_model = model
    cap_rec = KaldiRecognizer(cap_model, 16000)
    cap_rec.SetWords(False)

    audio_q: "queue.Queue[bytes]" = queue.Queue()

    def callback(indata, frames, time_info, status):
        audio_q.put(bytes(indata))

    print("バージョン: 4.0.5", flush=True)
    start_hud_server()
    print("HUD: http://localhost:8765 をブラウザで開くとデスクトップ表示になります")
    print("待機中…「おすみ」と話しかけてください（「ジャービス」でも反応します）。止めるときは Ctrl+C。")
    print("合図音のあと、続けて質問を話すと、そのまま Muse に届きます。")
    print("（音声はこのMacの中だけで処理され、録音も送信もされません）")
    last_hit = 0.0
    capturing = False
    capture_deadline = 0.0
    cap_segments: list = []
    cap_last_final = 0.0

    def check(text: str, final: bool = False) -> bool:
        nonlocal last_hit
        if not text:
            return False
        now = time.time()
        if now - last_hit < COOLDOWN_SEC:
            return False
        hit = is_wake_final(text) if final else is_wake(text)
        if hit:
            last_hit = now
            log_detection(text)
            rec.Reset()
            return True
        return False

    try:
        with sd.RawInputStream(samplerate=16000, blocksize=4000,
                               dtype="int16", channels=1, callback=callback):
            guard_was_on = False
            while True:
                data = audio_q.get()
                if time.time() < SPEAKING["until"]:
                    guard_was_on = True
                    continue  # ignore our own spoken answer
                if guard_was_on:
                    guard_was_on = False
                    rec.Reset()
                    cap_rec.Reset()
                if capturing:
                    now = time.time()
                    if cap_rec.AcceptWaveform(data):
                        seg = json.loads(cap_rec.Result()).get("text", "").replace(" ", "")
                        if seg:
                            cap_segments.append(seg)
                            cap_last_final = now
                    if cap_segments and now - cap_last_final > 2.0:
                        capturing = False
                        q = "".join(cap_segments)
                        cap_segments = []
                        for prefix in ("おすみ", "お済み", "お進み", "済み", "住み"):
                            if q.startswith(prefix):
                                q = q[len(prefix):]
                                break
                        if q:
                            deliver_question(q)
                        else:
                            hud_set(state="idle")
                            print("（質問が聞き取れませんでした）", flush=True)
                    elif not cap_segments and now > capture_deadline:
                        capturing = False
                        hud_set(state="idle")
                        print("（質問の受付を終了しました）", flush=True)
                        os.system("afplay /System/Library/Sounds/Basso.aiff >/dev/null 2>&1 &")
                    continue
                if rec.AcceptWaveform(data):
                    text = json.loads(rec.Result()).get("text", "").replace(" ", "")
                    if text:
                        print("確定: " + text)
                    if check(text, final=True):
                        capturing = True
                        capture_deadline = time.time() + CAPTURE_TIMEOUT_SEC
                        cap_rec.Reset()
                        print("質問をどうぞ…", flush=True)
                else:
                    partial = json.loads(rec.PartialResult()).get("partial", "").replace(" ", "")
                    if check(partial):
                        capturing = True
                        capture_deadline = time.time() + CAPTURE_TIMEOUT_SEC
                        cap_rec.Reset()
                        print("質問をどうぞ…", flush=True)
    except KeyboardInterrupt:
        print("\n終了しました。検出ログ: " + LOG_PATH)
        return 0


if __name__ == "__main__":
    sys.exit(main())

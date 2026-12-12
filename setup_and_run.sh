#!/bin/sh
# Jarvis listener M1: setup (first run) + start listening.
# Everything is free and local. No audio leaves this Mac.
set -e
cd "$(dirname "$0")"

MODEL_DIR="vosk-model-small-ja-0.22"
MODEL_ZIP="vosk-model-small-ja-0.22.zip"
MODEL_URL="https://alphacephei.com/vosk/models/vosk-model-small-ja-0.22.zip"

if [ ! -d ".venv" ]; then
  echo "== 仮想環境を作ります =="
  python3 -m venv .venv
fi
. .venv/bin/activate

echo "== ライブラリを入れます（初回のみ少し時間がかかります） =="
pip install --quiet --upgrade pip
pip install --quiet vosk sounddevice

if [ ! -d "$MODEL_DIR" ]; then
  echo "== 日本語モデルをダウンロードします（約40MB） =="
  curl -L -o "$MODEL_ZIP" "$MODEL_URL"
  unzip -q "$MODEL_ZIP"
  rm "$MODEL_ZIP"
fi

LARGE_DIR="vosk-model-ja-0.22"
LARGE_ZIP="vosk-model-ja-0.22.zip"
LARGE_URL="https://alphacephei.com/vosk/models/vosk-model-ja-0.22.zip"
if [ ! -d "$LARGE_DIR" ]; then
  echo "== 大きい日本語モデルをダウンロードします（約1GB、質問の聞き取り用） =="
  curl -L -o "$LARGE_ZIP" "$LARGE_URL"
  unzip -q "$LARGE_ZIP"
  rm "$LARGE_ZIP"
fi

echo "== すでに動いている待機プログラムがあれば止めます =="
pkill -f jarvis_listener.py 2>/dev/null || true
sleep 1

echo "== 待機を開始します =="
python3 jarvis_listener.py

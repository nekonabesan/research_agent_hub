#!/usr/bin/env bash

#source ./config.sh

#ollama serve


SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
source "${SCRIPT_DIR}/config.sh"

export OLLAMA_HOST="${LLM_HOST}"

# 既存の ollama を停止
killall ollama 2>/dev/null || true
sleep 1

# バックグラウンドで起動（ログは ollama.log に出力）
nohup ollama serve > "${SCRIPT_DIR}/ollama.log" 2>&1 &
echo "Ollama started (PID: $!)"


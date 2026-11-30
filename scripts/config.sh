#!/usr/bin/env bash

#
# Ollama Runtime Settings
#

# 32768 Contextを維持
export OLLAMA_CONTEXT_LENGTH=32768

# モデルをメモリ上へ保持
export OLLAMA_KEEP_ALIVE=1h

# 同時ロードモデル数
export OLLAMA_MAX_LOADED_MODELS=1

# 並列実行数
export OLLAMA_NUM_PARALLEL=1

# Metal GPU利用時のオーバーヘッド予約
export OLLAMA_GPU_OVERHEAD=0

# Ollama Listen Address
export LLM_HOST=0.0.0.0:11434

# デバッグ
export OLLAMA_DEBUG=INFO

# 【追加推奨】Flash Attentionを有効化（長文処理の高速化とメモリ削減に必須）
export OLLAMA_FLASH_ATTENTION=1

# 【追加推奨】KVキャッシュを8bit量子化（32kコンテキスト時のメモリ帯域負荷を半減）
export OLLAMA_KV_CACHE_TYPE=q8_0

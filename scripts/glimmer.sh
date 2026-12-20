#!/usr/bin/env bash
# Muse Glimmer 1.5 30B (dense, Meta INT4-QAT GGUF) uncensored via AtomicChat's rank-1 LoRA, with Meta's
# DFlash-2 drafter. OpenAI-compatible API + web UI on 127.0.0.1:8092.
#   glimmer.sh start [512k|256k|1m] | stop | status | log
#     512k (default) / 256k: glimmer-turbo (patched llama.cpp in ~/.local/src/glimmer-turbo, built against the
#                     user-dir CUDA 13.2 toolkit in ~/.local/opt/cuda-13.2; tree drafts, n-max 15, q8_0 KV, temp 1 default).
#                     512K ~20.8 GB VRAM, 256K ~19.3 GB. llm-bench: 185 tok/s avg, 8/8 code in 58 s, 268 tok/s at 38K ctx.
#     1m:             llamAmpere (turbo's fast path needs q8_0 KV, which can't fit 1M): q4_1 KV, -ub 512,
#                     ~23.6-24.0 GB VRAM (close Chrome/games first). 449K needle passed, 58 tok/s, 613 tok/s prefill.
#     GLIMMER_ENGINE=llamampere forces llamAmpere for any size (~75 tok/s, n-max 7 chain drafts).
# Benched 2026-12-20 with scripts/llm-bench.py and scripts/llm-needle.py.
# sjkvarn4 KV does not work for this model (128-channel heads). Reasoning is always on, default effort xhigh;
# clients can send chat_template_kwargs {"reasoning_effort":"medium"} (low|medium|high|xhigh).
# Env: GLIMMER_TARGET (file in DIR), GLIMMER_LORA=0 (no uncensor LoRA), GLIMMER_DRAFT=0, DMAX (draft length, 7),
#      GLIMMER_KV, GLIMMER_EXTRA (more llama-server flags).
set -euo pipefail

PORT=8092
BIN=${LLAMAMPERE_DIR:-$HOME/.local/opt/llamampere/llamampere-v0.8.2.3-linux-x86_64-cuda12-server}
DIR=${GLIMMER_MODELS:-$HOME/models/glimmer}
STATE=$HOME/.local/state/glimmer
PIDF=$STATE/pid

TURBO=${GLIMMER_TURBO:-$HOME/.local/src/glimmer-turbo}
ENGINE=${GLIMMER_ENGINE:-turbo}
case ${2:-512k} in
  1m|1M) CTX=1048576; KV=${GLIMMER_KV:-q4_1}; UB=(-ub 512 -b 2048); ENGINE=llamampere ;;
  512k)  CTX=524288;  KV=${GLIMMER_KV:-q8_0}; UB=() ;;
  256k)  CTX=262144;  KV=${GLIMMER_KV:-q8_0}; UB=() ;;
  *)     CTX=$2;      KV=${GLIMMER_KV:-q8_0}; UB=() ;;
esac
TARGET=${GLIMMER_TARGET:-Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf}
LORA=(); [[ ${GLIMMER_LORA:-1} == 1 ]] && LORA=(--lora "$DIR/Muse-Glimmer-1.5-30B-Uncensored-LoRA.gguf")
DRAFT=(); [[ ${GLIMMER_DRAFT:-1} == 1 ]] && DRAFT=(-md "$DIR/dflash-Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf" -ngld 999 --spec-type draft-dflash --spec-draft-n-max "${DMAX:-7}")
EXTRA=(${GLIMMER_EXTRA:-})

running() { [[ -f $PIDF ]] && kill -0 "$(cat "$PIDF")" 2>/dev/null; }

case ${1:-status} in
  start)
    running && { echo "already running: http://127.0.0.1:$PORT"; exit 0; }
    if ss -ltnH "sport = :$PORT" | grep -q .; then echo "port $PORT is in use by another process" >&2; exit 1; fi
    mkdir -p "$STATE"
    if [[ $ENGINE == turbo ]]; then
      LD_LIBRARY_PATH=${CUDA_HOME:-$HOME/.local/opt/cuda-13.2}/lib64 MODELS=$DIR PORT=$PORT CTX=$CTX \
        nohup "$TURBO/run.sh" "${LORA[@]}" "${EXTRA[@]}" >"$STATE/server.log" 2>&1 &
    else
    LD_LIBRARY_PATH=$BIN nohup "$BIN/llama-server" \
      -m "$DIR/$TARGET" "${LORA[@]}" "${DRAFT[@]}" "${UB[@]}" "${EXTRA[@]}" \
      -c "$CTX" -ctk "$KV" -ctv "$KV" -ngl 99 -fa on -cms 2048 \
      -np 1 -t 8 --jinja --host 127.0.0.1 --port "$PORT" >"$STATE/server.log" 2>&1 &
    fi
    echo $! >"$PIDF"
    for _ in $(seq 1 60); do
      curl -sf -m 3 "http://127.0.0.1:$PORT/health" >/dev/null && { echo "ready: http://127.0.0.1:$PORT ($ENGINE, ctx $CTX, kv $KV)"; exit 0; }
      running || { tail -20 "$STATE/server.log"; exit 1; }
      sleep 5
    done
    echo "still loading, check: $0 log" >&2; exit 1 ;;
  stop)
    if running; then
      kill "$(cat "$PIDF")"
      for _ in $(seq 1 20); do running || break; sleep 1; done
      running && kill -9 "$(cat "$PIDF")"
      rm -f "$PIDF"; echo stopped
    else echo "not running"; fi ;;
  status)
    if curl -sf -m 3 "http://127.0.0.1:$PORT/health" >/dev/null; then echo "running: http://127.0.0.1:$PORT"; else echo "not running"; fi ;;
  log) tail -n 50 -f "$STATE/server.log" ;;
  *) echo "usage: $0 start [512k|1m|CTX]|stop|status|log" >&2; exit 1 ;;
esac

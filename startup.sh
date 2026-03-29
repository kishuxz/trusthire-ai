#!/usr/bin/env bash
set -euo pipefail

vllm serve your-username/trusthire-8b \
  --host 0.0.0.0 \
  --port 8000 \
  --served-model-name trusthire-8b \
  --max-model-len 4096 \
  --gpu-memory-utilization 0.3 > trusthire-8b.log 2>&1 &
PID_8B=$!

vllm serve intfloat/e5-mistral-7b-instruct \
  --host 0.0.0.0 \
  --port 8001 \
  --served-model-name e5-mistral \
  --task embedding \
  --gpu-memory-utilization 0.2 > e5-mistral.log 2>&1 &
PID_EMBED=$!

echo "$PID_8B" > .pid_8b
echo "$PID_EMBED" > .pid_embed

for _ in {1..60}; do
  if curl -sf http://localhost:8000/v1/models >/dev/null && curl -sf http://localhost:8001/v1/models >/dev/null; then
    break
  fi
  sleep 2
done

echo "All models ready"
rocm-smi || true

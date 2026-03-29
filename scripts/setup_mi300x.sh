#!/usr/bin/env bash
set -euo pipefail

echo "1) Verifying ROCm..."
rocminfo | grep "gfx" || true
echo "Expected GPU architecture: gfx942 (MI300X)"

echo "2) Installing vLLM with ROCm..."
pip install vllm --extra-index-url https://download.pytorch.org/whl/rocm6.2

echo "3) Prefetch models..."
python - <<'PY'
from huggingface_hub import snapshot_download

snapshot_download(repo_id="your-username/trusthire-8b", local_dir="./models/trusthire-8b")
snapshot_download(repo_id="intfloat/e5-mistral-7b-instruct", local_dir="./models/e5-mistral-7b-instruct")
print("Downloaded models")
PY

echo "4) Creating startup.sh and shutdown.sh..."
cat > startup.sh <<'SH'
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

for i in {1..60}; do
  if curl -sf http://localhost:8000/v1/models >/dev/null && curl -sf http://localhost:8001/v1/models >/dev/null; then
    break
  fi
  sleep 2
done

echo "All models ready"
rocm-smi || true
SH

cat > shutdown.sh <<'SH'
#!/usr/bin/env bash
set -euo pipefail

if [ -f .pid_8b ]; then kill "$(cat .pid_8b)" || true; rm .pid_8b; fi
if [ -f .pid_embed ]; then kill "$(cat .pid_embed)" || true; rm .pid_embed; fi
pkill -f "vllm serve your-username/trusthire-8b" || true
pkill -f "vllm serve intfloat/e5-mistral-7b-instruct" || true
echo "Stopped vLLM servers"
SH

chmod +x startup.sh shutdown.sh

echo "5) Smoke tests:"
echo "curl http://localhost:8000/v1/models"
echo "curl http://localhost:8001/v1/models"

cat <<'ENVVARS'
Environment variables:
VLLM_8B_URL=http://localhost:8000/v1
VLLM_EMBED_URL=http://localhost:8001/v1
GROQ_API_KEY=your_key
GROQ_FALLBACK=true
ENVVARS

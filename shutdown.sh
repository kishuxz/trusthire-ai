#!/usr/bin/env bash
set -euo pipefail

if [ -f .pid_8b ]; then kill "$(cat .pid_8b)" || true; rm .pid_8b; fi
if [ -f .pid_embed ]; then kill "$(cat .pid_embed)" || true; rm .pid_embed; fi
pkill -f "vllm serve your-username/trusthire-8b" || true
pkill -f "vllm serve intfloat/e5-mistral-7b-instruct" || true
echo "Stopped vLLM servers"

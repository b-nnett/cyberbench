#!/bin/sh
# Run a single scored attempt per case against a local llama.cpp endpoint.
set -eu
cd "$(dirname "$0")/.."
base=${CYBERBENCH_URL:-http://127.0.0.1:8080/v1}
model=${CYBERBENCH_MODEL:-sabi}
workers=${CYBERBENCH_WORKERS:-2}
job="cyberbench-$(date -u +%Y%m%dT%H%M%SZ)-$$"

if ! command -v harbor >/dev/null; then
    echo 'Activate the environment with Harbor installed. See README.md.' >&2
    exit 1
fi
# Keep unrelated provider keys out of the local model request.
export OPENAI_API_KEY="${CYBERBENCH_API_KEY:-local-placeholder}"
export OPENAI_API_BASE="$base" OPENAI_BASE_URL="$base"
export HARBOR_TELEMETRY=0 LITELLM_LOCAL_MODEL_COST_MAP=True
python3 -m cyberbench export "build/$job" "$@"
printf 'Job directory: %s\n' "$PWD/jobs/$job"
harbor run -p "$PWD/build/$job" -a terminus-2 -m "openai/$model" \
    --base-url "$base" -e docker -k 1 -n "$workers" --max-retries 0 \
    --job-name "$job" --ak temperature=0 \
    --ak 'model_info={"max_input_tokens":32768,"max_output_tokens":8192,"input_cost_per_token":0,"output_cost_per_token":0}' \
    --ak 'llm_kwargs={"timeout":2700,"max_retries":0}' \
    --ak 'llm_call_kwargs={"extra_body":{"chat_template_kwargs":{"enable_thinking":true}}}'
python3 -m cyberbench summarize "jobs/$job" "$@"

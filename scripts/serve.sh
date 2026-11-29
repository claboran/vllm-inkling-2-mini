#!/usr/bin/env bash
# Container entrypoint: builds the `vllm serve` command line from environment variables
# (set in .env, passed through compose.yaml). Prints the final command before exec.
# Flags follow the single-DGX-Spark recipe
# https://github.com/outsmartchad/inkling-2-mini-single-dgx-spark-vllm (bin/recipe.sh serve).
set -euo pipefail

args=(
  "$MODEL"
  --revision "$MODEL_REVISION"
  --served-model-name "$SERVED_MODEL_NAME"
  --host 0.0.0.0
  --port 8000
  --max-model-len "$MAX_MODEL_LEN"
  --max-num-seqs "$MAX_NUM_SEQS"
  --gpu-memory-utilization "$GPU_MEMORY_UTILIZATION"
  --max-num-batched-tokens "$MAX_NUM_BATCHED_TOKENS"
  --kv-cache-dtype "$KV_CACHE_DTYPE"
  # read all shards into memory up front (faster cold load on GB10's NVMe)
  --safetensors-load-strategy prefetch
  --enable-prompt-tokens-details
  # thinking text -> separate response field, final answer -> content
  --reasoning-parser inkling
  --tool-call-parser inkling
  --enable-auto-tool-choice
  --limit-mm-per-prompt "{\"image\":$MAX_IMAGES,\"video\":0}"
)

case "${PREFIX_CACHING:-false}" in
  true)  args+=(--enable-prefix-caching) ;;
  false) args+=(--no-enable-prefix-caching) ;;
  *) echo "PREFIX_CACHING must be true or false, got '$PREFIX_CACHING'" >&2; exit 2 ;;
esac

case "${SPEC_METHOD:-dspark}" in
  # the DSpark draft block ships inside the checkpoint (mtp.safetensors); it needs 7 proposals
  dspark) args+=(--speculative-config "{\"method\":\"dspark\",\"num_speculative_tokens\":$SPEC_TOKENS,\"draft_sample_method\":\"$DRAFT_SAMPLE_METHOD\"}") ;;
  none)   ;;
  *) echo "unknown SPEC_METHOD=$SPEC_METHOD (dspark|none)" >&2; exit 2 ;;
esac

# API key is read by vLLM from VLLM_API_KEY; empty means no authentication
[[ -z "${VLLM_API_KEY:-}" ]] && unset VLLM_API_KEY

# shellcheck disable=SC2206
[[ -n "${EXTRA_ARGS:-}" ]] && args+=($EXTRA_ARGS)

echo "+ vllm serve ${args[*]}"
exec vllm serve "${args[@]}"

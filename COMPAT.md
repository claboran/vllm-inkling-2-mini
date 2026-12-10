# Compatibility log

One row per tested combination. Host: MSI EdgeExpert, GB10 (sm_121), 121 GB visible unified memory.

| Date | vLLM image | Model | Spec | Settings | Result | Notes |
|------|------------|-------|------|----------|--------|-------|
| 2026-11-28 | `vllm/vllm-openai:inkling-2-mini@sha256:c2dc759f…` (vLLM 0.1.dev25855+g7cb5dae22, CUDA 13.0) | Inkling 2 Mini @ `ed40e7da` (mixed NVFP4/MXFP8) | DSpark, 7 tokens, probabilistic | ctx 256k, mem 0.70, KV auto, max-num-seqs 5, batched tokens 8192, prefix caching off, 1 image | ✅ | smoke 11/11; check-monitoring 6/6; first start 3.8 min; 50–56 tok/s single, 112–115 tok/s aggregate @ 5; holds 81.2 GB |

The image tag `vllm/vllm-openai:inkling-2-mini` resolves to exactly the digest the recipe pins
(checked with `docker buildx imagetools inspect`, manifest list `sha256:c2dc759f…`, arm64 + amd64).

## Startup (first start, from log)

| Step | Time / size |
|------|-------------|
| weights (`--safetensors-load-strategy prefetch`) | 94 s |
| model memory (main + native DSpark block) | 19.08 GiB |
| available KV cache memory | 61.41 GiB |
| KV cache | **605,193 tokens** = 2.31× concurrency at 262,144 (recipe: ~599k) |
| CUDA graph capture | 29 s, 0.54 GiB |
| engine init (profile, KV cache, warmup) | 113 s |
| total until `Starting vLLM server on http://0.0.0.0:8000` | **3 min 47 s** |
| resident memory under load (`nvidia-smi`, process) | 81.2 GB; system keeps ~29 GB available |

This nightly logs `Starting vLLM server on …` when ready, **not** the usual
`Application startup complete`. Use `make status` (health check) to see readiness.

## Smoke test (`make smoke`, temperature 0)

| Check | Result | Notes |
|-------|--------|-------|
| `/v1/models` | ✅ | `inkling-2-mini`, max_model_len 262144 |
| chat, effort `none` | ✅ | 80 tokens, still **289 chars of reasoning** |
| chat, effort `high` | ✅ | reasoning separated into `reasoning` |
| streaming (recipe "READY" check) | ✅ | `[DONE]` + usage; 26 of 34 tokens were reasoning |
| strict `json_schema`, effort `none` | ✅ | all fields correct; 550 tokens (1,145 chars reasoning) |
| strict `json_schema`, effort `high` | ✅ | all fields correct; 795 tokens |
| tool call, `auto`, effort `high` | ✅ | one clean call, 124 tokens |
| tool call, `auto`, effort `none` | ✅ | one clean call, 89 tokens (Nemotron answered from memory here) |
| tool-result round trip | ✅ | answer uses the returned rate |
| image input (generated red/blue PNG) | ✅ | `left: red, right: blue` |
| request without API key | ✅ | 401 |

## Throughput (`scripts/bench.py`, 1024 max tokens)

| Date | Sampling | Concurrency | tok/s per request (median) | aggregate tok/s | Draft acceptance |
|------|----------|------------:|---------------------------:|----------------:|-----------------:|
| 2026-11-28 | temp 0, effort none (`make bench`, run 1) | 1 | 56.0 | 52.5 | 29% |
| 2026-11-28 | same, run 1 | 5 | 25.9 | 111.8 | 30% |
| 2026-11-28 | same, run 2 | 1 | 50.0 | 47.7 | 29% |
| 2026-11-28 | same, run 2 | 5 | 25.9 | 114.5 | 30% |
| 2026-11-28 | temp 0.7, effort high (recipe-like) | 1 | 52.8 | 48.2 | 29% |
| 2026-11-28 | same | 5 | 25.5 | 109.7 | 29% |

Recipe reference (2026-11-21, 256/400-token waves, temp 0.7, top_k 20, effort high): ~40–43 tok/s
single, 107.8–111 aggregate @ 5, draft acceptance ~20%. Aggregate matches; single-stream is
higher here (different prompts and output lengths, so not strictly comparable).

## giraffe with the co-producer cases (`giraffe-coproducer.yaml`, 2026-12-07)

[giraffe](https://github.com/0dust/giraffe) 0.1.0a3 with 12 of our own cases (built in this project from `giraffe/`; the same cases run in the Qwen4 project): conversation
in, Scribbletune clip parameters as JSON out, checked with a JSON Schema per case. Plain chat, no constrained
decoding, no tool calls. 14 min, no request errors.

| | Inkling 2 Mini, `medium`, temp 0.7 | Qwen4 FP8, `low`, temp 1.0 |
|---|---:|---:|
| all cases | **161 / 186 (87 %)** | 141 / 191 (74 %) |
| without the triad arp | **157 / 164 (96 %)** | 137 / 164 (84 %) |
| descending triad arp | 4 / 22 | 4 / 27 |
| patterns not filling whole bars, without the triad arp | 5 | 20 |
| extra text around the JSON | 0 | 5 |
| median answer time, 1 / 5 concurrent | 6.6 s / 11.9 s | 5.9 s / 12.5 s |
| slowest answer | 88 s | 41 s |
| median generated tokens (with reasoning) | 370 | 231 |

- Both models fail the triad arp the same way (`xxxxxx` at `8n`, 3/4 of a bar). The docs ask for one hit per note and
  for whole bars, but have no example that pads the pattern with rests, so this is probably a gap in the docs.
- Inkling's other misses: 4 of 16 change requests (9 or 15 steps), one 17-step pattern, and 2 breathing subs with only
  2 hits. The 3-hit minimum there is our own choice; the docs list `x---x---` as a sparse sub.
- Each model ran with its co-producer settings, so this compares setups, not models at equal effort. The case mix is
  random and differs slightly. Both were scored with the same corrected checks; total load time was the same.

### Rerun on Inkling after fixing the docs (2026-12-07)

Changed: a "fill whole bars" rule and a padded triad arp example in the Scribbletune overview doc, and the craft
rules (count the steps, fill the bar with rests). Cases and checks unchanged. Report: `runs-coproducer-docsfix/` in the Inkling project.

| Inkling 2 Mini, `medium` | Before | After |
|---|---:|---:|
| all cases | 161 / 186 (87 %) | **150 / 159 (94 %)** |
| descending triad arp | 4 / 22 | **20 / 20** |
| without the triad arp | 157 / 164 (96 %) | 130 / 139 (94 %) |
| patterns not filling whole bars, without the triad arp | 5 | 5 |
| median answer time, 1 / 5 concurrent | 6.6 s / 11.9 s | 6.9 s / 14.0 s |
| median generated tokens | 370 | 427 |

- The docs fix the triad arp, not the occasional miscount. Two of the 9 misses are a test artefact: Inkling wanted to
  call `get-progression`, which a plain chat case does not offer.
- **Pattern check in the co-producer:** `update_clip_params` now rejects patterns that do not fill whole bars. Live test
  with the real agent: 20 of 20 normal sessions delivered an on-grid clip. In 2 of the 16 sessions whose history was
  searched, the agent had miscounted (60 or 68 steps for 64) and fixed it in the same turn. A 17-step rhythm
  requested by the user was not stored; the agent offered 16 or 32 steps.
- Qwen4 was not rerun with the new docs.

## Findings / gotchas

- **Reasoning is on by default.** The chat template uses effort 0.9 ("high") when
  `reasoning_effort` is omitted. Accepted values: `none`, `minimal`, `low`, `medium`, `high`,
  `xhigh`, `max` or a number in [0, 0.99]; anything else raises a template error.
- **`reasoning_effort: "none"` still reasons a bit**: 289 chars for a trivial question and
  1,145 chars for the invoice extraction. Budget `max_tokens` accordingly (same observation as
  the recipe's troubleshooting doc).
- **Tool calls with `tool_choice: "auto"` work with reasoning off** as well, unlike Nemotron 3.5,
  which tended to answer from memory.
- **Warnings at startup (harmless):** `Draft model Inkling2DSparkModel does not support external
  multimodal embeddings` (the drafter sees text only on image prompts) and `Add N padding layers,
  may waste at most 12.50% / 350.00% KV cache memory` (KV group alignment; the resulting KV size
  matches the recipe). `Default vLLM sampling parameters have been overridden by the model's
  generation_config.json: {'temperature': 1.0}` means that requests without `temperature` sample
  at 1.0.
- **Dashboard metric names are unchanged** in this nightly: `make check-monitoring` finds every
  `vllm:*` series the shared dashboard uses, including `spec_decode_*`.
- Prefix-caching counters are exported even with `--no-enable-prefix-caching` (they stay at 0).

## Network: why Hugging Face downloads fail on this line

`make models` with the Hub's default **Xet** transfer failed 18 times in a row
(`CAS Client Error: Request middleware error: error sending request for url
(https://us.aws.cdn.hf.co/xorbs/…)`): the small files arrived, the 18 GB weight shard never
completed and restarted from scratch each time. With
`HF_HUB_DISABLE_XET=1` (plain HTTPS) the full 18.8 GiB came down at ~11 MB/s in 28 min with
**zero** failed attempts.

A watchdog (curl to huggingface.co with DNS/TCP/TLS timing showed:

| Window | Samples | Mean TCP connect to HF (CloudFront) | Slow (> 0.5 s) or failed |
|--------|--------:|------------------------------------:|-------------------------:|
| during the 11 MB/s download | 60 | 0.62 s | 14 (23 %): 1 connect timeout, lost pings, 1 FritzBox DNS timeout |
| idle afterwards | 144 | 0.10 s | 5 (3.5 %), no failures |


## Next steps

- Measure `PREFIX_CACHING=true` (chat/agent workloads with repeated history).
- Measure `KV_CACHE_DTYPE=fp8_e4m3` (recipe: +40 % KV tokens, slightly lower parallel throughput).
- Lower `GPU_MEMORY_UTILIZATION` (e.g. 0.5) for running next to other services, if the smaller
  KV pool is enough.

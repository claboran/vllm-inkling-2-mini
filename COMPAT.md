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

A watchdog (curl to huggingface.co with DNS/TCP/TLS timing, DNS via FritzBox and 1.1.1.1, ping
to gateway and 1.1.1.1, every 15 s) showed:

| Window | Samples | Mean TCP connect to HF (CloudFront) | Slow (> 0.5 s) or failed |
|--------|--------:|------------------------------------:|-------------------------:|
| during the 11 MB/s download | 60 | 0.62 s | 14 (23 %): 1 connect timeout, lost pings, 1 FritzBox DNS timeout |
| idle afterwards | 144 | 0.10 s | 5 (3.5 %), no failures |

- The gateway never failed, DNS answered in < 1 ms when it answered, and routing is correct
  (cable metric 100, Wi-Fi 600; no IPv6 default route, so v6 fails fast and clients fall back
  to v4). The problem is **not** on the Spark and **not** specific to Hugging Face.
- New connections slow down and time out **while the line is saturated**: a full download
  queue in the router or at the ISP (bufferbloat). Earlier in the day, during the Xet attempts,
  even `huggingface.co` itself timed out for minutes.
- **Why Xet suffers most:** it rebuilds each multi-GB file from many chunks fetched over many
  parallel, short-lived connections. On a saturated, lossy line some new connection eventually
  times out, a single failed chunk fails the whole file, and the next attempt starts that file
  over. Plain HTTPS keeps one long-lived connection per file and resumes `.incomplete` files at
  the byte offset, so every attempt makes progress.
- This matches the drops noted in `vllm-nemotron-3.5/COMPAT.md` ("on Wi-Fi and on cable").
- Possible fixes on the network side (not tested): shape the download below line rate in the
  FritzBox (Internet → Filter → Prioritization) to keep queues short, or ask the ISP.
- `make models` therefore defaults to `HF_HUB_DISABLE_XET=1`; `make models HF_HUB_DISABLE_XET=0`
  restores Xet.

## Next steps

- Measure `PREFIX_CACHING=true` (chat/agent workloads with repeated history).
- Measure `KV_CACHE_DTYPE=fp8_e4m3` (recipe: +40 % KV tokens, slightly lower parallel throughput).
- Lower `GPU_MEMORY_UTILIZATION` (e.g. 0.5) for running next to other services, if the smaller
  KV pool is enough.

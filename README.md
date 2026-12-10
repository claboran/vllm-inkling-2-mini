# vllm-inkling-2-mini

Run **Thinking Machines Inkling 2 Mini** (mixed NVFP4/MXFP8) with **vLLM** as an
OpenAI-compatible API on an NVIDIA **DGX Spark / GB10**, with Docker Compose. The API is published
on **all network interfaces** for use inside your LAN. Includes a smoke test for the features
applications usually depend on (reasoning on/off, streaming, strict JSON-schema output, tool
calls, image input), a small throughput benchmark and a Prometheus + Grafana stack with a
dashboard.

Based on the single-DGX-Spark recipe
[outsmartchad/inkling-2-mini-single-dgx-spark-vllm](https://github.com/outsmartchad/inkling-2-mini-single-dgx-spark-vllm)
(same image digest, model revision and serve flags), restructured into the same
`make` + `.env` + compose layout as `vllm-nemotron-3.5` and `llama-cpp-base`. Test results are in
[COMPAT.md](COMPAT.md).

---

## Contents

- [The model](#the-model)
- [Requirements](#requirements)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Using the API](#using-the-api)
- [Speculative decoding (DSpark)](#speculative-decoding-dspark)
- [Memory on GB10](#memory-on-gb10)
- [Monitoring](#monitoring)
- [Testing](#testing)
- [Security](#security)
- [Troubleshooting](#troubleshooting)
- [Repository layout](#repository-layout)
- [License](#license)

---

## The model

| | |
|---|---|
| Checkpoint | [`thinkingmachines/Inkling-2-Mini`](https://huggingface.co/thinkingmachines/Inkling-2-Mini), pinned to revision `ed40e7da625f…` |
| Size | ~26B total / ~3.5B active parameters (MoE), ~18.8 GiB on disk (mixed NVFP4/MXFP8) |
| Drafter | native DSpark draft block, shipped **inside** the checkpoint (`mtp.safetensors`); no second download |
| Context | 256k tokens (262,144) |
| Input | text + images (one image per prompt by default) |
| Reasoning | controlled per request with `chat_template_kwargs.reasoning_effort` (`none` / `high`) |
| License | Apache 2.0 |

## Requirements

| Component | Version / note |
|-----------|----------------|
| GPU | DGX Spark / GB10 (sm_121, 128 GB unified memory) |
| NVIDIA driver | ≥ 580 (CUDA 13) |
| Docker + Compose v2 | with the NVIDIA Container Toolkit (`docker run --rm --gpus all ubuntu nvidia-smi` must work) |
| Disk | ~35 GB for the image, ~20 GB for weights and caches |
| Python 3 | on the host, for the test scripts (stdlib only, no packages) |
| Free memory | ~85 GB at the default `GPU_MEMORY_UTILIZATION=0.70`: stop other GPU services (e.g. `vllm-nemotron`) first |

## Quick start

```bash
cp .env.example .env     # set RUN_UID/RUN_GID (`id -u` / `id -g`), API_KEY and GRAFANA_ADMIN_PASSWORD
make pull                # pull the pinned vLLM image (with retries)
make models              # download the pinned checkpoint into ./cache/huggingface
make check               # static checks: compose files, scripts, dashboard JSON
make up                  # start the server (first start takes several minutes)
make status              # wait for "health: ok" (~4 min on first start)
make smoke               # functional checks
make bench               # throughput at 1 and 5 parallel requests
make up-monitoring       # Prometheus + Grafana
make check-monitoring
```

The API is then at `http://<spark-ip>:8001/v1`. `make help` lists all targets; others are
`make status`, `make restart`, `make down`, `make shell` (bash in the image, e.g. for
`vllm serve --help`).

The first start is slow (weight loading, `torch.compile`, CUDA graph capture). The compile caches
are kept in `./cache`, so later starts are faster. The health check allows 20 minutes.

### Ports

Chosen so this stack can run next to the other projects on the same machine:

| Service | This project | vllm-nemotron-3.5 | llama-cpp-base |
|---------|-------------:|------------------:|---------------:|
| OpenAI API | **8001** (`0.0.0.0`) | 8000 | 8099 / 8098 / 8901 |
| Grafana | **3002** (`0.0.0.0`) | 3001 | 3000 |
| Prometheus | **9092** (`127.0.0.1`) | 9091 | 9090 |

All stacks join the shared Docker network `llm-metrics`. Ports not clashing does not mean memory
fits: see [Memory on GB10](#memory-on-gb10).

## Configuration

All settings are in `.env` (template: [`.env.example`](.env.example)). The `vllm serve` command
line is built from them by [`scripts/serve.sh`](scripts/serve.sh), which prints the final command
at the top of the log.

| Variable | Default | Meaning |
|----------|---------|---------|
| `VLLM_IMAGE` | `vllm/vllm-openai:inkling-2-mini@sha256:c2dc…` | pinned vLLM image (tag + digest) |
| `RUN_UID` / `RUN_GID` | `1000` | user the container runs as (owner of `./cache`) |
| `CACHE_DIR` | `./cache` | weights (`huggingface/`) and compile caches |
| `HF_TOKEN` | *(empty)* | not needed (public repo) |
| `BIND` / `PORT` | `0.0.0.0` / `8001` | host address and port; `127.0.0.1` = this host only |
| `API_KEY` | *(empty)* | Bearer token for `/v1/*`; **set it** when `BIND=0.0.0.0` |
| `MODEL` / `MODEL_REVISION` | `thinkingmachines/Inkling-2-Mini` / `ed40e7da…` | Hugging Face repo and pinned commit |
| `SERVED_MODEL_NAME` | `inkling-2-mini` | model name clients send in `"model"` |
| `MAX_MODEL_LEN` | `262144` | max tokens per request (prompt + output) |
| `MAX_NUM_SEQS` | `5` | max parallel sequences |
| `GPU_MEMORY_UTILIZATION` | `0.70` | share of total memory vLLM reserves, see [Memory](#memory-on-gb10) |
| `MAX_NUM_BATCHED_TOKENS` | `8192` | prefill chunk size per step |
| `KV_CACHE_DTYPE` | `auto` | `auto` or `fp8_e4m3` |
| `PREFIX_CACHING` | `false` | `true` reuses the KV cache of repeated prompt prefixes |
| `MAX_IMAGES` | `1` | images per prompt (`0` = text only) |
| `SPEC_METHOD` | `dspark` | `dspark` or `none` |
| `SPEC_TOKENS` | `7` | draft tokens per step (the native draft block needs 7) |
| `DRAFT_SAMPLE_METHOD` | `probabilistic` | `probabilistic` or `greedy` |
| `EXTRA_ARGS` | *(empty)* | additional `vllm serve` flags, appended verbatim |
| `HF_HUB_DISABLE_XET` | `1` | `make models` only: plain HTTPS downloads that resume; `0` = Hub's Xet transfer (see [COMPAT.md](COMPAT.md#network-why-hugging-face-downloads-fail-on-this-line)) |
| `RETRIES` | `5` | `make pull` / `make models` attempts |

Fixed flags (from the recipe) in `serve.sh`: `--reasoning-parser inkling`,
`--tool-call-parser inkling`, `--enable-auto-tool-choice`, `--safetensors-load-strategy prefetch`,
`--enable-prompt-tokens-details`. The container runs with `HF_HUB_OFFLINE=1`: the weights must
be downloaded with `make models` first.

After changing `.env`: `make restart`.

## Using the API

The log line that marks readiness in this vLLM nightly is `Starting vLLM server on http://0.0.0.0:8000`
(not `Application startup complete`).

Standard OpenAI API: `/v1/chat/completions`, `/v1/completions`, `/v1/models`, plus `/health` and
`/metrics` (Prometheus). Add `-H "Authorization: Bearer $API_KEY"` if a key is set.

### Chat

```bash
curl http://<spark-ip>:8001/v1/chat/completions \
  -H "Authorization: Bearer $API_KEY" -H 'Content-Type: application/json' -d '{
  "model": "inkling-2-mini",
  "messages": [{"role": "user", "content": "Explain KV caching in two sentences."}],
  "chat_template_kwargs": {"reasoning_effort": "none"},
  "max_tokens": 4096
}'
```

Reasoning is controlled with `chat_template_kwargs.reasoning_effort`. The reasoning text is
returned in a separate field of the message (`reasoning`), the answer in `content`. The chat
template (`chat_template.jinja`) maps the value to a "Thinking effort level" system line:

| `reasoning_effort` | Level | |
|--------------------|------:|---|
| `"none"` | 0 | answer directly; the model **still reasons briefly** (measured: ~300 chars on a trivial question) |
| `"minimal"` / `"low"` | 0.1 / 0.2 | |
| `"medium"` | 0.7 | |
| `"high"` | 0.9 | **default when the field is omitted** |
| `"xhigh"` / `"max"` | 0.99 | |
| a number | 0.0–0.99 | any other value raises a template error (HTTP 400) |

So a request without `chat_template_kwargs` **thinks at high effort**. For latency-sensitive
calls (extraction, classification, short answers) send `"reasoning_effort": "none"`, and in any
case leave enough `max_tokens` for the reasoning. The checkpoint's generation config sets
`temperature 1.0`; the recipe's decode benchmark used `temperature 0.7, top_k 20`.

### Structured output (JSON schema)

vLLM enforces a JSON schema with constrained decoding, so `content` is always valid JSON for the schema:

```json
{
  "model": "inkling-2-mini",
  "messages": [{"role": "user", "content": "<invoice text>"}],
  "temperature": 0,
  "chat_template_kwargs": {"reasoning_effort": "none"},
  "response_format": {
    "type": "json_schema",
    "json_schema": {"name": "invoice", "strict": true, "schema": { "type": "object", "...": "..." }}
  }
}
```

**Schema `description` fields are not shown to the model.** vLLM uses the schema only to constrain
the output. Put format requirements (dates, units, …) into the prompt, or enforce them with
`pattern` in the schema, e.g. `{"type": "string", "pattern": "^[0-9]{4}-[0-9]{2}-[0-9]{2}$"}`.

### Tool calls

`tools` work as in the OpenAI API (parser `inkling`, `tool_choice: "auto"`).

Measured: one clean call with `tool_choice: "auto"` at effort `high` **and** `none`, and the
model uses a returned tool result correctly (see [COMPAT.md](COMPAT.md)).

### Images

One image per prompt (`MAX_IMAGES`), as a URL or a base64 data URL:

```json
{
  "model": "inkling-2-mini",
  "messages": [{"role": "user", "content": [
    {"type": "image_url", "image_url": {"url": "data:image/png;base64,iVBORw0KGgo..."}},
    {"type": "text", "text": "What is in this picture?"}
  ]}]
}
```

### Python (OpenAI client)

```python
from openai import OpenAI

client = OpenAI(base_url="http://<spark-ip>:8001/v1", api_key="<API_KEY>")
r = client.chat.completions.create(
    model="inkling-2-mini",
    messages=[{"role": "user", "content": "Hello!"}],
    extra_body={"chat_template_kwargs": {"reasoning_effort": "none"}},
)
print(r.choices[0].message.content)
```

## Speculative decoding (DSpark)

The checkpoint contains a small native draft block. Each step it proposes 7 tokens, and the main
model verifies them all in one forward pass; every accepted token saves a full decoding step. The
output distribution is the same as without speculation, only the speed changes.

Recipe measurements (one DGX Spark, 256-token waves):

| Variant | 1 request (tok/s) | 5 parallel, aggregate (tok/s) |
|---------|------------------:|------------------------------:|
| DSpark, probabilistic (default) | ~40 | ~109–111 |
| DSpark, greedy drafter | 38.8 | 102.5 |
| no speculation (`SPEC_METHOD=none`) | 37.8 | 108.8 |
| FP8 KV cache (`KV_CACHE_DTYPE=fp8_e4m3`) | 41.0 | 107.8 |

Measured here (`make bench`, 1024 tokens, temperature 0, effort `none`): **50–56 tok/s** for a
single request, **112–115 tok/s** aggregate at 5 parallel requests, draft acceptance ~30 %.
With the recipe's sampling (temperature 0.7, effort `high`): 52.8 / 109.7 tok/s. Details in
[COMPAT.md](COMPAT.md).

## Memory on GB10

At startup vLLM **reserves** `GPU_MEMORY_UTILIZATION × total memory`: weights, activations and
CUDA graphs, with **all the rest used as KV cache**. On GB10, CPU and GPU share the same 128 GB
(about 121 GB visible), so this reservation is taken away from the OS and every other process.

Measured at the default `GPU_MEMORY_UTILIZATION=0.70`:

| | |
|---|---:|
| weights (main model + DSpark block) | 19.1 GiB |
| KV cache | 61.4 GiB = **605,193 tokens** (2.31 full 256k requests) |
| resident under load | 81.2 GB; the system keeps ~29 GB available |

- vLLM refuses to start if less memory is free than requested. Stop other GPU services
  (`vllm-nemotron` reserves ~48 GB, llama.cpp containers their model size) or lower the value.
- The pool is shared by all requests: 5 parallel requests at the full 256k would need 1.3M token
  slots, more than the pool holds. Long-context requests in parallel queue up (`waiting`) or get
  preempted; that is fine for typical chat/agent traffic.
- `KV_CACHE_DTYPE=fp8_e4m3` gives ~40 % more KV tokens at the same memory, with a small
  long-prefill and parallel-throughput cost (recipe measurement).
- The startup log tells you what you got: `GPU KV cache size: N tokens` and
  `Maximum concurrency for 262,144 tokens per request: X`.

## Monitoring

vLLM exposes Prometheus metrics on `/metrics`. [`compose.monitoring.yaml`](compose.monitoring.yaml)
adds Prometheus and Grafana with a provisioned dashboard. Grafana listens on all interfaces
(login required); Prometheus stays on localhost because it has no authentication.

```bash
# once: set GRAFANA_ADMIN_PASSWORD in .env (openssl rand -base64 24)
make up-monitoring      # Grafana on 0.0.0.0:3002 (login required), Prometheus on 127.0.0.1:9092
make check-monitoring   # Prometheus/Grafana up, vLLM scraped, vllm:* series present, dashboard provisioned
make logs-monitoring
make down-monitoring
```

Open `http://<spark-ip>:3002` and log in as `GRAFANA_ADMIN_USER`. The dashboard
**"vLLM Inkling"** is the home page.

```
 vllm-inkling :8000 ── network "llm-metrics" ──► prometheus (scrape every 5 s) ──► grafana :3002 ◄── browser (LAN)
```

Prometheus reaches vLLM by container name on the container port, so `BIND`/`PORT` do not
matter. `llm-metrics` is an `external` network (created by `make network`, which `make up` and
`make up-monitoring` run), so the two stacks start and stop independently.

**Dashboard "vLLM Inkling"** (filter by model name):

| Row | Panels |
|-----|--------|
| Overview | server up · generation tok/s now · running · waiting · KV cache used · tokens and requests in range |
| Throughput | generation tok/s · prompt tok/s (total / from prefix cache) · requests finished by reason · prefix cache hit ratio |
| Latency | time to first token p50/p95/p99 · inter-token latency · end-to-end p50/p95 · queue/prefill/decode time · decode tok/s per request |
| Concurrency & KV cache | running/waiting · KV cache usage · preemptions · prompt and output length per request |
| Speculative decoding | draft acceptance rate · mean acceptance length · acceptance by draft position |

| Variable | Default | Meaning |
|----------|---------|---------|
| `GRAFANA_BIND` | `0.0.0.0` | host address for Grafana; `127.0.0.1` = this host only |
| `GRAFANA_PORT` | `3002` | Grafana host port |
| `GRAFANA_ADMIN_USER` / `GRAFANA_ADMIN_PASSWORD` | `admin` / *(required)* | Grafana login; the stack does not start without a password |
| `GRAFANA_ROOT_URL` | *(empty)* | public URL, e.g. `http://spark.local:3002`, for links Grafana generates |
| `PROMETHEUS_BIND` / `PROMETHEUS_PORT` | `127.0.0.1` / `9092` | Prometheus host address and port (no authentication: keep it local) |
| `PROMETHEUS_RETENTION` | `30d` | how long metrics are kept |
| `PROMETHEUS_VERSION` / `GRAFANA_VERSION` | `v3.16.0` / `13.3.1` | image tags |

Notes:

- `GRAFANA_ADMIN_PASSWORD` is only applied when Grafana creates its database (first start).
  To change it later: `docker compose -f compose.monitoring.yaml --profile monitoring exec grafana grafana cli admin reset-admin-password '<new>'`,
  then update `.env` (`make check-monitoring` uses it).
- With speculative decoding, vLLM emits several tokens per step, so **inter-token latency** is
  the time between chunks; use **Decode speed per request** for tok/s per request.
- The prefix-cache panels stay empty while `PREFIX_CACHING=false`.
- After bumping `VLLM_IMAGE`, run `make check-monitoring`: it fails if metric names changed.
- The dashboard can be edited in Grafana, but the provisioned file can overwrite those changes.
  To keep them, export the JSON to `monitoring/grafana/dashboards/vllm.json`.

## Testing

```bash
make check    # static: compose files valid, shell/Python syntax, dashboard JSON (no GPU needed)
make smoke    # or: scripts/smoke_test.py --base-url http://host:8001/v1 --api-key KEY
```

Both scripts read `.env` themselves (port, `API_KEY`, model name), so they also work when
called directly; real environment variables and flags take precedence.

Smoke checks: model listed · chat with `reasoning_effort` none and high (reasoning separated from
content) · streaming with usage and `[DONE]` (the recipe's "READY" check) · strict `json_schema`
extraction of a German invoice with effort none and high (all fields checked) · tool call with
`auto` at effort high and none · tool-result round trip · image input (a generated red/blue PNG) ·
unauthenticated request rejected (if `API_KEY` is set). Exit code = number of failures.

```bash
make bench                                          # concurrency 1 and 5, temperature 0
scripts/bench.py --concurrency 1 2 5 --max-tokens 2048
scripts/bench.py --temperature 0.7 --thinking       # reasoning_effort=high
```

Reports median tokens/s per request, aggregate tokens/s and the draft acceptance rate (from
`/metrics`). Two warm-up requests are excluded. For clean numbers, nothing else should be running
on the GPU.

### Co-producer cases with giraffe

[giraffe](https://github.com/0dust/giraffe) is a test suite for LLM endpoints. Here it runs our own 12 cases
(clip parameters as JSON, checked against the Scribbletune rules) instead of its built-in workloads. The builder uses copies
of the Scribbletune docs and the co-producer's craft rules in `giraffe/` (sources in [giraffe/README.md](giraffe/README.md)).

```bash
python3 -m venv .venv-giraffe
.venv-giraffe/bin/pip install giraffe-llm==0.1.0a3
set -a; . ./.env; set +a      # API_KEY
.venv-giraffe/bin/python scripts/build_giraffe_pack.py
.venv-giraffe/bin/giraffe run --config giraffe-coproducer.yaml \
  --request-pack giraffe-coproducer-pack.json --output runs-new   # must be a new directory
```

Result: 161 of 186 answers correct (87 %), Qwen4-35B 74 %; after fixing the Scribbletune docs 150 of 159 (94 %). Details in [COMPAT.md](COMPAT.md).

## Security

- The API is published on **all interfaces** (`BIND=0.0.0.0`) so other machines in your network
  can use it. **Set `API_KEY`** (`openssl rand -hex 32`); without it anyone who can reach port
  8001 can use the model. For this host only, set `BIND=127.0.0.1`.
- Ports published by Docker bypass `ufw` rules. To narrow access, set `BIND` / `GRAFANA_BIND` to a
  specific LAN or VPN address.
- Traffic is plain HTTP. Fine on a trusted LAN; across untrusted networks use a VPN, an SSH
  tunnel (`ssh -L 8001:127.0.0.1:8001 <host>`) or a TLS reverse proxy.
- vLLM's `/metrics` and `/health` are not protected by `API_KEY` (only `/v1/*` is). They contain
  counters and the model name, no prompts.
- Monitoring: Grafana requires a login (`GRAFANA_ADMIN_PASSWORD`, no default, anonymous access
  off); Prometheus has no authentication and is bound to localhost.
- The vLLM container runs as your user (not root) with all capabilities dropped and
  `no-new-privileges`, offline (`HF_HUB_OFFLINE=1`), and only mounts `./cache` and `serve.sh`
  (read-only).

## Troubleshooting

| Symptom | Cause / fix |
|---------|-------------|
| `Free memory on device … is less than desired GPU memory utilization` | other processes use the unified memory → stop them (e.g. `vllm-nemotron`) or lower `GPU_MEMORY_UTILIZATION` |
| `… max seq len … larger than the maximum number of tokens that can be stored in KV cache` | lower `MAX_MODEL_LEN`, raise `GPU_MEMORY_UTILIZATION` or use `KV_CACHE_DTYPE=fp8_e4m3` |
| `LocalEntryNotFoundError` / cannot find model files at startup | weights not downloaded (`make models`) or `MODEL_REVISION` differs from the downloaded one |
| container `unhealthy` during the first start | compile + CUDA graph capture take minutes; watch `make logs` |
| empty `content`, `finish_reason: length` | reasoning used up `max_tokens` (can happen even with effort `none` on hard prompts) → raise `max_tokens` |
| permission errors in `./cache` | `RUN_UID`/`RUN_GID` in `.env` do not match the owner of `./cache` |
| `401 Unauthorized` | `API_KEY` is set: send `Authorization: Bearer <key>` |
| Grafana panel shows *No data* / server DOWN | vLLM still loading, or created before monitoring existed → `make restart`; then `make check-monitoring` |
| `set GRAFANA_ADMIN_PASSWORD in .env` | `make up-monitoring` refuses to start Grafana without a password |
| Docker Hub / Hugging Face timeouts | `make pull` and `make models` retry (`RETRIES=5`, e.g. `make models RETRIES=40`); completed layers/files are kept |
| `CAS Client Error … us.aws.cdn.hf.co/xorbs/…` during `make models` | Xet transfer broken by a flaky uplink. `make models` uses plain HTTPS by default (`HF_HUB_DISABLE_XET=1`), which resumes partial files; see [COMPAT.md](COMPAT.md) |

## Repository layout

```
.
├── compose.yaml             # vLLM service (GPU, port, caches, health check)
├── compose.monitoring.yaml  # Prometheus + Grafana
├── .env.example             # all settings, copy to .env
├── Makefile                 # pull / models / check / up / down / logs / smoke / bench, *-monitoring
├── monitoring/
│   ├── prometheus/prometheus.yml    # scrape config (vllm-inkling:8000)
│   └── grafana/                     # datasource + dashboard provisioning, dashboards/vllm.json
├── scripts/
│   ├── serve.sh             # container entrypoint: builds `vllm serve …` from env
│   ├── smoke_test.py        # functional checks (stdlib only)
│   ├── bench.py             # throughput benchmark (stdlib only)
│   └── monitoring-check.sh  # checks the monitoring stack
├── giraffe-coproducer.yaml  # giraffe config for the co-producer cases
├── COMPAT.md                # tested combinations and measured results
└── cache/                   # (git-ignored) weights + compile caches
```

## License

The model weights are under Apache 2.0
([model card](https://huggingface.co/thinkingmachines/Inkling-2-Mini)); vLLM under Apache 2.0.
The serve flags follow the MIT-licensed recipe
[outsmartchad/inkling-2-mini-single-dgx-spark-vllm](https://github.com/outsmartchad/inkling-2-mini-single-dgx-spark-vllm).

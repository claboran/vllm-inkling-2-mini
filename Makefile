# Convenience targets. Settings come from .env (copy .env.example).
-include .env
export
VLLM_IMAGE     ?= vllm/vllm-openai:inkling-2-mini@sha256:c2dc759f5984f69c1e2418c6af7c26eb756f5ed2a8934c768ae1253645d1449e
CACHE_DIR      ?= ./cache
MODEL          ?= thinkingmachines/Inkling-2-Mini
MODEL_REVISION ?= ed40e7da625f594fc9c4990f5f66be24873c22d7
BENCH_ARGS     ?= --concurrency 1 5
MON_COMPOSE    := docker compose -f compose.monitoring.yaml --profile monitoring

# Xet off by default: on a flaky uplink one failed Xet chunk request fails the whole shard and the
# next attempt starts over; plain HTTPS resumes .incomplete files at the byte offset. HF_HUB_DISABLE_XET=0 to use Xet.
HF_HUB_DISABLE_XET ?= 1
HF_RUN = docker run --rm --user $(shell id -u):$(shell id -g) \
	-e HOME=/cache/home -e HF_HOME=/cache/huggingface -e HF_TOKEN \
	-e HF_HUB_DOWNLOAD_TIMEOUT=90 -e HF_HUB_DISABLE_XET \
	-v $(abspath $(CACHE_DIR)):/cache --entrypoint hf $(VLLM_IMAGE)

.PHONY: help network pull cache-dir models check up down restart logs status smoke bench shell \
        up-monitoring down-monitoring logs-monitoring check-monitoring

help:  ## list targets
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | sed -E 's/:.*## /\t/' | expand -t 20

network:  ## shared Docker network for Prometheus scraping (external in both compose files)
	@docker network inspect llm-metrics >/dev/null 2>&1 || docker network create llm-metrics

RETRIES ?= 5
# $(call retry,command): run up to RETRIES times, fail if every attempt failed (partial downloads are kept)
retry = for i in $$(seq 1 $(RETRIES)); do $(1) && exit 0; echo "attempt $$i/$(RETRIES) failed"; sleep 10; done; exit 1

pull:  ## pull the pinned vLLM image (with retries)
	@$(call retry,docker pull --platform linux/arm64 $(VLLM_IMAGE))

cache-dir:
	@mkdir -p $(CACHE_DIR)/home $(CACHE_DIR)/huggingface $(CACHE_DIR)/vllm $(CACHE_DIR)/triton $(CACHE_DIR)/xdg

models: cache-dir  ## download the pinned checkpoint revision (incl. DSpark drafter) into CACHE_DIR
	@$(call retry,$(HF_RUN) download $(MODEL) --revision $(MODEL_REVISION))

check:  ## static checks: compose files, shell and Python syntax (no GPU needed)
	docker compose config -q
	GRAFANA_ADMIN_PASSWORD=x $(MON_COMPOSE) config -q
	bash -n scripts/serve.sh scripts/monitoring-check.sh
	python3 -m py_compile scripts/smoke_test.py scripts/bench.py
	python3 -c "import json; json.load(open('monitoring/grafana/dashboards/vllm.json'))"
	@echo "check: ok"

up: cache-dir network  ## start the server
	docker compose up -d
down:  ## stop the server
	docker compose down
restart: network  ## recreate the server (after changing .env)
	docker compose up -d --force-recreate
logs:  ## follow server logs
	docker compose logs -f --tail 200
status:  ## container state + /health
	@docker compose ps
	@curl -fsS http://127.0.0.1:$${PORT:-8001}/health >/dev/null && echo "health: ok" || echo "health: not ready"

smoke:  ## functional checks against the running server
	python3 scripts/smoke_test.py

bench:  ## throughput at concurrency 1 and 5
	python3 scripts/bench.py $(BENCH_ARGS)

shell:  ## shell in the image (for vllm --help etc.)
	docker run --rm -it --gpus all --entrypoint bash $(VLLM_IMAGE)

# --- monitoring: Prometheus + Grafana (compose.monitoring.yaml, Grafana :3002, Prometheus 127.0.0.1:9092) ---
up-monitoring: network  ## start Prometheus + Grafana
	$(MON_COMPOSE) up -d
down-monitoring:  ## stop Prometheus + Grafana
	$(MON_COMPOSE) down
logs-monitoring:
	$(MON_COMPOSE) logs -f --tail 100
check-monitoring:  ## Prometheus/Grafana up, vLLM scraped, dashboard provisioned
	scripts/monitoring-check.sh

# HELIOS make targets. Targets not built yet say so and fail.
.PHONY: thesis c1-service c1-sim setup up down fleet test test-int models lint certs eval data data-sample help

setup:
	uv sync --all-packages --all-extras
	@command -v pre-commit >/dev/null && pre-commit install || echo "pre-commit not set up yet"

test:
	uv run pytest

# Build derived tables (data/derived/*.parquet) from the raw downloads. Offline, idempotent.
data:
	uv run helios-ingest build

# Same from the committed 14-day sample (no network) into data/sample/.
data-sample:
	uv run helios-ingest --data tests/fixtures/sample_14d build --out data/sample \
	  --cal-start 2026-04-01 --cal-end 2026-05-31

# Simulated plant register (data/derived/plants.parquet) until real plant data arrives.
fleet:
	uv run helios-fleet

lint:
	uv run ruff check shared platform components sim tests
	uv run mypy --strict shared/helios_common/src platform/ingest/src sim/fleet/src

# make eval C=c1 CONFIG=m0_data_check
eval:
	@test -n "$(C)" -a -n "$(CONFIG)" || (echo "usage: make eval C=c1 CONFIG=<name>"; exit 2)
	@case "$(C)" in \
	  c1) uv run python -m c1_curtailment.run components/c1_curtailment/eval/configs/$(CONFIG).yaml ;; \
	  *) echo "eval for $(C) not yet implemented"; exit 1 ;; \
	esac

# Every C1 thesis table and figure, in order (needs the raw downloads; stops at the first error).
C1_THESIS = m0_data_check calibration_select baseline surplus allocation_m3 \
            model_select model_select_intraday candidates ablation_forecasts allocation
thesis: data fleet
	@for c in $(C1_THESIS); do echo "== $$c"; $(MAKE) --no-print-directory eval C=c1 CONFIG=$$c || exit 1; done

# C1 service: HTTP API on port 8001, and one simulated day driven by the C1 runner.
c1-service:
	uv run uvicorn c1_curtailment.service.api:app --port 8001
c1-sim:
	uv run python -m c1_curtailment.service.runner --start $${START:-2026-04-30T18:00+05:30} \
	  --hours $${HOURS:-24} --speed $${SPEED:-60}

up down test-int models certs:
	@echo "make $@: not yet implemented"; exit 1

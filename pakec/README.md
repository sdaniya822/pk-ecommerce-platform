# Pakistan E-Commerce Price Intelligence Platform

Academic data-engineering project. It collects product prices from **Daraz** (with Daraz's permission) and **Telex / Telemart**, stores immutable raw snapshots in a local data lake, cleans, normalises and matches products with **PySpark**, loads a **SQLite** star-schema warehouse, and serves a **Plotly Dash** dashboard (port 3000), an **AI shopping assistant** and a **daily price digest**. Everything is orchestrated by **Apache Airflow**.

See [docs/architecture.md](docs/architecture.md), [docs/source_analysis.md](docs/source_analysis.md) (permissions and compliance) and [docs/data_dictionary.md](docs/data_dictionary.md).

## Project layout

```text
collectors/        daraz_collector.py, telex_collector.py, telex_ucp.py (official catalog API), common.py (polite HTTP, robots.txt, raw lake writer)
processing/core.py cleaning / normalisation / matching rules shared by Spark and tests
spark_jobs/        clean_data, normalize_products, match_products, detect_price_changes
database/          schema.sql, load_data.py (single DB writer), warehouse.db (generated)
dags/              ecommerce_pipeline.py (Airflow DAG `ecommerce_data_pipeline`)
pipeline_tasks.py  task functions used by the DAG + local runner
ai_assistant/      tools.py (fixed read-only functions), assistant.py, daily_digest.py
dashboard/         app.py, pages/, components/, charts.py, assets/style.css
evaluate_matching.py  export a labelling sheet from real data and score precision/recall
tests/             pytest suite (72 tests) + labelled fixtures
ucp/               agent_profile.json + _headers (host for the Telex catalog API)
data/              raw/, processed/, rejected/, quality/, logs/ (generated); sample/ (labelled dev sample)
```

## Quick start (local, Windows / macOS / Linux)

```powershell
python -m pip install -r requirements.txt
copy .env.example .env        # cp on macOS/Linux
python pipeline_tasks.py --date 2026-12-07       # collect -> process -> load -> digest
python -m dashboard.app                          # http://localhost:3000
```

Run single stages:

```powershell
python -m collectors.daraz_collector --date 2026-12-07
python -m collectors.telex_collector --date 2026-12-07            # or --sample (labelled dev data)
python -m spark_jobs.clean_data --date 2026-12-07
python -m spark_jobs.normalize_products --date 2026-12-07
python -m spark_jobs.match_products --date 2026-12-07
python -m spark_jobs.detect_price_changes --date 2026-12-07
python -m database.load_data --date 2026-12-07
python -m ai_assistant.daily_digest --date 2026-12-07
python -m ai_assistant.assistant "Which store is cheaper for Samsung Galaxy A17?"
python -m pytest -q
```

**Processing engine.** `PROCESSING_ENGINE=spark` uses PySpark and needs Java 17. `auto` (the default) falls back to the pyarrow engine when no Java is found and logs a warning. Both run the same rule functions. Docker always uses Spark.

## Full stack with Docker (Airflow + Spark + dashboard)

```powershell
docker compose up --build
```

* Airflow: http://localhost:8080. The `admin` password is printed in `docker compose logs airflow` and saved under `airflow_home/`. Unpause `ecommerce_data_pipeline`; it runs daily at 02:00 PKT, or trigger it manually.
* Dashboard: http://localhost:3000

DAG: `collect_daraz` + `collect_telex` → `validate_raw` → `archive_raw` → `spark_clean` → `spark_normalize` → `spark_match` → `spark_price_changes` → `load_warehouse` → `daily_digest` → `log_pipeline_results` (runs even after failures). Tasks retry 2–3 times with exponential back-off. Every task's status and record counts land in `pipeline_logs`.

## AI assistant and digest

* Without Anthropic credentials, the assistant uses a deterministic rule-based router over the same fixed tools.
* With credentials (`ant auth login`, or set `ANTHROPIC_API_KEY`), Claude (`claude-opus-5-5`, configurable through `ANTHROPIC_MODEL`) picks the tools. It never sees SQL and can only call `search_products`, `compare_sellers`, `get_price_history`, `get_price_changes`, `top_discounts` and `brand_summary`. Requests enable Anthropic's server-side refusal fallback.
* The digest's figures always come from SQL. `DIGEST_USE_LLM=1` lets Claude reword them, and that text is rejected if it contains any number that is not in the figures.

## Current data status (2026-12-07)

* **Daraz:** real data. Today's snapshot holds 790 raw records from 12 category and brand pages, giving 471 distinct products after cleaning. An earlier test snapshot from the same day (800 records) is kept unchanged next to it.
* **Telex:** every product-data endpoint rate-limits our identified collector (`429 local_rate_limited`), and the store's agent policy asks for Web Bot Auth. Two routes are ready: (1) send the drafted permission request in [docs/telex_permission_email.md](docs/telex_permission_email.md); (2) host the agent profile per [docs/ucp_profile_hosting.md](docs/ucp_profile_hosting.md) and set `TELEX_STRATEGY=ucp` to use Telex's official catalog API. Until then, the warehouse holds a **clearly labelled 24-record development sample**, flagged in the dashboard and the digest. Replace it with collected data before evaluation.
* **Price history:** builds up from the first run. Change detection and discount verification need further daily runs (7+ days for discount verdicts).

## Evaluation

| Metric | Where |
|---|---|
| Collection success, completeness, rejects, duplicates | `data_quality_logs`, dashboard → Data quality |
| Matching precision / recall | `pytest tests/test_matching.py -s` (labelled pairs); on real data: `python evaluate_matching.py export`, label `docs/match_labelling.csv`, then `python evaluate_matching.py score` |
| Price / discount calculations | `tests/test_cleaning.py`, `tests/test_database.py` |
| Assistant answers vs SQL | `tests/test_assistant.py` |
| Pipeline reliability | `pipeline_logs`, Airflow run history |

## Common errors

| Symptom | Fix |
|---|---|
| `CERTIFICATE_VERIFY_FAILED` | `pip install truststore` (already in requirements; it uses the OS certificate store) |
| `No Java runtime found - using local engine` | install Java 17 and set `JAVA_HOME`, or use Docker |
| Telex `HTTP 429 ... local_rate_limited` | see the options in docs/source_analysis.md; meanwhile `TELEX_USE_SAMPLE=1` |
| `CollectionBlocked: HTTP 403` | the source refused access; the collector stops by design. Check your permission scope |
| Dashboard shows "Warehouse not found" | run the pipeline first |
| Dashboard charts stay blank | install `waitress` (the Flask dev server can drop the large plotly.js bundle on Windows) |
| `validate_raw` fails | a collector produced no snapshot; see `data/logs/runs/<date>/collect_*.json` |

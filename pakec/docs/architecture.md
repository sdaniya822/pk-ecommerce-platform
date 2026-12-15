# Architecture

```mermaid
flowchart LR
  subgraph Collect["1 · Collection (Python, polite HTTP)"]
    D[daraz_collector<br/>category JSON pages] 
    T[telex_collector<br/>Shopify public feed / sitemap]
  end
  subgraph Lake["2 · Raw data lake (local, immutable)"]
    R[(data/raw/source=*/date=*/<br/>products.json + _manifest.json)]
  end
  subgraph Spark["3 · PySpark jobs"]
    C[clean_data] --> N[normalize_products] --> M[match_products]
    N --> P[detect_price_changes]
  end
  subgraph Processed["Parquet"]
    PP[(processed/clean, products,<br/>product_matches, price_history)]
    RJ[(rejected/&lt;source&gt;/date=*)]
  end
  subgraph WH["4 · SQLite warehouse (star schema)"]
    W[(warehouse.db)]
  end
  subgraph Serve["5 · Serving (read-only)"]
    DASH[Plotly Dash :3000]
    AI[AI assistant<br/>fixed tools]
    DG[daily_digest]
  end
  D --> R
  T --> R
  R --> C
  C --> RJ
  C & N & M & P --> PP
  PP --> L[load_data<br/>single writer] --> W
  W --> DG --> W
  W --> DASH
  W --> AI
  A{{Airflow DAG<br/>ecommerce_data_pipeline}} -. orchestrates .-> Collect & Spark & L & DG
```

## Layers

| Layer | Code | Output |
|---|---|---|
| Collection | `collectors/` | one raw snapshot per source per day, never overwritten (a second run the same day is written next to the first and the manifest points at the newest) |
| Raw lake | `collectors/common.write_raw_snapshot`, `pipeline_tasks.archive_raw` | `data/raw/source=<s>/date=<d>/`; files are made read-only after validation |
| Cleaning | `spark_jobs/clean_data.py` → `processing/core.clean_record` | `processed/clean/`, `rejected/<s>/date=<d>/rejected.json`, `quality/date=<d>/clean_stats.json` |
| Normalisation | `spark_jobs/normalize_products.py` → `normalize_record` | `processed/products/` (original + normalised columns) |
| Matching | `spark_jobs/match_products.py` → `match_score` | `processed/product_matches/` |
| Price changes | `spark_jobs/detect_price_changes.py` | `processed/price_history/` |
| Warehouse | `database/schema.sql`, `database/load_data.py` | `database/warehouse.db` |
| Digest | `ai_assistant/daily_digest.py` | `daily_digest` table |
| Serving | `dashboard/`, `ai_assistant/assistant.py` | read-only (`mode=ro`) |

## Design decisions

* **One rule set, two engines.** Record-level rules live in `processing/core.py` as plain functions. Spark jobs apply them through RDD maps / UDFs; the `local` engine (pyarrow) applies the same functions for machines without Java and for unit tests. Docker/Airflow forces `PROCESSING_ENGINE=spark`.
* **Idempotent daily loads.** Each task writes date partitions; the loader deletes and re-inserts a day's facts in one transaction, and `UNIQUE(product_id, date_id)` makes duplicate snapshots impossible.
* **Single DB writer.** Only `load_warehouse`, `daily_digest` and `log_pipeline_results` write, strictly in sequence. Tasks log to JSON files which the loader copies into `pipeline_logs`. The dashboard and the assistant open SQLite with `mode=ro`; WAL mode lets them read while the pipeline writes.
* **Conservative matching.** Hard blockers (brand, category, accessory, used/refurbished, storage, RAM, model number, variant words such as Pro/Max/5G, series words such as Tab/Hot/Smart) run before any fuzzy similarity. Only high/medium pairs reach `v_comparison`; low pairs are stored but never shown as comparisons. Daraz is a marketplace, so each Daraz listing gets at most one Telex partner, while a Telex product can be matched by several Daraz sellers.
* **Discounts are verified against our own history.** `top_discounts` / the digest compare today's price with the average of our recorded prices over the previous 30 days and need at least 7 earlier snapshots before calling a discount *supported*. Until then the verdict is `insufficient_history`.
* **No invented numbers.** Digest figures come from SQL; an optional LLM rewording is discarded if it contains any number not present in those figures. The assistant can only call fixed parameterised functions.

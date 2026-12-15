# Pakistan E-Commerce Price Intelligence Platform — Claude Presentation Brief

> Purpose: Give this document to Claude to understand the full project and create a PowerPoint (`PPTX`), speaker script, presentation outline, demo flow, poster/summary, and final-year-project report section. The project is an academic data-engineering implementation, not a claim of complete live market coverage.

## 1. Project title

**Pakistan E-Commerce Price Intelligence Platform**

Alternative titles:
- Daraz vs Telex (Telemart) Daily Price Intelligence
- Building an Academic Cross-Store Price Comparison and Data Pipeline
- A Data Lake–Warehouse–Dashboard System for Pakistani E-Commerce Prices

## 2. One-sentence summary

This project automatically collects publicly accessible product information from Daraz and Telex, cleans and matches the listings, stores daily prices in a SQLite warehouse, and presents cross-store comparisons, price history, discount analysis, data-quality results, and a database-grounded AI shopping assistant.

## 3. Short elevator pitch

Pakistani shoppers often compare prices manually across e-commerce stores. This platform collects Daraz and Telex product listings, standardises names and specifications, finds likely matches between the stores, records price changes over time, and provides a dashboard and AI assistant. It is built as a complete data-engineering pipeline with collection, a raw data lake, PySpark processing, a star-schema warehouse, orchestration, testing, and serving layers.

## 4. Problem statement

Customers cannot easily answer questions such as:
- Which store is cheaper for the same phone or laptop?
- Did a displayed discount occur relative to previous recorded prices?
- Did a product's price increase or decrease today?
- How does the average price of brands differ across stores?
- Which product listings are likely to refer to the same item despite different titles?

The underlying problem is that product listings are fragmented, inconsistently named, available in different formats, and time-sensitive. A static web-scraped list would become stale quickly. The project therefore uses daily snapshots and historical facts.

## 5. Objectives

1. Collect product data politely and lawfully from approved or public sources.
2. Preserve immutable raw snapshots as traceable evidence.
3. Clean, validate, reject, normalise, and de-duplicate product records.
4. Extract useful attributes such as brand, RAM, storage, model key, accessory status, and condition.
5. Match Daraz listings to Telex listings conservatively using hard rules and a fuzzy score.
6. Build a star-schema warehouse with dimensions and facts.
7. Detect daily price and stock changes.
8. Provide a Plotly Dash dashboard on port 3000.
9. Verify discounts against the project's own historical prices rather than trusting the original/list price alone.
10. Provide an AI shopping assistant that only accesses fixed, read-only database tools.
11. Add pipeline monitoring and automated tests.
12. Respect source permissions and clearly mark development/sample data.

## 6. Main output and user-facing features

### Overview
- Total latest-snapshot products
- Daraz and Telex product counts
- Confirmed cross-store matches
- Average price
- Price decreases and increases
- Days of collected history
- Daily SQL-grounded digest

### Price comparison
- Search by product, brand, or category
- Filter by brand and category
- Filter by high or high-plus-medium match confidence
- Compare Daraz and Telex prices for confirmed matches
- Show cheaper store and absolute price difference

### Price history
- Select a product
- Display recorded prices over a date range
- Optionally include a matched product from the other store
- Table of recorded prices

### Discounts and deals
- Sort/list the largest advertised discounts
- Compare current prices with the average of earlier prices in the previous 30-day window
- Mark each result as supported, not supported, price increased, or insufficient history

### Brands and categories
- Brand listing counts
- Average and minimum prices
- Category counts and averages
- Accessories and used/refurbished listings excluded

### Data quality and pipeline
- Cleaning and rejection counts
- Match statistics
- Pipeline task status and record counts
- Snapshot date and source-quality warnings
- Failed tasks

### AI shopping assistant
- Natural-language questions
- Rule-based offline fallback
- Optional Claude/Anthropic LLM mode
- Fixed read-only tools only
- Tool calls and supporting rows shown to the user
- Cannot execute free-form SQL or modify the database

## 7. End-to-end architecture

```mermaid
flowchart LR
  D[Daraz category listing JSON] --> RL[Raw lake]
  T[Telex Shopify feed / sitemap / UCP] --> RL
  RL --> V[Validate and archive]
  V --> C[Clean and reject]
  C --> N[Normalise products]
  N --> M[Conservative cross-store matching]
  N --> P[Detect price changes]
  C --> PP[Processed Parquet]
  M --> PP
  P --> PP
  PP --> L[Load warehouse]
  L --> W[(SQLite star-schema warehouse)]
  W --> DASH[Plotly Dash dashboard]
  W --> AI[Fixed-tool AI assistant]
  W --> DG[Daily digest]
  A[Apache Airflow DAG] -. orchestrates -.-> D
  A -. orchestrates -.-> T
  A -. orchestrates -.-> C
```

## 8. Pipeline stages

1. **Collection:** two tasks collect Daraz and Telex independently.
2. **Validation:** verifies that both raw snapshots exist, are valid JSON, are non-empty, and contain manifests.
3. **Archiving:** marks raw JSON and manifests read-only.
4. **Cleaning:** removes HTML, normalises text, parses PKR prices and availability, calculates discounts, extracts specifications, flags accessories, and rejects invalid records.
5. **Normalisation:** creates standard brand names, normalised titles, model keys, RAM, storage, category, and condition fields.
6. **Matching:** compares Daraz and Telex candidates sharing brand and category, applies hard blockers, calculates a confidence score, and keeps the best Telex partner for each Daraz product.
7. **Price-change detection:** compares today's prices with previous recorded prices and identifies increase, decrease, unchanged, new, or missing states.
8. **Warehouse loading:** updates dimensions and facts in a controlled SQLite transaction.
9. **Daily digest:** computes figures by SQL and creates a readable summary.
10. **Log flush:** copies task logs to the warehouse; this task runs even after failures.

## 9. Data sources and compliance

### Daraz
- Approved source for academic use.
- Public category listing JSON requested with `?ajax=true`.
- Category and page scope follow the project's configured permission.
- Collection is limited to category paths allowed by `robots.txt`.
- Minimum 3 seconds between requests.
- Search, checkout, customer, cart, and prohibited paths are not used.
- No customer or review data is collected.

### Telex / Telemart
- Telex is a Shopify-based storefront.
- Collector strategies: public collection feed, sitemap, or official UCP/MCP catalog API.
- Testing found `HTTP 429 local_rate_limited` on product endpoints, so real Telex collection was not bypassed.
- A UCP route and a permission-request document are implemented.
- Until approved access is obtained, the project uses a clearly labelled 24-record development sample.
- The sample is not suitable for academic evaluation or business conclusions.

## 10. Raw-to-warehouse data model

### Raw snapshot fields
- `source_name`
- `product_id`
- `product_name`
- `brand`
- `category`
- `source_category`
- `seller_name`
- `current_price`
- `original_price`
- `discount_percentage`
- `availability`
- `product_url`
- `product_sku`
- `scrape_timestamp`
- retained source-specific raw object

### Star-schema dimensions
- `dim_source`
- `dim_brand`
- `dim_category`
- `dim_seller`
- `dim_date`
- `dim_product`

### Fact tables
- `fact_price`: one row per product per date
- `fact_price_change`: one row per product per date
- `product_match`: one best Telex match per Daraz product per date

### Operational/reporting tables
- `daily_digest`
- `pipeline_logs`
- `data_quality_logs`
- `match_labels`

### Important warehouse views
- `v_price`
- `v_latest_price`
- `v_comparison`

## 11. Cleaning and rejection rules

### Cleaning and normalisation
- Strip HTML and scripts
- Convert Unicode and whitespace
- Parse prices with PKR formatting support
- Reject explicit foreign currencies
- Remove duplicate listings
- Infer brand from title when the source says “No Brand”
- Extract RAM and storage tokens
- Create a compact model key
- Remove marketing noise and colours from model titles
- Classify accessories
- Classify new versus used/refurbished/nonstandard listings

### Rejection reasons
- Missing source identifier
- Missing product name
- Missing price
- Non-positive price
- Price over Rs 5 million
- Incorrect currency
- Invalid availability
- Invalid discount

## 12. Product-matching algorithm

Matching is deliberately conservative.

### Candidate blocking
Before fuzzy scoring, the candidate pair must:
- Share brand
- Share category
- Be neither an accessory nor a used/nonstandard listing
- Pass the hard blockers

### Hard blockers
Examples include:
- Brand mismatch
- Category mismatch
- Accessory mismatch
- Used/refurbished mismatch
- RAM mismatch
- Storage mismatch
- Model-number mismatch
- Variant mismatch such as Pro/Max/Ultra/5G
- Series mismatch such as Tab/Hot/Smart/Pixel/Galaxy

### Weighted score
- Brand: 0.25
- Identical model numbers and variants: 0.30
- Matching storage: 0.15
- Matching RAM: 0.05
- Matching series: 0.05
- Fuzzy token-set title similarity: 0.20

### Confidence thresholds
- High: at least 0.85
- Medium: at least 0.70
- Low: at least 0.55
- Unmatched: below 0.55 or blocked

Only high and medium matches appear in `v_comparison` and are described as confirmed cross-store matches.

## 13. Discount verification logic

The platform does not trust an advertised discount by itself. It compares today's price with an average of this project's own earlier recorded prices for the same product over the previous 30 days.

- Requires at least 7 earlier snapshots
- Supported discount: today's price is at least 5% below the historical average
- Not supported: price is neither clearly discounted nor clearly increased
- Price increased: today's price is more than 2% above the historical average
- Insufficient history: fewer than 7 earlier snapshots or no previous history

At the first run, most verdicts should be expected to be `insufficient_history`.

## 14. AI assistant design

The assistant has two operating modes:

### LLM mode
- Uses Anthropic Claude when credentials are available
- Claude receives fixed tool schemas
- Claude does not receive SQL or database credentials
- It may call only these tools:
  - `search_products`
  - `compare_sellers`
  - `get_price_history`
  - `get_price_changes`
  - `top_discounts`
  - `brand_summary`

### Offline/rule-based mode
- Detects intent with deterministic keywords
- Calls the same fixed tools
- Works if Anthropic credentials or network access are unavailable
- Produces shorter, more literal answers

### Safety/grounding
- Tools open SQLite in read-only mode
- All SQL is parameterised and hard-coded
- Missing data is reported rather than invented
- Digest wording is rejected if an LLM introduces a number absent from SQL-calculated figures
- Supporting tool rows are visible in the dashboard

## 15. Technology stack

### Data and processing
- Python
- PySpark 3.5.3
- Apache Airflow
- SQLite
- Parquet via PyArrow
- Pandas
- RapidFuzz

### Collection and serving
- Requests
- Truststore
- python-dotenv
- Plotly Dash
- Waitress
- Anthropic SDK

### Deployment
- Docker Compose
- Java 17 for Spark
- Local pyarrow fallback if Java is unavailable
- Windows, macOS, and Linux-compatible configuration

### Testing
- Pytest
- Unit, integration, matching, database, collector, assistant, UCP, and pipeline fixtures
- README documents 72 tests

## 16. Processing-engine design

The record-level cleaning and matching rules are in `processing/core.py`.

- PySpark jobs apply the same functions as UDFs or RDD-style maps.
- The local engine uses PyArrow/Pandas-style processing and applies the same Python functions.
- Docker/Airflow forces `PROCESSING_ENGINE=spark`.
- This makes the platform portable and keeps tests independent of Java when possible.

## 17. Reliability and data-integrity design

- Raw snapshots are immutable and date-partitioned.
- Re-running collection only creates a snapshot if one is not already present unless forced.
- Each day's warehouse facts are replaced and reinserted in a transaction.
- `UNIQUE(product_id, date_id)` prevents duplicate price snapshots.
- `UNIQUE(daraz_product_id, date_id)` gives one best match per Daraz listing per date.
- The pipeline has only one database writer sequence.
- Dashboard and assistant connections use SQLite `mode=ro`.
- Airflow retries tasks with exponential backoff.
- The final task logs pipeline results even if earlier tasks fail.
- WAL mode permits reads while writes occur.

## 18. Current project status

Snapshot date: **2026-12-07**.

### Latest verified run
- Run engine: local/fallback rather than Docker Spark
- Daraz raw records in cleaning log: 766
- Telex raw records: 24 development-sample records
- Total clean input: 790
- One Daraz record rejected due to an invalid outlier price
- Daraz clean/distinct products: 471
- Telex clean/distinct products: 24
- Total clean products loaded: 495
- 294 duplicates removed from Daraz
- 28 cross-store matches stored
- All 28 matched pairs were high-confidence in the verified run
- 410 Daraz candidate listings and 24 Telex candidate listings considered
- Match rate among Daraz candidates: 6.83%
- 18 distinct Telex products matched
- 495 warehouse products
- 495 price-change rows generated because this is the initial snapshot context
- Daily digest was generated from a template because no external LLM wording path was used

An earlier run snapshot containing 800 records is mentioned by the README as being retained unchanged beside the latest snapshot. The dashboard should not imply that 800 records are simultaneously the active cleaned warehouse count.

### Important limitations
- Telex real data is unavailable until permission, UCP/Web Bot Auth access, or an approved feed is obtained.
- The 24 Telex records are hand-written sample data.
- Comparisons involving Telex sample records are illustrative only.
- Price-history and verified-discount conclusions need at least multiple later daily snapshots.
- Seven earlier snapshots are needed for conservative discount verification.
- Matching recall and precision should be measured using manually labelled real-world pairs rather than synthetic tests alone.

## 19. Evaluation plan

### Collection evaluation
- Collection success
- Request and page counts
- Completeness
- Duplicate counts
- Rejected records
- Data-quality status
- Permission/compliance checks

### Cleaning evaluation
- Unit tests for price parsing
- HTML cleaning
- Currency rejection
- Availability parsing
- Discount calculations
- Brand inference
- Specification extraction
- Used/accessory detection

### Matching evaluation
- Synthetic hard-blocker tests
- Labelled real-pair precision
- Recall
- F1
- Confirmed match rate
- Manual export of up to 150 candidate pairs

The project includes `evaluate_matching.py`:

```text
python evaluate_matching.py export --out docs/match_labelling.csv --n 150
```

Label `is_same` with `1` or `0`, then:

```text
python evaluate_matching.py score --labels docs/match_labelling.csv
```

The score command computes precision, recall, F1, true positives, false positives, false negatives, true negatives, and stores manual labels in SQLite.

### Assistant evaluation
- Compare assistant answers to SQL tool results
- Verify missing data is not invented
- Verify fixed tools cannot modify the database
- Verify LLM tool calls do not accept SQL
- Reject hallucinated numbers in digest text

### Pipeline evaluation
- Idempotent reruns
- Task retries
- Run logs
- Warehouse constraints
- Read-only serving
- Airflow/Docker execution

## 20. Known technical challenges

1. Source permission and access restrictions.
2. HTML and JSON formats vary across sources.
3. Marketplace listings duplicate one product many times.
4. `No Brand` listings require title inference.
5. Model names contain inconsistent marketing terms and variants.
6. Daraz has many used or imported listings that must not be matched as identical new devices.
7. Telex variant IDs and Shopify product/variant structures must be represented as separate records.
8. Daily price history starts with very few observations.
9. Discount verification cannot be reliable until several snapshots exist.
10. AI answers must never invent prices or cross-store equivalence.
11. PySpark and local fallback must behave consistently.
12. Windows path and Java setup issues require a fallback engine or Docker.
13. The warehouse, dashboard, and pipeline need safe concurrent-read/write behaviour.

## 21. Engineering decisions to highlight

### Raw data lake
Immutable, partitioned snapshots create traceability and reproducibility.

### Shared rule set
One Python implementation powers Spark, local processing, and tests, reducing engine drift.

### Conservative matching
Strong blocker rules prevent false matches even if names are superficially similar.

### Separate data writer
The pipeline controls writes while dashboard and assistant are read-only.

### Idempotent loading
Rerunning a date does not create duplicate fact rows.

### No invented statistics
The assistant and digest are grounded in SQL and fixed tools.

### Explicit sample-data flagging
Users see banners and quality records instead of mistaking sample data for live data.

### Compliance-first collection
No browser spoofing or bypass of Telex's 429/rate limits.

## 22. Dashboard modules

The Dash application title is **PK Price Intelligence**.

Navigation tabs:
1. Overview
2. Price comparison
3. Price history
4. Discounts & deals
5. Brands & categories
6. Data quality & pipeline
7. AI assistant

The global footer cautions users to confirm the price on the store before buying.

## 23. Commands for local demonstration

### Start from a clean pipeline run

```powershell
python -m pip install -r requirements.txt
copy .env.example .env
python pipeline_tasks.py --date 2026-12-07
python -m dashboard.app
```

Dashboard: `http://localhost:3000`

### Run the stages

```powershell
python -m collectors.daraz_collector --date 2026-12-07
python -m collectors.telex_collector --date 2026-12-07
python -m spark_jobs.clean_data --date 2026-12-07
python -m spark_jobs.normalize_products --date 2026-12-07
python -m spark_jobs.match_products --date 2026-12-07
python -m spark_jobs.detect_price_changes --date 2026-12-07
python -m database.load_data --date 2026-12-07
python -m ai_assistant.daily_digest --date 2026-12-07
```

### Ask the assistant

```powershell
python -m ai_assistant.assistant "Which store is cheaper for Samsung Galaxy A17?"
```

### Run tests

```powershell
python -m pytest -q
```

### Docker / full stack

```powershell
docker compose up --build
```

- Dashboard: `http://localhost:3000`
- Airflow: `http://localhost:8080`
- Airflow schedule: daily at 02:00 PKT

## 24. Suggested PPTX structure

Use 12–16 slides unless a university requires a specific template.

### Slide 1 — Title
- Project title
- Subtitle
- Student name(s)
- Degree/course
- Supervisor
- University
- Date

### Slide 2 — Motivation / problem
- Prices change quickly
- Listings are spread across platforms
- Discount claims are hard to verify
- Manual comparison is slow and unreliable

### Slide 3 — Project objectives
- Collect
- Clean
- Match
- Store
- Analyse
- Explain
- Monitor

### Slide 4 — Scope
- Daraz and Telex
- Mobile phones, laptops, tablets, smart watches
- Daily snapshots
- Academic, non-commercial use
- One-store and cross-store questions

### Slide 5 — System architecture
- Collection → data lake → Spark → warehouse → dashboard/assistant
- Include Airflow orchestration

### Slide 6 — Data collection and compliance
- Daraz category JSON
- Telex Shopify/UCP routes
- Rate limits and permissions
- Immutable raw snapshots

### Slide 7 — Cleaning and normalisation
- Show before/after title or price example
- Rejection reasons
- Brand/spec extraction
- Duplicate removal

### Slide 8 — Matching methodology
- Weighted formula
- Hard blockers
- High/medium/low thresholds
- Example matching pair

### Slide 9 — Warehouse and historical analytics
- Star-schema diagram
- Fact and dimension tables
- Price-change and matching views
- Idempotent loading

### Slide 10 — Dashboard demo
- Overview
- Comparison
- History
- Deals
- Quality
- Assistant

### Slide 11 — Current snapshot results
- 790 raw records
- 495 clean products
- 471 Daraz products
- 24 Telex sample products
- 28 high-confidence matches
- 6.83% Daraz match rate
- Clearly show Telex limitation

### Slide 12 — AI assistant safety
- Offline rule router
- Optional Claude
- Fixed tools
- Read-only SQL
- No invented prices
- Supporting rows

### Slide 13 — Quality, testing, and evaluation
- 72 tests claimed by project README
- Matching precision/recall framework
- Warehouse constraints
- Pipeline logs
- Telex real-data evaluation pending

### Slide 14 — Challenges and solutions
- Source restrictions
- Name inconsistency
- False matches
- Limited history
- Cross-engine consistency
- Access/security

### Slide 15 — Future work
- Obtain Telex real feed and collect at least 7–30 daily snapshots
- Manually label real matching pairs
- Add more Pakistani stores
- Improve multilingual and OCR/vision support
- Add alerts and email/Slack notifications
- Add authentication and cloud storage
- Add deployment monitoring and backups
- Expand mobile app/API support

### Slide 16 — Conclusion
- Complete academic end-to-end system
- Demonstrates collection, processing, warehouse, orchestration, serving, and AI grounding
- Honest handling of permissions and sample data
- Next step: real Telex history and larger evaluation

## 25. Optional appendix slides

- Data dictionary
- Full DAG graph
- ERD/star schema
- Rejection and data-quality report
- Example raw, cleaned, and warehouse records
- Docker architecture
- Matching formula and evidence fields
- Test categories
- Permission-email draft
- Limitations and ethics

## 26. Speaker script by section

### Opening
“Good [morning/afternoon]. Our project is a Pakistan E-Commerce Price Intelligence Platform. It collects product prices daily, processes the listings, identifies cross-store matches, and presents the results in a dashboard. The goal is to help shoppers understand where a product is cheaper and whether an advertised discount is supported by the project's own history.”

### Problem
“Many stores publish product names, prices, and discounts in different formats. A shopper must open several listings, compare specifications manually, and cannot easily know whether today's offer is genuinely lower than an earlier price. We built a pipeline that makes this comparison repeatable and traceable.”

### Architecture
“The system starts with Daraz and Telex collectors. Raw records go into an immutable data lake. The data is validated and archived, then cleaned and normalised using PySpark or a local fallback. Matching and price-change jobs create derived datasets. A SQLite star schema stores dimensions and facts. Finally, Dash, an AI assistant, and a daily digest read the warehouse.”

### Data collection
“Daraz collection follows the scope of permission already granted to the project and uses public category JSON. Telex is also Shopify-based, but its product endpoints returned HTTP 429 in testing. We did not bypass the rate limit. The project implements feed, sitemap, and UCP routes, but until approved access is obtained, its Telex records are clearly marked as sample data.”

### Cleaning
“Cleaning removes HTML and whitespace, validates prices, rejects impossible or outlier records, normalises brand names, extracts RAM/storage, flags accessories, and identifies used or refurbished listings.”

### Matching
“The matching algorithm is conservative. Listings must share brand and category and pass blockers for storage, RAM, model, and variants. We then use a weighted score based on brand, model, storage, RAM, series, and title similarity. Only high and medium confidence matches reach the confirmed comparison view.”

### Warehouse
“The warehouse follows a star schema. Dimensions describe products, brands, categories, sellers, sources, and dates. Facts hold daily prices and price changes. Views provide latest prices and confirmed cross-store comparisons.”

### Dashboard and current results
“The dashboard includes overview, comparison, history, discounts, brands, data quality, and an assistant. In the current 2026-12-07 snapshot, the cleaning stage processed 790 raw records, loaded 495 clean products, and retained 471 Daraz and 24 sample Telex products. There are 28 high-confidence matched pairs, but the Telex comparisons are illustrative until real data becomes available.”

### Discount logic
“An advertised original price alone is not enough to verify a deal. The system compares today's price with the average of the project's earlier recorded prices. It requires at least seven earlier snapshots. Until then it marks the deal as insufficient history.”

### AI assistant
“The assistant can answer only through fixed read-only database tools. It is grounded in SQL, never runs arbitrary SQL, and falls back to a rule-based router if Claude or credentials are unavailable. Missing data is stated rather than invented.”

### Testing and challenges
“We have unit and integration tests for collectors, cleaning, matching, warehouse constraints, assistant behaviour, UCP, and database logic. The main challenges have been access permissions, inconsistent titles, false-match risk, limited price history, and keeping Spark and local processing aligned.”

### Future work
“Future work is to obtain real Telex data, accumulate at least 30 days of history, manually evaluate matching precision and recall, add more stores, and move to a production-strength database and cloud data platform.”

### Closing
“Overall, this project demonstrates a complete, ethical, and reproducible data-engineering pipeline: collection, lake storage, processing, warehouse modelling, orchestration, monitoring, visualisation, and grounded AI. Thank you.”

## 27. Demo script / live walkthrough

1. Open `http://localhost:3000`.
2. Start on Overview and explain the current date and global sample-data banner.
3. Point out latest-snapshot KPIs.
4. Open Price Comparison.
5. Search for a known matched product and filter to high confidence.
6. Explain that a cross-store comparison is only shown after the matching score passes both category/brand blockers and medium/high thresholds.
7. Open Price History.
8. Select a product and show that only one snapshot means no reliable trend yet.
9. Open Discounts & Deals.
10. Explain the `insufficient_history` verdict until more runs exist.
11. Open Data Quality & Pipeline.
12. Explain raw/clean/rejected counts and pipeline statuses.
13. Open AI Assistant.
14. Ask a price comparison question.
15. Show the answer and supporting rows/tool calls.
16. State clearly that Telex data is sample data and not a live commercial comparison.

## 28. Suggested 3-minute pitch

“Our project addresses a practical problem in Pakistani e-commerce: it is difficult to compare and verify prices across Daraz and Telex. We built an automated pipeline that collects approved/public product listings, keeps raw snapshots in a data lake, cleans and normalises the data, conservatively matches identical products, and stores daily prices in a SQLite warehouse.

Airflow schedules the pipeline, PySpark performs processing with a local fallback, and Dash provides the overview, comparison, history, deal, quality, and assistant pages. The product matching method uses hard blockers and a weighted similarity score so that near-looking but incompatible products are not shown as confirmed matches.

The project also verifies discounts against at least seven earlier snapshots instead of merely trusting store-displayed original prices. The AI assistant uses fixed read-only database tools and cannot run SQL or invent prices.

In the current snapshot, we loaded 495 clean products and stored 28 high-confidence matches. The Daraz data is real, while Telex still requires approved access or an official feed; therefore, 24 Telex records are clearly marked sample data. Our next step is to acquire real Telex data, collect more history, and measure matching precision and recall with manual labels.”

## 29. Suggested 5-minute presentation outline

1. Problem and use case — 45 seconds
2. Scope and sources — 30 seconds
3. Architecture — 45 seconds
4. Cleaning/matching — 60 seconds
5. Warehouse/dashboard — 45 seconds
6. AI safety and sample-data status — 45 seconds
7. Results, tests, limitations, and future work — 60 seconds

## 30. Visual assets to use in the PPTX

- Mermaid architecture diagram
- Star-schema ERD
- Before/after cleaning example
- Matching formula
- Screenshot of Overview dashboard
- Screenshot of Price Comparison
- Screenshot of Data Quality
- Screenshot of AI Assistant
- Telex sample-data warning banner
- Pipeline/DAG graph
- Test coverage summary
- Current status KPI boxes

## 31. Example slide wording

### Current results slide
**What worked**
- 790 raw records processed
- 495 clean records loaded
- 471 Daraz products and 24 labelled Telex sample products
- 28 high-confidence cross-store matches
- 294 Daraz duplicates removed
- 1 invalid outlier rejected

**What is still limited**
- No real Telex snapshot yet
- Only one run/day of evidence
- No verified-discount verdict until 7+ earlier snapshots
- Real matching precision and recall still require manual labelling

## 32. Key disclaimers

- Project data is for academic analysis, not investment or guaranteed shopping advice.
- Dashboard prices were collected at a point in time and may change.
- Always confirm prices and availability on the store.
- Telex sample records must never be presented as collected real data.
- Matching confidence is algorithmic, not proof of identity in every case.
- First-snapshot price changes and discount verdicts have limited meaning.

## 33. Relevant project files

- `README.md`: overview and quick start
- `docs/architecture.md`: architecture diagram and design decisions
- `docs/data_dictionary.md`: fields and formulas
- `docs/source_analysis.md`: source access and compliance
- `docs/telex_permission_email.md`: permission request draft
- `docs/ucp_profile_hosting.md`: Telex UCP setup
- `pakec/pipeline_tasks.py`: task functions
- `pakec/dags/ecommerce_pipeline.py`: Airflow DAG
- `pakec/processing/core.py`: shared cleaning/matching rules
- `pakec/spark_jobs/`: Spark jobs
- `pakec/database/schema.sql`: warehouse schema
- `pakec/database/load_data.py`: warehouse writer
- `pakec/dashboard/`: Dash UI
- `pakec/ai_assistant/`: assistant and digest
- `pakec/tests/`: tests
- `pakec/evaluate_matching.py`: matching evaluation utility

## 34. Instructions for Claude

When using this brief:

1. Preserve the project title and architecture accurately.
2. Clearly distinguish real Daraz data from Telex sample data.
3. Do not invent live prices, university details, supervisor names, student names, matching metrics, or a larger test count.
4. Use the project facts and current snapshot results above.
5. Create a polished PowerPoint with a consistent visual style: navy/blue for Daraz, purple or green accent for Telex, white backgrounds, clear diagrams, and minimal text per slide.
6. Include the current sample-data limitation prominently.
7. Create both the PPTX content and a separate full speaker script.
8. Include a 3-minute pitch and 5-minute outline.
9. Use Pakistani rupees (`Rs`) in examples.
10. If the university-specific title page fields are unknown, insert `[Student Name]`, `[Supervisor Name]`, `[University]`, and `[Course]` placeholders.
11. Prefer diagrams and screenshots over dense text.
12. Mention source permission, ethics, and rate-limit compliance as strengths rather than omissions.
13. If creating a report, expand the architecture, data dictionary, methods, testing, limitations, and future work sections from this brief.

## 35. Ready-made Claude prompt

> Create a professional 14–16 slide PowerPoint based on `PROJECT_CLAUDE_BRIEF.md`. Use a modern academic/technical style, blue and navy colours, a clean title slide, architecture diagrams, a star-schema slide, screenshots/placeholders, current verified results, and a prominent Telex sample-data disclaimer. Do not invent prices or credentials. Also create a full speaker script, a 3-minute pitch, a 5-minute slide outline, and a 1-page executive summary in separate sections. Ask only if a required university name or student/supervisor name is missing.

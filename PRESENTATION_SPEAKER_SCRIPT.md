# Pakistan E-Commerce Price Intelligence Platform

## Full speaker script

### Slide 1 — Title
Good morning/afternoon. Our project is the Pakistan E-Commerce Price Intelligence Platform. It collects product-price information, processes it, identifies likely matches across stores, and presents historical and AI-assisted results.

### Slide 2 — Problem
Pakistani shoppers often compare prices by opening several store pages manually. Prices change quickly, listing names differ, and a displayed original price does not prove that an offer is genuinely lower. Our system makes this process repeatable and evidence-based.

### Slide 3 — Objectives and scope
The project collects, cleans, matches and stores product information. It also detects price changes, monitors quality and provides a dashboard and AI assistant. The scope covers Daraz and Telex products in categories such as phones, laptops, tablets and watches.

Daraz information in the snapshot is collected real data. Telex information is currently hand-written development sample data, not real collected information.

### Slide 4 — Architecture
The pipeline starts with Daraz and Telex collectors. Raw records are stored in a date-partitioned data lake. Validation and archiving protect them before cleaning and normalisation.

Cleaned records enter matching and price-change jobs. Processed results are loaded into a SQLite star schema. Dash, the AI assistant and the daily digest read that warehouse. Apache Airflow orchestrates the tasks.

### Slide 5 — Data collection and compliance
Daraz collection follows the approved academic scope and public category JSON route. It uses limited categories and a minimum delay between requests.

Telex is based on Shopify but product endpoints returned HTTP 429 in testing. We did not bypass that restriction. The project implements feed, sitemap and UCP routes, but real Telex collection is waiting for approval or an official feed.

### Slide 6 — Cleaning and normalisation
Cleaning removes HTML and whitespace, validates PKR prices and duplicates, extracts specifications and identifies accessories or used listings.

Records are rejected for missing identifiers or names, invalid prices, foreign currencies, invalid availability and invalid discounts. The cleaned result gives the dashboard consistent brands, categories, RAM, storage and condition fields.

### Slide 7 — Matching
Matching is deliberately conservative. A pair must share brand and category and pass blockers for RAM, storage, model, variants and product condition.

It then receives a weighted score: 25% brand, 30% model and variants, 15% storage, 5% RAM, 5% series and 20% title similarity. High and medium matches are shown as confirmed comparisons. Low matches remain excluded.

### Slide 8 — Warehouse
The warehouse uses a star schema. Dimensions describe products, brands, categories, sources, sellers and dates. Fact tables store daily prices and price changes.

A separate match table stores the best Telex match for each Daraz product. The database replaces and reinserts a date in a transaction, which makes reruns idempotent and prevents duplicate fact rows.

### Slide 9 — Discount verification
A displayed original price is not enough to prove a discount. The platform compares today's price with the average of earlier prices from the previous 30-day window.

It requires at least seven earlier snapshots. A price at least 5% below the average is supported. A price more than 2% above the average is marked as increased. Until enough history exists, the result is insufficient history.

### Slide 10 — Dashboard
The dashboard has seven modules: Overview, Price Comparison, Price History, Discounts and Deals, Brands and Categories, Data Quality and Pipeline, and the AI Assistant.

The user can filter products, compare confirmed matches, inspect trends and read pipeline evidence. The dashboard is available at localhost port 3000.

### Slide 11 — Current verified snapshot
For the 2026-12-07 snapshot, 790 raw records entered the cleaning stage. The warehouse retained 495 clean products: 471 Daraz listings and 24 Telex development-sample listings.

The system stored 28 high-confidence matched pairs and removed 294 Daraz duplicate listings. One Daraz outlier was rejected.

These Telex comparisons are illustrative. They must not be presented as a live commercial comparison until real Telex data is approved and collected.

### Slide 12 — AI assistant
The assistant answers natural-language questions only through fixed database tools. Its tools can search products, compare sellers, retrieve history or changes, find discounts and summarise brands.

Claude mode is optional. If credentials are unavailable, the application uses an offline rule-based router. The dashboard shows supporting rows and tool calls so that the answer can be inspected.

### Slide 13 — Quality and testing
The project has unit and integration tests for collectors, cleaning, matching, database constraints, the assistant and UCP behaviour. The README documents 72 tests.

Warehouse constraints, task logs and data-quality logs make reruns and failures visible. Matching precision and recall are designed to be measured using manually labelled real pairs rather than synthetic tests alone.

### Slide 14 — Challenges
We addressed source restrictions through permission-aware collection, inconsistent titles through shared cleaning rules, and false matches through hard blockers. Limited history is handled explicitly instead of making unsupported discount claims.

Spark and local fallback use the same Python rules. The pipeline is the database writer, while the dashboard and assistant open SQLite in read-only mode.

### Slide 15 — Future work
The next priority is obtaining approved real Telex data and collecting at least seven to thirty daily snapshots. We also need to manually label real pairs and calculate precision, recall and F1.

Future expansion could include more Pakistani stores, alerts, authentication, backups, cloud storage and mobile or API access.

### Slide 16 — Conclusion
In conclusion, this project demonstrates an end-to-end academic data-engineering system: collection, lake storage, processing, matching, warehouse modelling, orchestration, visualisation and grounded AI.

It handles limitations honestly by flagging Telex sample data and insufficient historical evidence. Thank you.

## 3-minute pitch

Our project addresses a practical problem in Pakistani e-commerce: it is difficult to compare and verify prices across Daraz and Telex. We built an automated pipeline that collects approved or public product listings, preserves them in a raw data lake, cleans and normalises names and specifications, conservatively matches identical products, and stores daily prices in a SQLite warehouse.

Airflow schedules the pipeline, PySpark performs processing with a local fallback, and Dash provides the overview, comparison, history, deal, quality and assistant pages. Matching uses hard blockers and a weighted similarity score to reduce false matches.

The discount module checks a price against at least seven earlier snapshots rather than trusting a store-displayed original price. The AI assistant uses fixed read-only database tools and cannot run arbitrary SQL or invent prices.

In the current snapshot, we loaded 495 clean products and stored 28 high-confidence matches. Daraz data is real, while Telex is currently represented by 24 clearly labelled development-sample records. The next step is to acquire approved Telex data, collect more history and measure matching accuracy with manual labels.

## 5-minute outline

1. Problem and use case — 45 seconds
2. Scope and data sources — 30 seconds
3. Architecture — 45 seconds
4. Cleaning and matching — 60 seconds
5. Warehouse and dashboard — 45 seconds
6. AI safety and sample-data status — 45 seconds
7. Results, testing, limitations and future work — 60 seconds

## Live demo sequence

1. Open `http://localhost:3000`.
2. Explain the global Telex sample-data banner.
3. Review the Overview KPIs and daily digest.
4. Open Price comparison and search a known matched product.
5. Show high-confidence filtering and store comparisons.
6. Open Price history and explain that one snapshot means no trend yet.
7. Open Discounts and show the insufficient-history verdict.
8. Open Data quality and explain raw, clean, rejected and duplicate counts.
9. Open AI assistant and ask for a comparison.
10. Show the database tool call and supporting rows.
11. Repeat clearly: Telex remains sample data.

# 1-page executive summary

## Pakistan E-Commerce Price Intelligence Platform

The Pakistan E-Commerce Price Intelligence Platform is an academic data-engineering implementation that collects publicly accessible product information from Daraz and Telex, cleans listings, identifies possible cross-store matches, stores daily facts in a warehouse, and presents useful analysis through a dashboard.

The system begins with raw, date-partitioned snapshots. Cleaned records are normalised for brand, category, RAM, storage, model, accessory status and condition. A conservative matcher applies hard blockers and a weighted similarity score. Only high- and medium-confidence matches are presented as confirmed comparisons.

A SQLite star schema stores product, source, brand, category, seller and date dimensions with daily price, price-change and match facts. The Dash dashboard provides overview, comparison, history, deal, brand, quality and assistant views.

The discount module does not trust an advertised original price alone. It compares today’s price with the project’s own earlier prices and requires at least seven earlier snapshots before supporting or rejecting a discount claim.

The AI assistant has a rule-based offline mode and an optional Claude mode. It may call only fixed, read-only database tools. It cannot accept free-form SQL or modify the warehouse, and it shows supporting rows to users.

The verified 2026-12-07 run processed 790 raw records, loaded 495 clean products, retained 471 Daraz products and 24 Telex sample records, and stored 28 high-confidence matches. Daraz information is real within the project scope, while Telex sample records are not suitable for live market conclusions.

Primary limitations are the lack of real Telex access, limited historical snapshots and the need for manual real-world matching labels. The next phase is approved Telex collection, longitudinal data, and precision, recall and F1 evaluation.

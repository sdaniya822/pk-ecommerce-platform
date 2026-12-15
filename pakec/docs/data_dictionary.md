# Data dictionary

## Raw record (data/raw/source=*/date=*/products.json)

| Field | Type | Notes |
|---|---|---|
| source_name | text | `daraz` / `telex` |
| product_id | text | Daraz `itemId-skuId`; Telex `productId-variantId` |
| product_name | text | original title (Telex: title + variant title) |
| brand | text | as given by the store (Daraz `brandName`, Telex `brand:` tag) |
| category | text | shared vocabulary from `config.CATEGORY_MAP` |
| source_category | text | the store's own category/collection path |
| seller_name | text | Daraz seller; Telex Shopify vendor |
| current_price / original_price | as collected | strings or numbers, unparsed |
| discount_percentage | as collected | Daraz "30% Off"; Telex computed from compare_at_price |
| availability | bool | in stock |
| product_url, product_sku | text | |
| scrape_timestamp | ISO-8601 UTC | |
| raw | object | untouched subset of the source item |

## Cleaned / normalised record (processed/products)

All cleaned fields plus `brand_original`, `discount_amount`, `currency` (always PKR), `in_stock`, `brand` (normalised), `product_name_normalized`, `ram_gb`, `storage_gb`, `model_key`, `is_accessory`, `condition` (`new` or `used_or_nonstandard`).

### Rejection reasons
`missing_source_identifier`, `missing_product_name`, `missing_price`, `invalid_price_non_positive`, `invalid_price_outlier` (> Rs 5M), `incorrect_currency`, `invalid_availability`, `invalid_discount`.

## Warehouse (database/warehouse.db)

| Table | Grain / key | Main columns |
|---|---|---|
| dim_source | source | source_name, display_name, base_url |
| dim_brand | brand | brand_name |
| dim_category | category | category_name |
| dim_seller | (source, seller) | seller_name |
| dim_date | day, `date_id` = yyyymmdd | full_date, year, month, day, day_of_week, week_of_year |
| dim_product | (source, source_product_id) | original + normalised name, brand_id, category_id, url, sku, ram/storage, model_key, is_accessory, condition, first/last_seen_date |
| fact_price | (product, date) UNIQUE | current_price > 0, original_price ≥ current, discount_amount, discount_percentage, in_stock |
| fact_price_change | (product, date) UNIQUE | previous_price, current_price, price_difference = today − previous, change_percentage, direction (increase/decrease/unchanged/new/missing), stock_change (became_unavailable/back_in_stock/none) |
| product_match | (daraz product, date) UNIQUE | telex_product_id, confidence_score (0–1), confidence_level, evidence (JSON) |
| daily_digest | date UNIQUE | stats_json (SQL figures), summary_text, summary_source (template/llm) |
| pipeline_logs | (run_id, task) | status, records_in/out, message, timestamps |
| data_quality_logs | (date, source, check) | check_value, status (pass/warn/fail/info), details |
| match_labels | (daraz id, telex id) | manual is_same labels for evaluation |

Views: `v_price` (facts joined to all dimensions), `v_latest_price`, `v_comparison` (high/medium matches on the latest date with `price_difference = Daraz − Telex` and `cheaper_store`).

## Formulas
* Discount amount = original − current; discount % = amount / original × 100
* Price difference (comparison) = Daraz price − Telex price
* Price change = today's price − previous recorded price; change % = change / previous × 100
* Match score = 0.25 brand + 0.30 identical model numbers & variants + 0.15 storage on both + 0.05 RAM on both + 0.05 series agree + 0.20 × fuzzy token-set similarity (only computed when no hard blocker fires). High ≥ 0.85, medium ≥ 0.70, low ≥ 0.55.
* Discount verdict: needs ≥ 7 earlier daily snapshots; real discount = (30-day average recorded price − today) / average. ≥ 5% → supported, ≤ −2% → price_increased, otherwise not_supported.

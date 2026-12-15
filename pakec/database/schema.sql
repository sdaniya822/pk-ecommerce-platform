-- warehouse.db  - star schema for the Pakistani e-commerce price platform
-- Safe to run repeatedly (IF NOT EXISTS everywhere).
PRAGMA foreign_keys = ON;

-- ------------------------------------------------------------ dimensions
CREATE TABLE IF NOT EXISTS dim_source (
    source_id     INTEGER PRIMARY KEY,
    source_name   TEXT NOT NULL UNIQUE,
    display_name  TEXT NOT NULL,
    base_url      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_brand (
    brand_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    brand_name  TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS dim_category (
    category_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    category_name  TEXT NOT NULL UNIQUE
);

CREATE TABLE IF NOT EXISTS dim_seller (
    seller_id    INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id    INTEGER NOT NULL REFERENCES dim_source(source_id),
    seller_name  TEXT NOT NULL,
    UNIQUE (source_id, seller_name)
);

CREATE TABLE IF NOT EXISTS dim_date (
    date_id       INTEGER PRIMARY KEY,          -- yyyymmdd
    full_date     TEXT NOT NULL UNIQUE,         -- ISO yyyy-mm-dd
    year          INTEGER NOT NULL,
    month         INTEGER NOT NULL,
    day           INTEGER NOT NULL,
    day_of_week   TEXT NOT NULL,
    week_of_year  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS dim_product (
    product_id               INTEGER PRIMARY KEY AUTOINCREMENT,
    source_id                INTEGER NOT NULL REFERENCES dim_source(source_id),
    source_product_id        TEXT NOT NULL,      -- id used by the store
    product_name             TEXT NOT NULL,      -- original title
    product_name_normalized  TEXT,
    brand_original           TEXT,
    brand_id                 INTEGER REFERENCES dim_brand(brand_id),
    category_id              INTEGER REFERENCES dim_category(category_id),
    product_url              TEXT,
    product_sku              TEXT,
    ram_gb                   INTEGER,
    storage_gb               INTEGER,
    model_key                TEXT,
    is_accessory             INTEGER NOT NULL DEFAULT 0,
    condition                TEXT,
    first_seen_date          TEXT NOT NULL,
    last_seen_date           TEXT NOT NULL,
    UNIQUE (source_id, source_product_id)
);
CREATE INDEX IF NOT EXISTS ix_product_brand ON dim_product(brand_id);
CREATE INDEX IF NOT EXISTS ix_product_name ON dim_product(product_name_normalized);

-- ------------------------------------------------------------ facts
CREATE TABLE IF NOT EXISTS fact_price (
    price_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id           INTEGER NOT NULL REFERENCES dim_product(product_id),
    source_id            INTEGER NOT NULL REFERENCES dim_source(source_id),
    seller_id            INTEGER REFERENCES dim_seller(seller_id),
    date_id              INTEGER NOT NULL REFERENCES dim_date(date_id),
    current_price        REAL NOT NULL CHECK (current_price > 0),
    original_price       REAL NOT NULL CHECK (original_price >= current_price),
    discount_amount      REAL NOT NULL CHECK (discount_amount >= 0),
    discount_percentage  REAL NOT NULL CHECK (discount_percentage >= 0 AND discount_percentage < 100),
    in_stock             INTEGER NOT NULL CHECK (in_stock IN (0, 1)),
    scrape_timestamp     TEXT,
    UNIQUE (product_id, date_id)                 -- one snapshot per product per day
);
CREATE INDEX IF NOT EXISTS ix_price_date ON fact_price(date_id);

CREATE TABLE IF NOT EXISTS fact_price_change (
    change_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id         INTEGER NOT NULL REFERENCES dim_product(product_id),
    source_id          INTEGER NOT NULL REFERENCES dim_source(source_id),
    date_id            INTEGER NOT NULL REFERENCES dim_date(date_id),
    previous_date_id   INTEGER REFERENCES dim_date(date_id),
    previous_price     REAL,
    current_price      REAL,
    price_difference   REAL,
    change_percentage  REAL,
    direction          TEXT NOT NULL CHECK (direction IN ('increase','decrease','unchanged','new','missing')),
    stock_change       TEXT NOT NULL DEFAULT 'none',
    UNIQUE (product_id, date_id)
);
CREATE INDEX IF NOT EXISTS ix_change_date ON fact_price_change(date_id, direction);

-- ------------------------------------------------------------ matching / reporting
CREATE TABLE IF NOT EXISTS product_match (
    match_id           INTEGER PRIMARY KEY AUTOINCREMENT,
    daraz_product_id   INTEGER NOT NULL REFERENCES dim_product(product_id),
    telex_product_id   INTEGER NOT NULL REFERENCES dim_product(product_id),
    confidence_score   REAL NOT NULL,
    confidence_level   TEXT NOT NULL CHECK (confidence_level IN ('high','medium','low','unmatched')),
    evidence           TEXT,
    date_id            INTEGER NOT NULL REFERENCES dim_date(date_id),
    UNIQUE (daraz_product_id, date_id)
);
CREATE INDEX IF NOT EXISTS ix_match_date ON product_match(date_id, confidence_level);

CREATE TABLE IF NOT EXISTS daily_digest (
    digest_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    date_id         INTEGER NOT NULL UNIQUE REFERENCES dim_date(date_id),
    stats_json      TEXT NOT NULL,       -- figures computed by SQL
    summary_text    TEXT NOT NULL,       -- readable text (template or LLM wording of the same figures)
    summary_source  TEXT NOT NULL CHECK (summary_source IN ('template','llm')),
    created_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pipeline_logs (
    log_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id        TEXT NOT NULL,
    run_date      TEXT NOT NULL,
    task_name     TEXT NOT NULL,
    status        TEXT NOT NULL CHECK (status IN ('success','failed','skipped')),
    records_in    INTEGER,
    records_out   INTEGER,
    message       TEXT,
    started_at    TEXT,
    finished_at   TEXT,
    UNIQUE (run_id, task_name)
);

CREATE TABLE IF NOT EXISTS data_quality_logs (
    dq_id        INTEGER PRIMARY KEY AUTOINCREMENT,
    date_id      INTEGER NOT NULL REFERENCES dim_date(date_id),
    source_name  TEXT NOT NULL,          -- 'daraz', 'telex' or 'all'
    check_name   TEXT NOT NULL,
    check_value  REAL,
    status       TEXT NOT NULL CHECK (status IN ('pass','warn','fail','info')),
    details      TEXT,
    UNIQUE (date_id, source_name, check_name)
);

-- ------------------------------------------------------------ manual evaluation labels
CREATE TABLE IF NOT EXISTS match_labels (
    daraz_source_product_id  TEXT NOT NULL,
    telex_source_product_id  TEXT NOT NULL,
    is_same_product          INTEGER NOT NULL CHECK (is_same_product IN (0, 1)),
    labelled_by              TEXT,
    PRIMARY KEY (daraz_source_product_id, telex_source_product_id)
);

-- ------------------------------------------------------------ convenience views
CREATE VIEW IF NOT EXISTS v_price AS
SELECT fp.date_id, d.full_date, p.product_id, s.source_name, s.display_name AS store, p.source_product_id,
       p.product_name, p.product_name_normalized, b.brand_name AS brand, c.category_name AS category,
       sl.seller_name, fp.current_price, fp.original_price, fp.discount_amount, fp.discount_percentage,
       fp.in_stock, p.product_url, p.storage_gb, p.ram_gb, p.is_accessory, p.condition
FROM fact_price fp
JOIN dim_product p   ON p.product_id = fp.product_id
JOIN dim_source s    ON s.source_id = fp.source_id
JOIN dim_date d      ON d.date_id = fp.date_id
LEFT JOIN dim_brand b    ON b.brand_id = p.brand_id
LEFT JOIN dim_category c ON c.category_id = p.category_id
LEFT JOIN dim_seller sl  ON sl.seller_id = fp.seller_id;

CREATE VIEW IF NOT EXISTS v_latest_price AS
SELECT * FROM v_price WHERE date_id = (SELECT MAX(date_id) FROM fact_price);

-- confirmed (high / medium confidence) comparisons on the latest matching date
CREATE VIEW IF NOT EXISTS v_comparison AS
SELECT m.date_id, m.match_id, m.confidence_score, m.confidence_level,
       dz.product_id AS daraz_product_id, dz.product_name AS daraz_name, dz.seller_name AS daraz_seller,
       dz.current_price AS daraz_price, dz.in_stock AS daraz_in_stock, dz.product_url AS daraz_url,
       tx.product_id AS telex_product_id, tx.product_name AS telex_name, tx.seller_name AS telex_seller,
       tx.current_price AS telex_price, tx.in_stock AS telex_in_stock, tx.product_url AS telex_url,
       dz.brand, dz.category, dz.storage_gb,
       ROUND(dz.current_price - tx.current_price, 2) AS price_difference,
       CASE WHEN dz.current_price < tx.current_price THEN 'Daraz'
            WHEN tx.current_price < dz.current_price THEN 'Telex' ELSE 'Same price' END AS cheaper_store
FROM product_match m
JOIN v_price dz ON dz.product_id = m.daraz_product_id AND dz.date_id = m.date_id
JOIN v_price tx ON tx.product_id = m.telex_product_id AND tx.date_id = m.date_id
WHERE m.confidence_level IN ('high', 'medium')
  AND m.date_id = (SELECT MAX(date_id) FROM product_match);

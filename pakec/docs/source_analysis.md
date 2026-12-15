# Source analysis and compliance (checked 2026-12-07)

## Daraz (daraz.pk) - approved source

* **Permission:** the project has permission from Daraz for academic use. Keep the categories, page limits and request rate (`DARAZ_CATEGORIES`, `DARAZ_MAX_PAGES`, `MIN_REQUEST_DELAY`) within what that permission covers.
* **Access method:** category listing pages requested with `?ajax=true`, e.g. `https://www.daraz.pk/smartphones/samsung/?ajax=true&page=1`. They return the JSON the public category page renders (`mods.listItems`, 40 items per page, `mainInfo.totalResults`).
* **robots.txt:** disallows `/checkout/`, `/customer/`, `/cart/`, `/catalog/` (search), `/wangpu/`, `/shop/*.htm` and `*from=`. The collector uses only category paths and checks every URL against robots.txt before requesting it.
* **Fields used:** itemId, skuId, name, brandName, sellerName, price, originalPrice, discount, inStock, itemUrl, categories. No reviews and no reviewer or customer data.
* **Observations:** the same item often repeats across pages and across brand pages (about 37% duplicates, removed in cleaning). Many generic listings use `brandName = "No Brand"`, so the brand is inferred from the title. The main smartphone category contains many used or imported phones, which are flagged and excluded from matching.

## Telex / Telemart (telex.pk)

* **Platform:** Shopify storefront. robots.txt allows public product and collection pages and disallows `/admin`, `/cart/`, `/buy/` and similar transactional paths.
* **Agent policy (`/agents.md`):** read-only browsing of public pages is allowed (discover URLs through `/sitemap.xml`, read `/products/{handle}`). Clients must back off on HTTP 429 and honour `Retry-After`. Server-to-server agent traffic is asked to identify itself with Shopify **Web Bot Auth**. The store also offers a UCP/MCP endpoint (`/api/ucp/mcp`) whose read-only `search_catalog` / `get_product` tools require a hosted *agent profile* URL.
* **What happened in testing:** `/collections.json` and the sitemaps answered 200. Every product-data endpoint (`/collections/<h>/products.json`, `/collections/<h>` HTML, `/products/<h>.json`) answered `429 local_rate_limited` with `Retry-After: 60` to our clearly identified, unsigned User-Agent, and kept doing so after a 30+ minute pause.
* **What the collector does:** `TELEX_STRATEGY=feed` (default) reads the collection product feed. `TELEX_STRATEGY=sitemap` follows the read-only path from `agents.md`. Both identify themselves, wait at least 3 s between requests, back off on 429 and stop on 401/403 or challenge pages. They **do not** spoof a browser User-Agent or otherwise get around the rate limit.
* **Implemented:** `TELEX_STRATEGY=ucp` (`collectors/telex_ucp.py`) uses the official read-only `search_catalog` tool. It needs a hosted agent profile (`ucp/agent_profile.json`, see `docs/ucp_profile_hosting.md`). A permission request is drafted in `docs/telex_permission_email.md`.
* **To get real Telex data**, pick one of the following:
  1. Register for Shopify Web Bot Auth (signed requests) and add the signature headers to `PoliteSession`.
  2. Host a UCP agent profile and call `search_catalog` through the official MCP endpoint.
  3. Ask Telex for permission or a feed, the same way Daraz granted access.
  4. Retry `feed` from a different network or at a quiet hour (rate limits may be per IP).
* Until one of these works, `TELEX_USE_SAMPLE=1` loads `data/sample/telex_sample_products.json`: 24 hand-written records, labelled as sample in the raw manifest, in `data_quality_logs`, in the digest and with a dashboard banner. **Do not use it for evaluation.**

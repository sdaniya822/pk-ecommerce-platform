# Hosting the UCP agent profile (Telex official catalog API)

Telex's catalog API (`https://www.telex.pk/api/ucp/mcp`, tool `search_catalog`) rejects any call that does not name a hosted agent profile:

```
UCP discovery failed - invalid_profile_url: Unable to fetch agent profile: Missing profile uri
```

The profile is a small public JSON file describing the client. Ours is `ucp/agent_profile.json`. It declares only the read-only `catalog.search` and `catalog.lookup` capabilities and no payment handlers. Those capability entries are copied from Telex's own `/.well-known/ucp`.

## Hosting rules (UCP spec 2026-08-25)

* HTTPS only, and the URL must not redirect.
* The response must send `Cache-Control` containing `public` and `max-age` ≥ 60, and never `private`, `no-store` or `no-cache`.
* There is no fixed path; any HTTPS URL works.

**GitHub Pages can't set custom headers**, and its default `Cache-Control: max-age=600` has no `public`. Use one of the free options below, which read the `ucp/_headers` file:

### Option A: Cloudflare Pages (recommended)
1. Edit `ucp/agent_profile.json` and replace `REPLACE_WITH_YOUR_PROJECT_EMAIL` with a project or university contact address.
2. Go to dash.cloudflare.com → Workers & Pages → Create → Pages → **Upload assets**.
3. Name the project (for example `pakecom-research`) and upload the whole `ucp/` folder: `agent_profile.json`, `_headers` and `index.html`.
4. Your profile URL is `https://pakecom-research.pages.dev/agent_profile.json`.

### Option B: Netlify Drop
1. Go to app.netlify.com/drop and drag the `ucp/` folder onto the page.
2. Your profile URL is `https://<random-name>.netlify.app/agent_profile.json`.

## Connect and verify

Add to `.env`:

```
TELEX_STRATEGY=ucp
TELEX_UCP_PROFILE_URL=https://pakecom-research.pages.dev/agent_profile.json
TELEX_USE_SAMPLE=0
```

```powershell
python -m collectors.telex_ucp --check-profile                # checks HTTPS, no redirect, Cache-Control, JSON shape
python -m collectors.telex_ucp --probe "samsung galaxy a17"   # one real search; prints prices and pagination
python -m collectors.telex_collector --date 2026-12-08        # full collection
```

If the probe returns products with prices, run the pipeline as usual. Each day's Telex snapshot then contains real collected data and the SAMPLE banner disappears.

## What to expect and how to fix problems

| Message | Meaning / fix |
|---|---|
| `invalid_profile_url` / `profile_unreachable` | the URL is wrong, not HTTPS, or redirects; run `--check-profile` |
| `profile_malformed` | JSON shape rejected; keep the `ucp.version`, `services` and `payment_handlers` keys exactly as in the template |
| `version_unsupported` | Telex changed the UCP version: copy the new version strings from `https://www.telex.pk/.well-known/ucp` |
| HTTP 429 | still rate limited; the collector waits and backs off. Lower `TELEX_UCP_QUERIES` / `TELEX_UCP_MAX_PAGES` |
| few results per query | search returns relevance-ranked pages; add more specific queries (brand + series) to `TELEX_UCP_QUERIES` |

The collector stops at once on profile errors rather than retrying. It never calls the cart, checkout or order tools.

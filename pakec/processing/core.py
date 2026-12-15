"""Pure-Python cleaning, normalisation and matching logic.

These functions are the single source of truth for record-level rules.
The PySpark jobs wrap them as UDFs, and the unit tests call them directly,
so behaviour is identical in Spark and in tests.
"""
from __future__ import annotations

import html
import re
import unicodedata
from typing import Any

try:
    from rapidfuzz import fuzz

    def _token_set_ratio(a: str, b: str) -> float:
        return fuzz.token_set_ratio(a, b) / 100.0

except ImportError:  # pragma: no cover - fallback keeps tests runnable without rapidfuzz
    from difflib import SequenceMatcher

    def _token_set_ratio(a: str, b: str) -> float:
        ta, tb = set(a.split()), set(b.split())
        inter = " ".join(sorted(ta & tb))
        sa = " ".join(sorted(ta - tb))
        sb = " ".join(sorted(tb - ta))
        s1, s2 = f"{inter} {sa}".strip(), f"{inter} {sb}".strip()
        return max(
            SequenceMatcher(None, inter, s1).ratio() if inter else 0,
            SequenceMatcher(None, inter, s2).ratio() if inter else 0,
            SequenceMatcher(None, s1, s2).ratio(),
        )


# ------------------------------------------------------------------ text
TAG_RE = re.compile(r"<script.*?</script>|<style.*?</style>|<[^>]+>", re.I | re.S)
WS_RE = re.compile(r"\s+")


def clean_text(value: Any) -> str | None:
    """Strip HTML tags/scripts, unescape entities, normalise unicode and spaces."""
    if value is None:
        return None
    s = str(value)
    s = TAG_RE.sub(" ", s)
    s = html.unescape(s)
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("​", " ")
    s = WS_RE.sub(" ", s).strip()
    return s or None


# ------------------------------------------------------------------ prices
PRICE_RE = re.compile(r"-?\d[\d,]*(?:\.\d+)?")
NON_PKR_RE = re.compile(r"(\$|usd|us\$|€|eur|£|gbp|aed|inr|₹)", re.I)


def parse_price(value: Any) -> float | None:
    """'Rs. 13,999' / '13999' / 13999.0 -> 13999.0. Returns None if unparseable.

    Raises ValueError for an explicit non-PKR currency so the record is
    rejected rather than silently mis-priced.
    """
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    if NON_PKR_RE.search(s):
        raise ValueError(f"non-PKR currency in {s!r}")
    m = PRICE_RE.search(s)
    if not m:
        return None
    return float(m.group(0).replace(",", ""))


def parse_availability(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if value is None:
        return None
    s = str(value).strip().lower()
    if s in {"true", "1", "yes", "in stock", "instock", "available", "in_stock"}:
        return True
    if s in {"false", "0", "no", "out of stock", "outofstock", "sold out", "unavailable", "out_of_stock"}:
        return False
    return None


# ------------------------------------------------------------------ brands
BRAND_ALIASES = {
    "samsung": "Samsung", "apple": "Apple", "iphone": "Apple", "ipad": "Apple", "macbook": "Apple",
    "xiaomi": "Xiaomi", "redmi": "Xiaomi", "poco": "Xiaomi", "mi": "Xiaomi",
    "infinix": "Infinix", "tecno": "Tecno", "itel": "itel", "oppo": "OPPO", "vivo": "vivo",
    "realme": "realme", "oneplus": "OnePlus", "one plus": "OnePlus", "nokia": "Nokia",
    "motorola": "Motorola", "moto": "Motorola", "huawei": "Huawei", "honor": "Honor",
    "google": "Google", "pixel": "Google", "sparx": "Sparx", "zte": "ZTE", "nothing": "Nothing",
    "lenovo": "Lenovo", "hp": "HP", "dell": "Dell", "asus": "ASUS", "acer": "Acer", "msi": "MSI",
    "microsoft": "Microsoft", "surface": "Microsoft", "haier": "Haier",
    "amazfit": "Amazfit", "zero": "Zero", "ronin": "Ronin", "dany": "Dany", "audionic": "Audionic",
    "kieslect": "Kieslect", "qcy": "QCY", "joyroom": "Joyroom", "anker": "Anker",
    "garmin": "Garmin", "sony": "Sony", "xperia": "Sony", "sharp": "Sharp", "aquos": "Sharp", "lg": "LG",
    "fujitsu": "Fujitsu", "kyocera": "Kyocera", "huion": "Huion", "amazon": "Amazon", "lenovo tab": "Lenovo",
    "blackview": "Blackview", "doogee": "Doogee", "ulefone": "Ulefone", "umidigi": "Umidigi", "oukitel": "Oukitel",
    "vgo": "VGO Tel", "dcode": "Dcode", "jazz": "Jazz", "cubot": "Cubot", "toshiba": "Toshiba", "chuwi": "Chuwi",
    "xiaomi mi": "Xiaomi", "mibro": "Mibro", "haylou": "Haylou", "imilab": "IMILAB", "boat": "boAt", "fitbit": "Fitbit", "colmi": "Colmi", "hoco": "Hoco",
}
# sub-brand / series words that belong to a parent brand and must stay in the model text
SERIES_WORDS = {
    "redmi", "poco", "galaxy", "iphone", "ipad", "macbook", "pixel", "moto", "note", "surface", "hot", "smart",
    "zero", "gt", "spark", "camon", "pova", "pop", "reno", "find", "nord", "narzo", "tab", "pad", "watch",
    "book", "ideapad", "thinkpad", "thinkbook", "vivobook", "zenbook", "pavilion", "elitebook", "probook",
    "victus", "omen", "inspiron", "latitude", "vostro", "aspire", "nitro", "swift", "legion", "yoga", "rog",
    "tuf", "band", "buds", "fit", "active", "classic", "razr", "nova", "mate", "magic",
}
NO_BRAND = {"no brand", "nobrand", "generic", "unbranded", "oem", "other", "none", ""}


def normalize_brand(brand: Any, title: str | None = None) -> str | None:
    b = (clean_text(brand) or "").lower()
    if b and b not in NO_BRAND:
        if b in BRAND_ALIASES:
            return BRAND_ALIASES[b]
        first = b.split()[0]
        if first in BRAND_ALIASES:
            return BRAND_ALIASES[first]
    # infer from title: check two-word aliases first, then single words in order
    t = f" {(title or '').lower()} "
    for alias in sorted(BRAND_ALIASES, key=len, reverse=True):
        if " " in alias and f" {alias} " in t:
            return BRAND_ALIASES[alias]
    for tok in re.findall(r"[a-z]+", t):
        if tok in BRAND_ALIASES and tok != "mi":
            return BRAND_ALIASES[tok]
    if b and b not in NO_BRAND:
        return b.title()
    return None


# ------------------------------------------------------------------ specs
STORAGE_PAIR_RE = re.compile(r"\b(\d{1,2})\s*(?:gb)?\s*[/+|]\s*(\d{2,4})\s*(gb|tb)?\b", re.I)
GB_RE = re.compile(r"\b(\d{1,4})\s*(gb|tb)\b", re.I)
RAM_HINT_RE = re.compile(r"\b(\d{1,2})\s*gb\s*(?:ram|memory)\b|\bram\s*(\d{1,2})\s*gb\b", re.I)


def extract_specs(title: str | None) -> dict:
    """Return {'ram_gb': int|None, 'storage_gb': int|None} from a product title."""
    t = (title or "").lower()
    ram = storage = None
    m = STORAGE_PAIR_RE.search(t)
    if m:
        a, b = int(m.group(1)), int(m.group(2))
        unit = (m.group(3) or "gb").lower()
        if a <= 32 and b >= 16:
            ram, storage = a, b * (1024 if unit == "tb" else 1)
    if ram is None:
        h = RAM_HINT_RE.search(t)
        if h:
            ram = int(h.group(1) or h.group(2))
    if storage is None:
        sizes = []
        for num, unit in GB_RE.findall(t):
            val = int(num) * (1024 if unit.lower() == "tb" else 1)
            sizes.append(val)
        big = [s for s in sizes if s >= 16 and s != ram]
        if big:
            storage = max(big)
        small = [s for s in sizes if s <= 32 and s != storage]
        if ram is None and small and storage is not None:
            ram = min(small)
    return {"ram_gb": ram, "storage_gb": storage}


# ------------------------------------------------------------------ titles
NOISE_PHRASES = [
    "pta approved", "non pta", "non-pta", "official warranty", "official", "warranty", "brand new",
    "box pack", "boxpack", "with box", "dual sim", "single sim", "smartphone", "smart phone",
    "mobile phone", "mobile", "phone", "cell phone", "free delivery", "original", "imported",
    "global version", "international version", "pakistan", "1 year", "one year",
    "ram", "rom", "storage", "memory", "display", "camera", "battery", "mah", "inch", "inches",
    "with", "and", "the", "new", "for", "of", "by", "in", "–", "-",
]
COLOR_WORDS = {
    "black", "white", "blue", "green", "red", "gold", "silver", "gray", "grey", "purple", "pink",
    "yellow", "orange", "midnight", "starlight", "graphite", "titanium", "natural", "desert", "violet",
    "lavender", "mint", "cream", "bronze", "aqua", "cyan", "navy", "lime", "coral", "sky", "ocean",
    "dark", "light", "deep", "space", "rose", "phantom", "awesome", "glacier", "jade", "obsidian",
}
VARIANT_WORDS = {"pro", "max", "plus", "ultra", "lite", "mini", "fe", "neo", "prime", "air", "5g", "4g", "edge", "fold", "flip", "s", "e", "c", "x", "t"}
# words that always mean the listing is an accessory, not the device itself
STRONG_ACCESSORY_WORDS = {
    "case", "cover", "protector", "tempered", "pouch", "skin", "holder", "sleeve", "sticker", "housing",
    "replacement", "lcd", "touchpad", "keyboard", "mouse", "bag", "backpack", "tripod",
}
# words that only mean "accessory" when the title has no device spec (RAM/storage)
WEAK_ACCESSORY_WORDS = {"charger", "cable", "adapter", "strap", "stand", "earbuds", "earphone", "headphone", "lens", "battery", "screen", "panel", "glass"}
CONDITION_WORDS = {"used", "refurbished", "refurb", "open box", "pre-owned", "second hand", "2nd hand", "kit", "non-pta", "non pta", "jv"}


def normalize_title(title: str | None, brand: str | None = None) -> str:
    """Lower-case, remove noise phrases, colours, storage/RAM tokens and brand words."""
    t = (clean_text(title) or "").lower()
    t = re.split(r"[|,•]", t)[0]  # marketing details usually follow the first | or comma
    t = re.sub(r"\([^)]*\)|\[[^\]]*\]", " ", t)  # bracketed marketing text
    t = STORAGE_PAIR_RE.sub(" ", t)
    t = GB_RE.sub(" ", t)
    t = re.sub(r"[^a-z0-9+ ]", " ", t)
    for p in sorted(NOISE_PHRASES, key=len, reverse=True):
        t = re.sub(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])", " ", t)
    brand_l = (brand or "").lower()
    toks = []
    for tok in t.split():
        if tok in COLOR_WORDS:
            continue
        if brand_l and tok == brand_l:
            continue
        if tok in BRAND_ALIASES and tok not in SERIES_WORDS and BRAND_ALIASES[tok] == brand:
            continue
        toks.append(tok)
    return WS_RE.sub(" ", " ".join(toks)).strip()


SPEC_TOKEN_RE = re.compile(r"^(\d+(hz|mp|mah|w|nm|k|x|th|nd|rd|st)|ip\d+|hdr\d+\+?|\d+(gb|tb)|wifi\d*|usb\d*)$")


def model_tokens(norm_title: str) -> dict:
    """Split a normalised title into model-code tokens, variant words and series words.

    A model code is a token mixing letters and digits (a15, s24, 40i, fold8) or
    a pure number right after a series word or at the start (iphone 15,
    note 13, pixel 9). Spec tokens (120hz, 50mp, 5000mah, ip68) are ignored.
    """
    toks = norm_title.split()
    codes = []
    for i, t in enumerate(toks):
        if t in VARIANT_WORDS or SPEC_TOKEN_RE.match(t) or len(t) > 8:
            continue
        if re.search(r"\d", t) and re.search(r"[a-z]", t):
            codes.append(t)
        elif t.isdigit() and (i == 0 or toks[i - 1] in SERIES_WORDS):
            codes.append(t)
    variants = sorted({t for t in toks if t in VARIANT_WORDS})
    series = sorted({t for t in toks if t in SERIES_WORDS})
    return {"codes": sorted(set(codes)), "variants": variants, "series": series}


def model_key(norm_title: str) -> str:
    """Compact blocking key: series + model codes + variant words."""
    mt = model_tokens(norm_title)
    return " ".join(mt["series"] + mt["codes"] + mt["variants"])


def is_accessory(title: str | None) -> bool:
    t = set(re.findall(r"[a-z]+", (title or "").lower()))
    if t & STRONG_ACCESSORY_WORDS:
        return True
    specs = extract_specs(title)
    return bool(t & WEAK_ACCESSORY_WORDS) and not (specs["storage_gb"] or specs["ram_gb"])


def condition_flag(title: str | None) -> str:
    t = (title or "").lower()
    for w in CONDITION_WORDS:
        if w in t:
            return "used_or_nonstandard"
    return "new"


# ------------------------------------------------------------------ cleaning
def clean_record(rec: dict) -> tuple[dict | None, str | None]:
    """Validate and standardise one raw record.

    Returns (clean_record, None) on success or (None, reason) on rejection.
    Original values are kept next to normalised ones for traceability.
    """
    source = clean_text(rec.get("source_name"))
    pid = clean_text(rec.get("product_id"))
    if not source or not pid:
        return None, "missing_source_identifier"
    name = clean_text(rec.get("product_name"))
    if not name:
        return None, "missing_product_name"
    try:
        cur = parse_price(rec.get("current_price"))
        orig = parse_price(rec.get("original_price"))
    except ValueError:
        return None, "incorrect_currency"
    if cur is None:
        return None, "missing_price"
    if cur <= 0:
        return None, "invalid_price_non_positive"
    if cur > 5_000_000:
        return None, "invalid_price_outlier"
    if orig is not None and orig <= 0:
        orig = None
    if orig is None or orig < cur:
        # an original price below the selling price is not a discount; keep current as baseline
        orig = cur
    avail = parse_availability(rec.get("availability"))
    if avail is None:
        return None, "invalid_availability"
    disc_amt = round(orig - cur, 2)
    disc_pct = round(disc_amt / orig * 100, 2) if orig else 0.0
    if not (0 <= disc_pct < 100):
        return None, "invalid_discount"

    return {
        "source_name": source.lower(),
        "product_id": pid,
        "product_name": name,
        "brand_original": clean_text(rec.get("brand")),
        "category": clean_text(rec.get("category")) or "Uncategorized",
        "source_category": clean_text(rec.get("source_category")),
        "seller_name": clean_text(rec.get("seller_name")) or "Unknown",
        "current_price": cur,
        "original_price": orig,
        "discount_amount": disc_amt,
        "discount_percentage": disc_pct,
        "advertised_discount_raw": clean_text(rec.get("discount_percentage")),
        "currency": "PKR",
        "in_stock": bool(avail),
        "product_url": clean_text(rec.get("product_url")),
        "product_sku": clean_text(rec.get("product_sku")),
        "scrape_timestamp": clean_text(rec.get("scrape_timestamp")),
    }, None


def normalize_record(rec: dict) -> dict:
    """Derive normalised brand / title / specs. Original values stay untouched."""
    name = rec.get("product_name") or ""
    brand = normalize_brand(rec.get("brand_original"), name)
    norm = normalize_title(name, brand)
    specs = extract_specs(name)
    return {
        "brand": brand or "Unknown",
        "product_name_normalized": norm,
        "ram_gb": specs["ram_gb"],
        "storage_gb": specs["storage_gb"],
        "model_key": model_key(norm),
        "is_accessory": is_accessory(name),
        "condition": condition_flag(name),
    }


def clean_and_normalize(rec: dict) -> tuple[dict | None, str | None]:
    clean, reason = clean_record(rec)
    if clean is None:
        return None, reason
    return {**clean, **normalize_record(clean)}, None


# ------------------------------------------------------------------ matching
def match_score(a: dict, b: dict) -> tuple[float, dict]:
    """Score two cleaned records (one per store). Returns (score 0-1, evidence).

    Hard blockers (score 0): different brand, accessory or used/non-standard
    listing, different category, conflicting storage or RAM, conflicting
    model numbers, conflicting variant words (Pro vs non-Pro, 4G vs 5G).
    """
    ev: dict = {}
    if a.get("brand") in (None, "Unknown") or a.get("brand") != b.get("brand"):
        return 0.0, {"blocker": "brand"}
    if a.get("is_accessory") or b.get("is_accessory"):
        return 0.0, {"blocker": "accessory"}
    if a.get("condition") != "new" or b.get("condition") != "new":
        return 0.0, {"blocker": "condition"}
    if a.get("category") != b.get("category"):
        return 0.0, {"blocker": "category"}
    for spec in ("storage_gb", "ram_gb"):
        va, vb = a.get(spec), b.get(spec)
        if va and vb and va != vb:
            return 0.0, {"blocker": spec}
    ma = model_tokens(a.get("product_name_normalized") or "")
    mb = model_tokens(b.get("product_name_normalized") or "")
    if not ma["codes"] or not mb["codes"]:
        return 0.0, {"blocker": "no_model_number"}
    if set(ma["codes"]) != set(mb["codes"]):
        return 0.0, {"blocker": "model_number", "a": ma["codes"], "b": mb["codes"]}
    if set(ma["variants"]) != set(mb["variants"]):
        return 0.0, {"blocker": "variant", "a": ma["variants"], "b": mb["variants"]}
    sa, sb = set(ma["series"]) - {"galaxy", "iphone"}, set(mb["series"]) - {"galaxy", "iphone"}
    if sa != sb:  # e.g. "Tab A9" vs "A9", "Hot 40i" vs "Smart 40i"
        return 0.0, {"blocker": "series", "a": sorted(sa), "b": sorted(sb)}

    fuzzy = _token_set_ratio(a.get("product_name_normalized") or "", b.get("product_name_normalized") or "")
    storage_both = bool(a.get("storage_gb") and b.get("storage_gb"))
    ram_both = bool(a.get("ram_gb") and b.get("ram_gb"))
    series_ok = set(ma["series"]) == set(mb["series"])
    score = 0.25  # brand
    score += 0.30  # model numbers + variants identical
    score += 0.15 if storage_both else 0.0
    score += 0.05 if ram_both else 0.0
    score += 0.05 if series_ok else 0.0
    score += 0.20 * fuzzy
    ev.update(
        brand=a["brand"], model_codes=ma["codes"], variants=ma["variants"], storage_match=storage_both,
        ram_match=ram_both, series_match=series_ok, fuzzy=round(fuzzy, 3),
    )
    return round(min(score, 1.0), 4), ev


def confidence_level(score: float, high: float = 0.85, medium: float = 0.70, low: float = 0.55) -> str:
    if score >= high:
        return "high"
    if score >= medium:
        return "medium"
    if score >= low:
        return "low"
    return "unmatched"


def match_products(left: list[dict], right: list[dict], high=0.85, medium=0.70, low=0.55) -> list[dict]:
    """Match each Daraz (left) listing to its best Telex (right) offer.

    Daraz is a marketplace, so several sellers can list the same phone; each
    Daraz listing gets at most one Telex partner, while one Telex offer may be
    matched by several Daraz listings (that is what ``compare_sellers`` uses).
    Candidates are blocked by brand; ties go to the cheaper Telex offer.
    """
    by_brand: dict[str, list[dict]] = {}
    for r in right:
        by_brand.setdefault(r.get("brand"), []).append(r)
    out = []
    for l in left:
        best = None
        for r in by_brand.get(l.get("brand"), []):
            s, ev = match_score(l, r)
            if s >= low and (best is None or (s, -r["current_price"]) > (best[0], -best[1]["current_price"])):
                best = (s, r, ev)
        if best:
            s, r, ev = best
            out.append({
                "daraz_product_id": l["product_id"],
                "telex_product_id": r["product_id"],
                "confidence_score": s,
                "confidence_level": confidence_level(s, high, medium, low),
                "evidence": ev,
            })
    return out

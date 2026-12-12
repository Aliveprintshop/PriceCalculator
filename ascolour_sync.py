#!/usr/bin/env python3
"""
AS Colour -> ascolour-products.json + ascolour-skus.json (weekly, GitHub Actions).

Decisions (Austin, 6 Dec 2026):
  - Pricing: our AS Colour account price is the blank cost (case_price); the
    site charges it x 1.5 plus decoration, exactly like SanMar and S&S. Size
    upcharges and dearer colours come from AS Colour's own per-SKU prices.
  - Products: apparel, hats and bags. Canvas, Gadgets and anything AS Colour
    marks discontinued are left out.
  - A style number already used on the site by another brand (4072, 4074,
    5054, 5056, 5058 on 6 Dec) is added with ASC after the number: 4072ASC.
  - Decoration methods and minimums: the same as every other product.

API (AS Colour US API Overview PDF + their email): https://api.ascolour.com/v1,
header Subscription-Key; account prices from /catalog/pricelist with a Bearer
token from POST /api/authentication (website login). 120 calls a minute per key.

Photos: the colour's own photo (imageType = colour name) is the Front, "<COLOUR>
- BACK" the Back; "<COLOUR> - SIDE" and the style's model shots go in the photo
row. Each flat gets a measured crop box like SanMar's. A colour with no front
photo is hidden.

ascolour-skus.json maps each AS Colour SKU to (style key, colour, size) so the
hourly stock build (stock_build.py) can join AS Colour's inventory list.

Secrets: ASCOLOUR_SUBSCRIPTION_KEY, ASCOLOUR_EMAIL, ASCOLOUR_PASSWORD.
The public summary shows counts and names only, never prices.
"""
import collections, json, os, re, sys, time
import urllib.error, urllib.parse, urllib.request

import ss_sync   # shared helpers: clean_desc, add_crops (crop boxes) and its log

KEY = os.environ.get("ASCOLOUR_SUBSCRIPTION_KEY", "").strip()
EMAIL = os.environ.get("ASCOLOUR_EMAIL", "").strip()
PASSWORD = os.environ.get("ASCOLOUR_PASSWORD", "").strip()
OUT = os.environ.get("ASC_OUT_FILE", "ascolour-products.json")
SKU_OUT = os.environ.get("ASC_SKU_FILE", "ascolour-skus.json")
CATALOG = os.environ.get("ASC_CATALOG", "products.json")
BASE = "https://api.ascolour.com/v1"
BRAND = "AS Colour"
SUFFIX = "ASC"

SKIP_TYPES = {"canvas", "gadgets"}
SIZE_ORDER = ["0", "1", "2", "3", "4", "5", "6", "7", "8", "10", "12", "14", "16",
              "XXS", "2XS", "XS", "S", "M", "L", "XL", "2XL", "3XL", "4XL", "5XL", "6XL", "OSFA"]

LOG = []
_last = [0.0]
TOKEN = [None]


def log(s):
    LOG.append(s)


def norm(s):
    return re.sub(r"[^A-Z0-9]", "", str(s or "").upper())


# ---------------------------------------------------------------- API
def call(path, params=None, auth=False, method="GET", body=None, tries=4):
    url = BASE + path + ("?" + urllib.parse.urlencode(params) if params else "")
    for i in range(tries):
        wait = 0.55 - (time.time() - _last[0])      # stay under 120 calls a minute
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        h = {"Accept": "application/json", "Subscription-Key": KEY, "User-Agent": "AlivePrintShop-catalog-sync"}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h["Content-Type"] = "application/json"
        if auth and TOKEN[0]:
            h["Authorization"] = "Bearer " + TOKEN[0]
        req = urllib.request.Request(url, data=data, headers=h, method=method)
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read().decode("utf-8") or "null")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code in (429, 500, 502, 503, 504) and i < tries - 1:
                time.sleep(20 * (i + 1))
                continue
            raise RuntimeError(f"HTTP {e.code} on {path}")
        except (urllib.error.URLError, TimeoutError):
            if i < tries - 1:
                time.sleep(10 * (i + 1))
                continue
            raise


def rows(j):
    if isinstance(j, list):
        return j
    if isinstance(j, dict):
        for k in ("data", "items", "results"):
            if isinstance(j.get(k), list):
                return j[k]
    return []


def paged(path, params=None, auth=False, limit=400):
    out, page = [], 1
    while page <= limit:
        got = rows(call(path, dict(params or {}, pageNumber=page, pageSize=250), auth=auth))
        out += got
        if len(got) < 250:
            break
        page += 1
    return out


def login():
    if not (EMAIL and PASSWORD):
        return False
    j = call("/api/authentication", method="POST", body={"email": EMAIL, "password": PASSWORD})
    if isinstance(j, dict):
        d = j.get("data") if isinstance(j.get("data"), dict) else {}
        TOKEN[0] = j.get("token") or j.get("accessToken") or j.get("access_token") or d.get("token")
    return bool(TOKEN[0])


# ---------------------------------------------------------------- mapping
NAME_TYPES = (("cap", "headwear"), ("beanie", "headwear"), ("bucket", "headwear"), ("hat", "headwear"),
              ("tote", "bags"), ("bag", "bags"), ("backpack", "bags"),
              ("hood", "hooded sweatshirts"), ("crew", "crew sweatshirts"), ("zip", "zip sweatshirts"),
              ("windbreaker", "jackets"), ("jacket", "jackets"), ("vest", "jackets"),
              ("short", "shorts"), ("pant", "track pants"), ("polo", "polos"), ("shirt", "shirts"),
              ("tee", "t-shirts"), ("tank", "singlets / tanks"), ("singlet", "singlets / tanks"))


def category_for(ptype, gender, name):
    t, g, n = (ptype or "").lower(), (gender or "").lower(), (name or "").lower()
    if not t.strip() or t.strip() == "to be filled in":
        # AS Colour leaves the type blank on a few real garments (1184 cap,
        # 5163S crew, 5502 windbreaker...). Use the name; displays, vouchers,
        # keychains and the like still match nothing and are left out.
        t = next((typ for word, typ in NAME_TYPES if re.search(r"\b" + word, n)), "")
        if not t or re.search(r"\b(pos|voucher|gondola|rail|rack|keychain|bundle)\b", n):
            return None
    if "headwear" in t:
        return "Caps"
    if "bag" in t:
        return "Bags"
    if "baby" in g or "infant" in g or "toddler" in g or "baby" in n or "toddler" in n:
        return "Infant & Toddler"
    if "kid" in g or "youth" in g or "kids" in n or "youth" in n:
        return "Youth"
    womens = "women" in g and not re.search(r"(^|[^o])mens|unisex", g)
    if womens or re.search(r"\bwo?mns\b|\bwomens\b", n):
        return "Women's"
    if any(k in t for k in ("short", "pant", "bottom", "trouser", "jogger")):
        return "Bottoms"
    if "jacket" in t or "vest" in t or "outer" in t:
        return "Outerwear"
    if "polo" in t:
        return "Polos/Knits"
    if t in ("shirts", "shirt") or "woven" in t or "flannel" in n or "button" in n:
        return "Woven Shirts"
    if "sweat" in t or "hood" in t or "fleece" in t or "crew" in t:
        return "Sweatshirts/Fleece"
    if "t-shirt" in t or "tee" in t or "singlet" in t or "tank" in t:
        return "T-Shirts"
    return None


def size_name(s):
    u = re.sub(r"\s+", " ", str(s or "").strip()).upper()
    if u in ("ONE SIZE", "OS", "OSFA", "ADJUSTABLE", "ONE SIZE FITS ALL"):
        return "OSFA"
    return {"XXL": "2XL", "XXXL": "3XL", "XXXXL": "4XL", "XXXXXL": "5XL", "XXS": "2XS"}.get(u, u)


def size_key(s):
    return (SIZE_ORDER.index(s) if s in SIZE_ORDER else 50, s)


def title_colour(c):
    return " ".join(w.capitalize() if not re.fullmatch(r"[A-Z]{1,2}\d*|\d+", w) else w
                    for w in re.sub(r"\s+", " ", str(c or "").strip()).split(" "))


def style_title(p):
    nm = re.sub(r"\s*\|\s*[\w-]+\s*$", "", str(p.get("styleName") or "")).strip()
    return nm or str(p.get("styleCode"))


# ---------------------------------------------------------------- build
def build(p, variants, images, prices, hexes, site_keys, skus_out):
    code = str(p.get("styleCode") or "").strip()
    title = style_title(p)
    cat = category_for(p.get("productType"), p.get("gender"), title)
    if not cat:
        return None, f"{code} {title}: type '{p.get('productType')}' is not apparel, hats or bags, skipped"
    key = code if norm(code) not in site_keys else code + SUFFIX
    if key != code:
        log(f"{code}: style number already used by another brand on the site, added as {key}")

    grid, first = collections.defaultdict(dict), collections.OrderedDict()
    sku_of = collections.defaultdict(dict)
    for v in variants:
        if v.get("discontinued"):
            continue
        pr = prices.get(v.get("sku"))
        if not pr or pr <= 0:
            continue
        c, sz = str(v.get("colour") or "").strip().upper(), size_name(v.get("sizeCode"))
        if not c:
            continue
        grid[c][sz] = max(grid[c].get(sz, 0), pr)
        first.setdefault(c, v)
        sku_of[c][sz] = v.get("sku")
    if not grid:
        return None, f"{code} {title}: no priced, current SKU, skipped"

    def base_of(g):
        if "OSFA" in g:
            return g["OSFA"]
        return min([v for s, v in g.items() if s in ("XS", "S", "M", "L", "XL")] or list(g.values()))

    cbase = {c: round(base_of(g), 2) for c, g in grid.items()}
    counts = collections.Counter(cbase.values())
    usual = min(counts, key=lambda v: (-counts[v], v))
    premium = {c for c, b in cbase.items() if b > usual * 1.10 + 0.005}
    regular = set(grid) - premium
    base = max(cbase[c] for c in regular)
    by_size = {}
    for c in regular:
        for sz, v in grid[c].items():
            by_size[sz] = max(by_size.get(sz, 0), v)
    upcharges = {s: round(v - base, 2) for s, v in by_size.items() if v - base > 0.004}
    sizes = sorted({s for g in grid.values() for s in g}, key=size_key)
    if premium:
        log(f"{code}: {len(premium)} of {len(grid)} colours cost more than the usual colour, priced separately")

    by_type = {}
    for im in images:
        t = str(im.get("imageType") or "").strip().upper()
        u = im.get("urlZoom") or im.get("urlStandard")
        if t and u and t not in by_type:
            by_type[t] = u
    style_shots = [by_type[t] for t in ("MAIN", "FRONT", "BACK", "SIDE", "TURN") if t in by_type]

    out_colours, no_back = [], 0
    for c, v in first.items():
        front = by_type.get(c) or (v.get("imageUrl") or None)
        if not front:
            log(f"{code} {title_colour(c)}: no front photo, colour hidden")
            continue
        back = by_type.get(c + " - BACK")
        if not back:
            no_back += 1
        gallery = [u for u in (by_type.get(c + " - SIDE"),) if u] + style_shots
        hx = (hexes.get(c) or "").lstrip("#")
        col = {
            "name": title_colour(c),
            "code": c,
            "hex": ("#" + hx.upper()) if re.fullmatch(r"[0-9A-Fa-f]{6}", hx) else "#CCCCCC",
            "pms": None,
            "images": {"front_flat": front, "back_flat": back, "front_model": None,
                       "back_model": None, "side_model": None, "gallery": gallery},
        }
        extra = round(cbase[c] - base, 2) if c in premium else 0
        if extra > 0.004:
            col["upcharge"] = extra
        out_colours.append(col)
        for sz, sku in sku_of[c].items():
            skus_out[sku] = [key, col["name"], sz]
    if not out_colours:
        return None, f"{code} {title}: no colour has a photo, skipped"
    if no_back:
        log(f"{code}: {no_back} colour(s) without a back photo (Back button hidden)")

    try:
        weight = round(float(next(v["weight"] for v in variants if v.get("weight"))) * 2.20462, 2)  # kg -> lb
    except (StopIteration, TypeError, ValueError):
        weight = None
    desc = ss_sync.clean_desc(p.get("description")) or p.get("shortDescription") or title
    comp = str(p.get("composition") or "").strip()
    if comp and comp.lower() not in desc.lower():
        desc = (desc if desc.endswith(".") else desc + ".") + " " + comp.rstrip(".") + "."
    return {
        "style": key,
        "name": f"{BRAND} {title}. {key}",
        "brand": BRAND,
        "category": cat,
        "subcategory": p.get("productType") or "",
        "description": desc,
        "case_price": round(base, 2),
        "case_sale_price": None, "sale_start_date": None, "sale_end_date": None,
        "msrp": None,
        "piece_weight_lbs": weight,
        "product_status": "Regular",
        "discontinued": False,
        "available_sizes": sizes,
        "size_upcharges": upcharges,
        "colors": out_colours,
        "source": "ascolour",
        "vendor_style": code,
        "spec_sheet": p.get("productSpecURL") or None,
        "decoration_spec_sheet": None,
    }, None


def main():
    if not KEY:
        print("::error::ASCOLOUR_SUBSCRIPTION_KEY missing")
        return 1
    site_keys = set()
    try:
        for q in json.load(open(CATALOG, encoding="utf-8")).get("products", []):
            if q.get("source") != "ascolour":
                site_keys.add(norm(q.get("style")))
    except Exception as e:
        print(f"::error::{CATALOG} unreadable ({e}) - cannot check for duplicates, not overwriting {OUT}")
        return 1

    if not login():
        print("::error::AS Colour login failed (ASCOLOUR_EMAIL / ASCOLOUR_PASSWORD) - no account prices, "
              f"not overwriting {OUT}")
        return 1
    prices = {}
    for r in paged("/catalog/pricelist", auth=True):
        try:
            prices[r["sku"]] = float(r.get("price") or 0)
        except (KeyError, TypeError, ValueError):
            pass
    hexes = {}
    for r in paged("/catalog/colours"):
        c = str(r.get("colour") or "").strip().upper()
        if c:
            hexes[c] = r.get("hex") or r.get("hex2") or ""
    # The style list comes in pages of 250, and AS Colour's order can shift
    # between page requests (a new style pushed the Carrie Tote 1001 off the
    # list on 9 Dec 2026). Read it twice and keep every style seen once.
    seen = {}
    for _ in range(2):
        for p in paged("/catalog/products"):
            if isinstance(p, dict) and str(p.get("styleCode") or "").strip():
                seen.setdefault(str(p.get("styleCode")).strip(), p)
    # Any style we had last time but didn't see now is asked for by itself.
    try:
        with open(OUT, encoding="utf-8") as f:
            prev = json.load(f)
        prev = prev.get("products", prev) if isinstance(prev, dict) else prev
        for code in {str(x.get("style") or "") for x in prev if isinstance(x, dict)}:
            base = code[:-len(SUFFIX)] if code.endswith(SUFFIX) else code
            if base and base not in seen:
                try:
                    j = call(f"/catalog/products/{urllib.parse.quote(base)}")
                    got = [j] if isinstance(j, dict) and j.get("styleCode") else [r for r in rows(j) if isinstance(r, dict)]
                except Exception:
                    got = []
                if got:
                    seen[base] = got[0]
                    log(f"{base}: missing from the style list this time, read on its own")
    except (OSError, ValueError):
        pass
    products_api = list(seen.values())
    live = [p for p in products_api if not p.get("discontinued")
            and str(p.get("productType") or "").strip().lower() not in SKIP_TYPES]
    log(f"AS Colour styles: {len(products_api)}; current apparel/hats/bags candidates: {len(live)}; "
        f"priced SKUs: {len(prices)}; colours with a swatch: {sum(1 for v in hexes.values() if v)}")
    if not live or not prices:
        print(f"::error::AS Colour returned no products or no prices - not overwriting {OUT}")
        return 1

    products, skipped, skus_out = [], [], {}
    for p in sorted(live, key=lambda p: str(p.get("styleCode"))):
        code = str(p.get("styleCode") or "").strip()
        if not code:
            continue
        try:
            variants = paged(f"/catalog/products/{urllib.parse.quote(code)}/variants", limit=20)
            images = rows(call(f"/catalog/products/{urllib.parse.quote(code)}/images"))
        except Exception as e:
            skipped.append(f"{code}: API error {e}")
            continue
        res, why = build(p, variants, images, prices, hexes, site_keys, skus_out)
        if res:
            products.append(res)
        else:
            skipped.append(why)

    if len(products) < 0.6 * len(live):
        print(f"::error::Only {len(products)}/{len(live)} styles built - not overwriting {OUT}")
        print("\n".join(skipped + LOG))
        return 1

    previous = []
    if os.path.exists(OUT):
        try:
            previous = json.load(open(OUT, encoding="utf-8")).get("products", [])
        except Exception:
            pass
    ss_sync.add_crops(products, previous)
    ss_sync.fix_outlier_crops(products, log)   # white-on-white and missing crops
    LOG.extend(ss_sync.LOG)

    doc = {"generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "source": "AS Colour API v1", "brands": [BRAND],
           "product_count": len(products), "products": products}
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=1, ensure_ascii=False)
    with open(SKU_OUT, "w", encoding="utf-8") as f:
        json.dump({"generated_at": doc["generated_at"], "skus": skus_out}, f, separators=(",", ":"))

    cats = collections.Counter(p["category"] for p in products)
    lines = ["# AS Colour sync", "",
             f"- Styles on the site: {len(products)} (of {len(live)} current apparel/hats/bags; skipped {len(skipped)})",
             "- Colours: " + str(sum(len(p['colors']) for p in products)) + f" · SKUs mapped for stock: {len(skus_out)}",
             "- Categories: " + ", ".join(f"{k} {v}" for k, v in cats.most_common()), ""]
    if skipped:
        lines += ["## Skipped", ""] + [f"- {s}" for s in skipped] + [""]
    if LOG:
        lines += ["## Notes", ""] + [f"- {l}" for l in LOG] + [""]
    lines += ["## Styles", "", "| Key | Name | Category | Colours | Sizes |", "|---|---|---|---|---|"]
    for p in products:
        lines.append(f"| {p['style']} | {p['name'][len(BRAND) + 1:70]} | {p['category']} | {len(p['colors'])} | "
                     f"{p['available_sizes'][0]}-{p['available_sizes'][-1]} |")
    text = "\n".join(lines) + "\n"
    print(text)
    sp = os.environ.get("GITHUB_STEP_SUMMARY")
    if sp:
        open(sp, "a", encoding="utf-8").write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())

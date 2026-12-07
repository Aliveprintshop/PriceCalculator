"""AS Colour connection test (manual GitHub Action: "AS Colour connection test").

Finds out how AS Colour's API answers for our account, so the real sync can be
built from facts rather than guesses.

  - Secrets (Settings -> Secrets and variables -> Actions):
      ASCOLOUR_SUBSCRIPTION_KEY  the API / subscription key AS Colour issued
      ASCOLOUR_EMAIL             the email of the AS Colour wholesale login (optional)
      ASCOLOUR_PASSWORD          that login's password (optional)
    The key alone usually opens the catalogue and stock; the email and
    password unlock our account pricing.
  - It tries the known AS Colour API hosts and paths and reports, for each,
    the HTTP status and a count. The public output (run summary + log) shows
    COUNTS AND FIELD NAMES ONLY: no price values, no keys, no tokens.
  - The artifact `ascolour-test` (3 days) holds the style list (codes, names,
    colours, sizes, photo coverage) and which price fields exist. No prices.
  - Duplicate check against products.json: AS Colour style codes already on
    the site are listed; the real sync will skip them.

Standard library only.
"""
import collections, json, os, re, sys, urllib.error, urllib.parse, urllib.request

OUT = os.environ.get("ASC_OUT", "ascolour-out")
KEY = os.environ.get("ASCOLOUR_SUBSCRIPTION_KEY", "").strip()
EMAIL = os.environ.get("ASCOLOUR_EMAIL", "").strip()
PASSWORD = os.environ.get("ASCOLOUR_PASSWORD", "").strip()
HOSTS = ["https://api.ascolour.com/v1"]   # per "AS Colour US - API Overview" PDF
PRICEY = re.compile(r"price|cost|rrp|msrp|wholesale|amount", re.I)
lines = []


def say(s=""):
    print(s)
    lines.append(s)


def finish(code=0):
    p = os.environ.get("GITHUB_STEP_SUMMARY")
    if p:
        with open(p, "a", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    sys.exit(code)


if not KEY:
    say("## AS Colour connection test\n\n**Missing secret.** Add `ASCOLOUR_SUBSCRIPTION_KEY` "
        "(and, if you have them, `ASCOLOUR_EMAIL` and `ASCOLOUR_PASSWORD`) under Settings → "
        "Secrets and variables → Actions, then run again.")
    finish(1)


_last = [0.0]


def call(url, method="GET", body=None, token=None, key_header="Subscription-Key"):
    # AS Colour allows 120 calls a minute per key: keep to about 1.5 a second.
    import time
    wait = 0.6 - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    _last[0] = time.time()
    h = {"Accept": "application/json", "User-Agent": "AlivePrintShop-catalog-test", key_header: KEY}
    if token:
        h["Authorization"] = "Bearer " + token
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=90) as r:
            raw = r.read()
            try:
                return r.status, json.loads(raw or b"null")
            except ValueError:
                return r.status, None
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception as e:  # DNS, TLS, timeout
        return type(e).__name__, None


def items_of(j):
    """The list inside a typical paged answer."""
    if isinstance(j, list):
        return j
    if isinstance(j, dict):
        for k in ("data", "items", "results", "products", "value", "records"):
            if isinstance(j.get(k), list):
                return j[k]
    return []


def fields(rows):
    seen = []
    for r in rows[:50]:
        if isinstance(r, dict):
            for k in r:
                if k not in seen:
                    seen.append(k)
    return seen


def safe_fields(rows):
    f = fields(rows)
    return ", ".join(("💲" + k) if PRICEY.search(k) else k for k in f) or "(none)"


say("## AS Colour connection test\n")
say("Secrets present: subscription key ✅, email " + ("✅" if EMAIL else "—") +
    ", password " + ("✅" if PASSWORD else "—") + "\n")

# 1. Find the host + key header that answers the catalogue.
base, khdr, colours = None, None, None
say("### 1. Catalogue access (key only)\n")
say("| Host | Key header | /catalog/colours |")
say("|---|---|---|")
for h in HOSTS:
    for kh in ("Subscription-Key",):
        st, j = call(h + "/catalog/colours", key_header=kh)
        n = len(items_of(j)) if j is not None else 0
        say(f"| `{h}` | `{kh}` | {st}" + (f" · {n} colours" if st == 200 else "") + " |")
        if st == 200 and base is None:
            base, khdr, colours = h, kh, items_of(j)
    if base:
        break

if not base:
    say("\n**No catalogue answer.** The key may be for another region, not active yet, or the API "
        "may live at a different address. Send the welcome email/PDF AS Colour gave you (without "
        "the key) so the right address can be used.")
    finish(1)

# 2. Login for account pricing (optional).
token = None
say("\n### 2. Account login (email + password)\n")
if EMAIL and PASSWORD:
    for path in ("/api/authentication", "/authentication", "/auth/login"):
        st, j = call(base + path, "POST", {"email": EMAIL, "password": PASSWORD}, key_header=khdr)
        tok = None
        if isinstance(j, dict):
            d = j.get("data") if isinstance(j.get("data"), dict) else {}
            tok = j.get("token") or j.get("accessToken") or j.get("access_token") or d.get("token")
        say(f"- `POST {path}` → {st}" + (" · token received" if tok else ""))
        if tok:
            token = tok
            break
    if not token:
        say("- Login did not return a token. Catalogue and stock can still be built; pricing needs this.")
else:
    say("- Skipped (no `ASCOLOUR_EMAIL` / `ASCOLOUR_PASSWORD`).")

# 3. Products (paged).
say("\n### 3. Products\n")
products, page = [], 1
while page <= 40:
    st, j = call(base + "/catalog/products?" + urllib.parse.urlencode({"pageNumber": page, "pageSize": 250}),
                 token=token, key_header=khdr)
    rows = items_of(j)
    if st != 200 or not rows:
        if page == 1:
            say(f"- `/catalog/products` → {st}")
        break
    products += rows
    if len(rows) < 250:
        break
    page += 1
say(f"- Styles: **{len(products)}**")
say(f"- Product fields: {safe_fields(products)}")


def code_of(p):
    for k in ("styleCode", "style_code", "code", "styleNumber", "sku"):
        if isinstance(p, dict) and p.get(k):
            return str(p[k]).strip()
    return ""


codes = [c for c in (code_of(p) for p in products) if c]
cats = {}
for p in products:
    c = (p.get("productType") or p.get("category") or p.get("type") or "?") if isinstance(p, dict) else "?"
    cats[str(c)] = cats.get(str(c), 0) + 1
if cats:
    say("- By type: " + ", ".join(f"{k} {v}" for k, v in sorted(cats.items(), key=lambda x: -x[1])[:15]))

# 4. One sample style in depth: variants, images, stock, price fields.
sample = next((c for c in codes if c.startswith("5001")), codes[0] if codes else None)
detail = {}
if sample:
    say(f"\n### 4. Sample style `{sample}`\n")
    for label, path in (("variants", f"/catalog/products/{sample}/variants"),
                        ("images", f"/catalog/products/{sample}/images"),
                        ("stock", f"/inventory/items?" + urllib.parse.urlencode({"skuFilter": sample + "-"})),
                        ("price list (page 1)", "/catalog/pricelist?pageNumber=1&pageSize=250")):
        st, j = call(base + path, token=token, key_header=khdr)
        rows = items_of(j)
        detail[label] = {"status": st, "count": len(rows), "fields": fields(rows)}
        say(f"- {label}: {st}" + (f" · {len(rows)} rows · fields: {safe_fields(rows)}" if st == 200 else ""))

# 4b. Sample rows (catalogue data only, price-type fields removed) so the
#     sync can map colours, sizes and photos from facts.
def strip(rows, n):
    return [{k: v for k, v in r.items() if not PRICEY.search(k)} for r in rows[:n] if isinstance(r, dict)]


say("\n### 4b. Sample rows (no prices)\n")
say("```")
say("colours: " + json.dumps(strip(colours or [], 3)))
byp = {}
for p in products:
    if isinstance(p, dict):
        byp.setdefault(p.get("productType"), p)
for t in ("T-Shirts", "Headwear", "Bags"):
    p = byp.get(t)
    if not p:
        continue
    sc = p.get("styleCode")
    say(f"product {t}: " + json.dumps(strip([p], 1)))
    st, j = call(base + f"/catalog/products/{sc}/variants", token=token, key_header=khdr)
    rows = items_of(j)
    say(f"variants {sc} ({len(rows)}): " + json.dumps(strip(rows, 4)))
    st, j = call(base + f"/catalog/products/{sc}/images", token=token, key_header=khdr)
    rows = items_of(j)
    types = {}
    for r in rows:
        types[r.get("imageType")] = types.get(r.get("imageType"), 0) + 1
    say(f"images {sc} ({len(rows)}) types {types}: " + json.dumps(strip(rows, 6)))
st, j = call(base + "/inventory/items?" + urllib.parse.urlencode({"skuFilter": "5001-BLACK"}), token=token, key_header=khdr)
say("stock 5001-BLACK: " + json.dumps(strip(items_of(j), 6)))
st, j = call(base + "/catalog/pricelist?pageNumber=1&pageSize=3", token=token, key_header=khdr)
say("pricelist row keys: " + json.dumps([sorted(r.keys()) for r in items_of(j)[:1]]) + " · paging keys: " + json.dumps(sorted(j.keys()) if isinstance(j, dict) else "list"))
say("```")

# 4c. Is the price list wholesale? Signals only, never values: retail prices
#     are one round number for every size; wholesale costs vary by size.
if token:
    pl = []
    for pg in range(1, 200):
        st, j = call(base + "/catalog/pricelist?" + urllib.parse.urlencode({"pageNumber": pg, "pageSize": 250}),
                     token=token, key_header=khdr)
        got = items_of(j)
        pl += got
        if len(got) < 250:
            break
    tee = {r["sku"]: r.get("price") for r in pl if str(r.get("sku", "")).startswith("5001-BLACK-")}
    m = next((v for k, v in tee.items() if k.endswith("-M")), None)
    x2 = next((v for k, v in tee.items() if k.endswith("-2XL") or k.endswith("-XXL")), None)
    whole = [float(v) for v in tee.values() if v is not None and float(v) == int(float(v))]
    say("\n### 4c. Price list check (no values)\n")
    say(f"- Priced SKUs: {len(pl)} · currencies: {sorted({str(r.get('currency')) for r in pl})}")
    say(f"- 5001 Black: {len(tee)} sizes priced; 2XL dearer than M: " +
        ("yes" if (m is not None and x2 is not None and float(x2) > float(m)) else "no") +
        f"; whole-dollar prices: {len(whole)} of {len(tee)}")
    # Compare with the first login's price list (the committed ascolour-products.json,
    # where 5001 was a flat retail-looking price): counts only, no values.
    try:
        old = {p["vendor_style"]: float(p["case_price"]) for p in
               json.load(open("ascolour-products.json", encoding="utf-8"))["products"]}
        lo = collections.defaultdict(list)
        for r in pl:
            sc = str(r.get("sku", "")).split("-")[0]
            if r.get("price") is not None:
                lo[sc].append(float(r["price"]))
        lower = sum(1 for sc, v in old.items() if lo.get(sc) and min(lo[sc]) < v - 0.004)
        same = sum(1 for sc, v in old.items() if lo.get(sc) and abs(min(lo[sc]) - v) <= 0.004)
        higher = sum(1 for sc, v in old.items() if lo.get(sc) and min(lo[sc]) > v + 0.004)
        sizes_vary = sum(1 for sc in old if lo.get(sc) and len({round(x, 2) for x in lo[sc]}) > 1)
        say(f"- Versus the first login's price list (per style, cheapest SKU): lower {lower} · same {same} · higher {higher}")
        say(f"- Styles whose SKUs have more than one price: {sizes_vary} of {len(old)}")
    except Exception as e:
        say(f"- Comparison with the first login skipped ({type(e).__name__})")
    say("- Looks like: " + ("**wholesale** (sizes priced differently)" if (m is not None and x2 is not None and float(x2) > float(m))
                           else "**retail** (one round price for every size)"))

# 5. Duplicates with what's already on the site.
dups = []
try:
    with open("products.json", encoding="utf-8") as f:
        site = json.load(f)
    rows = site if isinstance(site, list) else site.get("products", [])
    have = {str(r.get("style", "")).upper() for r in rows if isinstance(r, dict)}
    dups = sorted(c for c in codes if c.upper() in have or ("ASC-" + c).upper() in have)
except Exception:
    pass
say(f"\n### 5. Already on the site\n\n- {len(dups)} of {len(codes)} AS Colour style codes match an existing style"
    + (": " + ", ".join(dups[:30]) if dups else "."))

os.makedirs(OUT, exist_ok=True)
with open(os.path.join(OUT, "styles.json"), "w", encoding="utf-8") as f:
    slim = []
    for p in products:
        if isinstance(p, dict):
            slim.append({k: v for k, v in p.items() if not PRICEY.search(k)})
    json.dump({"base": base, "key_header": khdr, "login": bool(token), "colours": len(colours or []),
               "styles": slim, "sample": sample, "sample_detail": detail, "duplicates": dups}, f, indent=1)
say("\nStyle list saved to the `ascolour-test` artifact (no prices; deleted after 3 days).")
finish(0)

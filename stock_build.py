#!/usr/bin/env python3
"""Supplier stock for the product page (Austin, 20 Nov 2026).

Writes one small file per style:  <out>/<STYLE>.json
    {"t": "2026-11-20T21:05Z", "v": "sanmar"|"ss", "c": {"<color name>": {"<size>": qty}}}
plus <out>/_meta.json with counts (no prices).

Sources
  SanMar  sanmar_dip.txt over SFTP (updated hourly by SanMar; quantity per
          warehouse, capped by SanMar). Joined to products.json by the colour's
          INVENTORY_KEY ("ikey", written by sync-sanmar.py) and, for colours
          without one yet, by catalog colour name.
  S&S     /v2/products/ for the brands we carry (qty = all warehouses).

Run from the Pages publish (hourly) and the nightly sync, AFTER products.json
is final. Any failure leaves that vendor out; the page then shows no stock
line for those styles instead of a wrong one.

Env: SANMAR_FTP_USER / SANMAR_FTP_PASSWORD (+ optional HOST/PORT),
     SS_ACCOUNT / SS_API_KEY.
Usage: python stock_build.py products.json _site/stock
"""
import base64, collections, csv, io, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from pathlib import Path

CATALOG = sys.argv[1] if len(sys.argv) > 1 else "products.json"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "_site/stock")
NOW = time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime())
DIP_PATHS = ["sanmar_dip.txt", "SanMarPDD/sanmar_dip.txt", "Sanmar_dip.txt", "SanMarPDD/Sanmar_dip.txt",
             "SanMarDIP/sanmar_dip.txt"]


# Stock by warehouse (Austin, 8 Dec 2026): the quote builder shows the
# warehouse closest to the shop. Each stock file gets "w" (colour -> size ->
# warehouse -> qty) and "wh" (warehouse -> [name, lat, lon]); "c" is unchanged.
WH = collections.defaultdict(lambda: collections.defaultdict(lambda: collections.defaultdict(lambda: collections.defaultdict(int))))
WHINFO = {}
SANMAR_WH = {"1": ("Seattle, WA", 47.61, -122.33), "2": ("Cincinnati, OH", 39.10, -84.51), "3": ("Dallas, TX", 32.78, -96.80),
             "4": ("Reno, NV", 39.53, -119.81), "5": ("Robbinsville, NJ", 40.21, -74.62), "6": ("Jacksonville, FL", 30.33, -81.66),
             "7": ("Minneapolis, MN", 44.98, -93.27), "12": ("Phoenix, AZ", 33.45, -112.07), "31": ("Richmond, VA", 37.54, -77.44)}
SS_WH = {"NV": ("Reno, NV", 39.53, -119.81), "IL": ("Lockport, IL", 41.59, -88.06), "KS": ("Olathe, KS", 38.88, -94.82),
         "TX": ("Fort Worth, TX", 32.75, -97.33), "GA": ("McDonough, GA", 33.45, -84.15), "PA": ("Hazleton, PA", 40.96, -75.97),
         "OH": ("West Chester, OH", 39.33, -84.41), "FL": ("Orlando, FL", 28.54, -81.38), "CA": ("California", 34.05, -118.24),
         "NJ": ("New Jersey", 40.06, -74.41), "WA": ("Washington", 47.38, -122.23)}
ASC_WH = {"CA": ("California", 33.87, -118.22), "NC": ("North Carolina", 35.23, -80.84)}
LANE7_WH = {"CADC": ("Baldwin Park, CA", 34.09, -117.96), "NCDC": ("Gastonia, NC", 35.26, -81.19)}


def addw(vend, st, col, sz, wh, q, info):
    key = f"{vend}:{wh}"
    WH[(vend, str(st))][col][sz][key] += max(0, q)
    if key not in WHINFO:
        WHINFO[key] = [info[0], info[1], info[2]] if info else [str(wh), None, None]


def log(m):
    print(m, flush=True)


def norm(s):
    return re.sub(r"[^a-z0-9]", "", str(s or "").lower())


def norm_size(s):
    s = (s or "").strip().upper()
    return {"X-SMALL": "XS", "SMALL": "S", "MEDIUM": "M", "LARGE": "L", "X-LARGE": "XL",
            "XX-LARGE": "2XL", "XXX-LARGE": "3XL", "XXXX-LARGE": "4XL", "XXXXX-LARGE": "5XL"}.get(s, s)


# SanMar's stock file abbreviates colour names ("Dk Hthr Grey", "Ath Maroon")
# and splits one colour over several inventory keys (one per size range), so
# products.json's single key misses most sizes. Expand the usual abbreviations,
# and learn "this file's colour name = that catalog colour" from rows that do
# match by key (8 Dec 2026).
ABBR = {"ath": "athletic", "athl": "athletic", "dk": "dark", "drk": "dark", "lt": "light", "lgt": "light", "hthr": "heather",
        "htr": "heather", "hth": "heather", "hthrd": "heathered", "grey": "gray", "gry": "gray", "mltry": "military",
        "antqu": "antique", "ant": "antique", "chry": "cherry", "choc": "chocolate", "brn": "brown", "ny": "navy", "nvy": "navy",
        "tr": "true", "cl": "classic", "ryl": "royal", "rl": "royal", "mroon": "maroon", "mrn": "maroon", "org": "orange",
        "orng": "orange", "orn": "orange", "grn": "green", "blk": "black", "wht": "white", "chrcl": "charcoal", "char": "charcoal",
        "slv": "silver", "pur": "purple", "prpl": "purple", "brght": "bright", "brt": "bright", "burg": "burgundy", "mediter": "mediterranean",
        "frst": "forest", "kly": "kelly", "crdnl": "cardinal", "sfty": "safety", "ylw": "yellow", "yel": "yellow", "pk": "pink",
        "turq": "turquoise", "aqu": "aqua", "irn": "iron", "stl": "steel", "nat": "natural", "vint": "vintage", "wshd": "washed"}


def cnorm(s):
    toks = re.findall(r"[a-z0-9]+", str(s or "").lower())
    return "".join(ABBR.get(t, t) for t in toks)


def safe_key(style):
    return re.sub(r"[^A-Z0-9_-]", "_", str(style).upper())


# ------------------------------------------------------------------ SanMar
def sanmar_stock(products):
    user, pw = os.environ.get("SANMAR_FTP_USER"), os.environ.get("SANMAR_FTP_PASSWORD")
    if not user or not pw:
        log("::warning::SanMar FTP secrets missing - no SanMar stock")
        return {}
    import paramiko
    host = os.environ.get("SANMAR_FTP_HOST", "ftp.sanmar.com")
    port = int(os.environ.get("SANMAR_FTP_PORT", "2200"))
    t = paramiko.Transport((host, port))
    t.connect(username=user, password=pw)
    sftp = paramiko.SFTPClient.from_transport(t)
    local = Path("/tmp/sanmar_dip.txt")
    got = None
    for p in DIP_PATHS:
        try:
            sftp.get(p, str(local)); got = p; break
        except IOError:
            continue
    if not got:
        for d in (".", "SanMarPDD"):
            try:
                log(f"  {d}: " + ", ".join(sorted(sftp.listdir(d))[:60]))
            except IOError:
                pass
        sftp.close(); t.close()
        log("::warning::sanmar_dip.txt not found - no SanMar stock")
        return {}
    sftp.close(); t.close()
    log(f"  SanMar: downloaded {got} ({local.stat().st_size // 1024} KB)")

    # products.json side: inventory key -> (style, colour name); style+colour name fallback
    by_ikey, by_name, by_exp, styles = {}, {}, {}, set()
    for p in products:
        if p.get("source") not in (None, "", "sanmar"):
            continue
        st = str(p.get("style"))
        styles.add(st.upper())
        for c in p.get("colors") or []:
            if c.get("ikey"):
                by_ikey[str(c["ikey"]).strip()] = (st, c["name"])
            by_name[(st.upper(), norm(c.get("name")))] = (st, c["name"])
            by_exp[(st.upper(), cnorm(c.get("name")))] = (st, c["name"])

    out = collections.defaultdict(lambda: collections.defaultdict(lambda: collections.defaultdict(int)))
    miss = collections.Counter()
    alias = {}
    for learn in (True, False):
      rows = hit = 0
      with open(local, encoding="latin-1", newline="") as f:
          rd = csv.reader(f, delimiter="|", quotechar='"')
          first = next(rd, None)
          idx = {"ikey": 0, "style": 2, "color": 3, "size": 4, "wh": 5, "qty": 6}
          if first and any("CATALOG" in (x or "").upper() for x in first):
              h = [re.sub(r"[\s#]+", "", (x or "").upper()) for x in first]
              def find(*names):
                  for n in names:
                      if n in h:
                          return h.index(n)
                  return None
              idx = {"ikey": find("INVENTORY_KEY", "INVENTORYKEY"), "style": find("CATALOG_NO", "CATALOGNO"),
                     "color": find("CATALOG_COLOR", "CATALOGCOLOR"), "size": find("SIZE"),
                     "qty": find("QUANTITY", "QTY"), "wh": find("WHSE_NO", "WHSENO", "WHSE")}
              first = None
          for row in (_chain(first, rd) if first else rd):
              rows += 1
              try:
                  ik = row[idx["ikey"]].strip() if idx["ikey"] is not None else ""
                  st = row[idx["style"]].strip()
                  q = int(float(row[idx["qty"]] or 0))
                  sz = norm_size(row[idx["size"]])
                  col = row[idx["color"]].strip()
              except (IndexError, ValueError, TypeError):
                  continue
              if learn:
                  m = by_ikey.get(ik)
                  if m:
                      alias.setdefault((st.upper(), norm(col)), m)
                  continue
              m = (by_ikey.get(ik) or alias.get((st.upper(), norm(col))) or by_name.get((st.upper(), norm(col)))
                   or by_exp.get((st.upper(), cnorm(col))))
              if not m:
                  if st.upper() in styles:
                      miss[(st, col, ik)] += 1
                  continue
              hit += 1
              out[m[0]][m[1]][sz] += max(0, q)
              if idx.get("wh") is not None:
                  try:
                      w = str(int(float(row[idx["wh"]] or 0)))
                      addw("sanmar", m[0], m[1], sz, w, q, SANMAR_WH.get(w))
                  except (IndexError, ValueError):
                      pass
    log(f"  SanMar: {rows} stock rows, {hit} matched, {len(out)} styles; {len(miss)} unmatched colours of our styles")
    for (st, col, ik), n in sorted(miss.items(), key=lambda x: (x[0][0] not in ("NL6210", "PC54", "5000", "18500"), -x[1]))[:25]:
        have = [c for (s2, c), _ in by_name.items() if s2 == st.upper()][:12]
        log(f"    unmatched {st} | {col} | ikey {ik} | {n} rows | ours: {', '.join(have)}")
    return out


def _chain(first, rd):
    yield first
    for r in rd:
        yield r


# ------------------------------------------------------------------ S&S
def ss_stock(products):
    acct, key = os.environ.get("SS_ACCOUNT", "").strip(), os.environ.get("SS_API_KEY", "").strip()
    if not acct or not key:
        log("::warning::S&S secrets missing - no S&S stock")
        return {}
    auth = "Basic " + base64.b64encode(f"{acct}:{key}".encode()).decode()

    def get(path, params=None):
        url = "https://api.ssactivewear.com/v2" + path + ("?" + urllib.parse.urlencode(params, safe=",") if params else "")
        for i in range(4):
            req = urllib.request.Request(url, headers={"Authorization": auth, "Accept": "application/json",
                                                       "User-Agent": "AlivePrintShop-stock"})
            try:
                with urllib.request.urlopen(req, timeout=180) as r:
                    left = r.headers.get("X-Rate-Limit-Remaining")
                    if left and left.isdigit() and int(left) < 5:
                        time.sleep(30)
                    return json.loads(r.read().decode("utf-8") or "[]")
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return []
                if e.code in (429, 500, 502, 503, 504) and i < 3:
                    time.sleep(15 * (i + 1)); continue
                raise
            except (urllib.error.URLError, TimeoutError):
                if i < 3:
                    time.sleep(10 * (i + 1)); continue
                raise

    ours = {}
    for p in products:
        if p.get("source") == "ss":
            ours[(norm(p.get("brand")), norm(p.get("vendor_style") or p.get("style")))] = str(p["style"])
    if not ours:
        return {}
    brands = {b for b, _ in ours}
    styles = [s for s in get("/styles/") if norm(s.get("brandName")) in brands
              and (norm(s.get("brandName")), norm(s.get("styleName"))) in ours]
    one = {"ADJUSTABLE", "ONE SIZE", "OSFA", "OS", "ONE SIZE FITS MOST", "OSFM"}
    out = collections.defaultdict(lambda: collections.defaultdict(lambda: collections.defaultdict(int)))
    ids = [str(s["styleID"]) for s in styles]
    sid = {s["styleID"]: ours[(norm(s.get("brandName")), norm(s.get("styleName")))] for s in styles}
    n = 0
    for i in range(0, len(ids), 20):
        for k in get("/products/", {"styleid": ",".join(ids[i:i + 20])}):
            st = sid.get(k.get("styleID"))
            if not st:
                continue
            q = k.get("qty")
            if q is None:
                q = sum(int(w.get("qty") or 0) for w in (k.get("warehouses") or []))
            sz = re.sub(r"\s+", " ", str(k.get("sizeName") or "").strip()).upper()
            sz = "OSFA" if sz in one else {"XXL": "2XL", "XXXL": "3XL", "2X": "2XL", "3X": "3XL"}.get(sz, sz)
            out[st][k.get("colorName") or "Standard"][sz] += max(0, int(q or 0))
            for w in k.get("warehouses") or []:
                ab = str(w.get("warehouseAbbr") or "").upper().strip()
                if ab:
                    addw("ss", st, k.get("colorName") or "Standard", sz, ab, int(w.get("qty") or 0), SS_WH.get(ab))
            n += 1
    log(f"  S&S: {len(styles)} styles, {n} SKUs")
    return out


# ------------------------------------------------------------------ AS Colour
def ascolour_stock(products):
    """AS Colour /v1/inventory/items (all SKUs, per warehouse: CA, NC), joined
    through ascolour-skus.json (written by ascolour_sync.py: sku -> style key,
    colour, size). 120 calls a minute per key, so about 2 calls a second."""
    key = os.environ.get("ASCOLOUR_SUBSCRIPTION_KEY", "").strip()
    if not key:
        log("::warning::ASCOLOUR_SUBSCRIPTION_KEY missing - no AS Colour stock")
        return {}
    if not any(p.get("source") == "ascolour" for p in products):
        return {}
    try:
        skus = json.load(open("ascolour-skus.json", encoding="utf-8")).get("skus", {})
    except Exception as e:
        log(f"::warning::ascolour-skus.json unreadable ({e}) - no AS Colour stock")
        return {}
    have = {str(p["style"]) for p in products if p.get("source") == "ascolour"}
    out = collections.defaultdict(lambda: collections.defaultdict(lambda: collections.defaultdict(int)))
    last, page, n = [0.0], 1, 0
    while page <= 400:
        wait = 0.55 - (time.time() - last[0])
        if wait > 0:
            time.sleep(wait)
        last[0] = time.time()
        url = "https://api.ascolour.com/v1/inventory/items?" + urllib.parse.urlencode({"pageNumber": page, "pageSize": 250})
        req = urllib.request.Request(url, headers={"Accept": "application/json", "Subscription-Key": key,
                                                   "User-Agent": "AlivePrintShop-stock"})
        got = None
        for i in range(4):
            try:
                with urllib.request.urlopen(req, timeout=120) as r:
                    j = json.loads(r.read().decode("utf-8") or "null")
                got = j.get("data") if isinstance(j, dict) else j
                break
            except urllib.error.HTTPError as e:
                if e.code in (429, 500, 502, 503, 504) and i < 3:
                    time.sleep(20 * (i + 1)); continue
                raise
            except (urllib.error.URLError, TimeoutError):
                if i < 3:
                    time.sleep(10 * (i + 1)); continue
                raise
        got = got or []
        for r in got:
            m = skus.get(r.get("sku"))
            if not m or m[0] not in have:
                continue
            out[m[0]][m[1]][m[2]] += max(0, int(r.get("quantity") or 0))
            wh = str(r.get("warehouse") or r.get("warehouseCode") or "").upper().strip()
            if wh:
                addw("ascolour", m[0], m[1], m[2], wh, int(r.get("quantity") or 0), ASC_WH.get(wh))
            n += 1
        if len(got) < 250:
            break
        page += 1
    log(f"  AS Colour: {len(out)} styles, {n} stock rows, {page} pages")
    return out


# ------------------------------------------------------------------ PromoStandards (Lane Seven, PCNA)
def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _soap(url, xml, action="getInventoryLevels"):
    for i in range(3):
        req = urllib.request.Request(url, data=xml.encode(), method="POST",
                                     headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": action})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code < 500 or i == 2:
                return e.read().decode("utf-8", "replace")
        except Exception:
            if i == 2:
                return ""
        time.sleep(3 * (i + 1))
    return ""


def _xml(raw):
    import xml.etree.ElementTree as ET
    try:
        return ET.fromstring(raw)
    except Exception:
        return None


def _L(t):
    return t.rsplit("}", 1)[-1]


def _txt(e, name):
    for c in e.iter():
        if _L(c.tag) == name and c.text and c.text.strip():
            return c.text.strip()
    return ""


def _pool(fn, items, workers=4):
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(fn, items))


def lane7_stock(products):
    """Lane Seven Inventory 2.0.0 (inventory2.php): per part, quantity by
    warehouse (California, North Carolina).

    Changed 8 Dec 2026: the old 1.2.1 service (inventory.php) returned numbers
    that don't match Lane Seven's warehouses (e.g. LS11001 Latte S: 302 there,
    0 in both warehouses), so the quote page showed stock that wasn't there."""
    uid, pw = os.environ.get("LANE7_ID", "").strip(), os.environ.get("LANE7_PASSWORD", "").strip()
    if not uid or not pw:
        log("::warning::Lane Seven secrets missing - no Lane Seven stock")
        return {}
    url = "https://promostandards.lanesevenapparel.com/inventory2.php"
    mine = [p for p in products if p.get("source") == "lane7"]

    def num(e, name):
        for c in e.iter():
            if _L(c.tag) == name:
                for v in c.iter():
                    if _L(v.tag) == "value":
                        try:
                            return int(float((v.text or "0").strip()))
                        except ValueError:
                            return 0
        return 0

    def one(p):
        st = str(p["style"])
        x = ('<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" '
             'xmlns:ns="http://www.promostandards.org/WSDL/Inventory/2.0.0/" '
             'xmlns:shar="http://www.promostandards.org/WSDL/Inventory/2.0.0/SharedObjects/">'
             '<soapenv:Header/><soapenv:Body><ns:GetInventoryLevelsRequest>'
             f'<shar:wsVersion>2.0.0</shar:wsVersion><shar:id>{_esc(uid)}</shar:id><shar:password>{_esc(pw)}</shar:password>'
             f'<shar:productId>{_esc(p.get("vendor_style") or st)}</shar:productId>'
             '</ns:GetInventoryLevelsRequest></soapenv:Body></soapenv:Envelope>')
        root = _xml(_soap(url, x))
        if root is None:
            return st, None
        code2name = {str(c.get("code") or "").upper(): c["name"] for c in p.get("colors") or []}
        out = collections.defaultdict(dict)
        for pi in root.iter():
            if _L(pi.tag) != "PartInventory":
                continue
            col = code2name.get(_txt(pi, "partColor").upper())
            if not col:
                continue
            sz = norm_size(_txt(pi, "labelSize"))
            sz = {"XXL": "2XL", "XXXL": "3XL"}.get(sz, sz)
            locs = [c for c in pi.iter() if _L(c.tag) == "InventoryLocation"]
            tot = 0
            for loc in locs:
                lid = _txt(loc, "inventoryLocationId").upper() or "L7"
                q = max(0, num(loc, "inventoryLocationQuantity"))
                tot += q
                addw("lane7", st, col, sz, lid, q, LANE7_WH.get(lid))
            if not locs:
                tot = max(0, num(pi, "quantityAvailable"))
            out[col][sz] = out[col].get(sz, 0) + tot
        return st, out or None

    res = {st: d for st, d in _pool(one, mine) if d}
    log(f"  Lane Seven: {len(res)}/{len(mine)} styles")
    return res


def pcna_stock(products):
    """PCNA Inventory 2.0.0: quantity per part (colour). One-size items keyed by their one size."""
    uid, pw = os.environ.get("PCNA_ID", "").strip(), os.environ.get("PCNA_PASSWORD", "").strip()
    if not uid or not pw:
        log("::warning::PCNA secrets missing - no PCNA stock")
        return {}
    url = "https://psinventory200.pcna.online"
    ns = ('xmlns:ns="http://www.promostandards.org/WSDL/Inventory/2.0.0/" '
          'xmlns:shar="http://www.promostandards.org/WSDL/Inventory/2.0.0/SharedObjects/"')
    mine = [p for p in products if p.get("source") == "pcna"]
    ids = sorted({str(p.get("_pcnaId") or p["style"]) for p in mine})

    def one(pid):
        x = (f'<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" {ns}><soapenv:Header/>'
             f'<soapenv:Body><ns:GetInventoryLevelsRequest><shar:wsVersion>2.0.0</shar:wsVersion>'
             f'<shar:id>{_esc(uid)}</shar:id><shar:password>{_esc(pw)}</shar:password>'
             f'<shar:productId>{_esc(pid)}</shar:productId></ns:GetInventoryLevelsRequest></soapenv:Body></soapenv:Envelope>')
        root = _xml(_soap(url, x))
        parts = {}
        if root is not None:
            for v in root.iter():
                if _L(v.tag) != "PartInventory":
                    continue
                part = _txt(v, "partId")
                qa = [c for c in v if _L(c.tag) == "quantityAvailable"]
                try:
                    q = int(float(_txt(qa[0], "value"))) if qa else 0
                except ValueError:
                    q = 0
                parts[part.upper()] = (max(0, q), _txt(v, "partColor"))
        return pid, parts

    by_id = dict(_pool(one, ids))
    res = {}
    for p in mine:
        parts = by_id.get(str(p.get("_pcnaId") or p["style"])) or {}
        if not parts:
            continue
        key = (p.get("available_sizes") or ["Qty"])[0] or "Qty"
        cols = {}
        for c in p.get("colors") or []:
            hit = parts.get(str(c.get("sku") or "").upper())
            if hit is None:
                for q, pc in parts.values():
                    if norm(re.sub(r"\(.*\)", "", pc)) == norm(c["name"]):
                        hit = (q, pc); break
            if hit is not None:
                cols[c["name"]] = {key: hit[0]}
        if cols:
            res[str(p["style"])] = cols
    log(f"  PCNA: {len(ids)} products asked, {len(res)}/{len(mine)} styles with stock")
    return res


def main():
    doc = json.load(open(CATALOG, encoding="utf-8"))
    products = doc.get("products", doc) if isinstance(doc, dict) else doc
    OUT.mkdir(parents=True, exist_ok=True)
    meta = {"t": NOW, "styles": {}}
    for vend, fn in (("sanmar", sanmar_stock), ("ss", ss_stock), ("lane7", lane7_stock), ("pcna", pcna_stock),
                     ("ascolour", ascolour_stock)):
        try:
            data = fn(products)
        except Exception as e:
            log(f"::warning::{vend} stock failed: {e}")
            data = {}
        for st, cols in data.items():
            with open(OUT / (safe_key(st) + ".json"), "w") as f:
                doc = {"t": NOW, "v": vend, "c": {c: dict(s) for c, s in cols.items()}}
                w = WH.get((vend, str(st)))
                if w:
                    doc["w"] = {c: {z: dict(ws) for z, ws in sz.items()} for c, sz in w.items()}
                    doc["wh"] = {k: WHINFO[k] for k in {k for sz in w.values() for ws in sz.values() for k in ws}}
                json.dump(doc, f, separators=(",", ":"))
        meta["styles"][vend] = len(data)
    json.dump(meta, open(OUT / "_meta.json", "w"))
    log(f"stock: {meta}")


if __name__ == "__main__":
    main()

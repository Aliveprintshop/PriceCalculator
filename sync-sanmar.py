#!/usr/bin/env python3
"""
sync-sanmar.py — SanMar catalog sync for the live pricing calculator.

Pipeline:
  1. SFTP connect to ftp.sanmar.com:2200 (SFTP, not FTPS).
  2. Download SanMar_SDL_N.csv (main catalog with image URLs) and
     sanmar_sale_items.txt (optional; pipe-delimited; has active sale prices).
  3. Parse the CSV: rows are per-SKU (style + color + size). Group by style.
  4. Apply filters.json rules (category/brand/style/discontinued/price).
  5. Merge custom-products.xlsx (non-SanMar items) if present.
  6. Write products.json matching the schema the calculator expects.

Environment variables (required):
  SANMAR_FTP_USER      = your SanMar customer number
  SANMAR_FTP_PASSWORD  = FTP password (NOT your sanmar.com password — they are different)
  SANMAR_FTP_HOST      = ftp.sanmar.com     (optional; defaults to this)
  SANMAR_FTP_PORT      = 2200               (optional; defaults to 2200)

Local use:
  python sync-sanmar.py                    # full run
  python sync-sanmar.py --dry-run          # parse but don't write
  python sync-sanmar.py --local PATH       # skip SFTP, use a local CSV
  python sync-sanmar.py --limit 50         # only process first 50 styles (for testing)
"""

import argparse
import collections
import csv
import io
import json
import os
import re
import statistics
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

# Third-party deps (pinned in requirements.txt / GitHub Action)
import paramiko        # SFTP client
from openpyxl import load_workbook  # for custom-products.xlsx

# ---------------------------------------------------------------------------
# Config / constants
# ---------------------------------------------------------------------------
SANMAR_HOST_DEFAULT = "ftp.sanmar.com"
SANMAR_PORT_DEFAULT = 2200

SDL_FILENAMES = [
    # SanMar keeps the SDL file in the SanMarPDD folder. We try these paths
    # in order. Some accounts see it directly in the SFTP root.
    "SanMarPDD/SanMar_SDL_N.csv",
    "SanMar_SDL_N.csv",
    "SanMarPDD/Sanmar_SDL_N.csv",
    "Sanmar_SDL_N.csv",
]
SALE_ITEMS_FILENAMES = [
    "SanMarPDD/sanmar_sale_items.txt",
    "sanmar_sale_items.txt",
    "SanMarPDD/Sanmar_SaleItems.txt",
    "Sanmar_SaleItems.txt",
]

# Standard SanMar color hex codes. SanMar's feed gives color name but not hex;
# we lookup common names here. Anything not found falls back to #888888.
# You can extend this list over time.
COLOR_HEX = {
    "white":              "#FFFFFF",  "black":             "#000000",  "jet black":     "#0A0A0A",
    "navy":               "#1B2C55",  "true royal":        "#1F3FA3",  "royal":         "#1F3FA3",
    "red":                "#B21F2D",  "true red":          "#B21F2D",  "athletic red":  "#C41E3A",
    "kelly green":        "#008E5A",  "forest green":      "#2E5033",  "dark green":    "#2E5033",
    "yellow":             "#FFE535",  "gold":              "#D4A52B",  "athletic gold": "#D4A52B",
    "orange":             "#F36F21",  "safety orange":     "#F36F21",
    "purple":             "#603B8E",  "athletic purple":   "#603B8E",
    "pink":               "#ED6EA7",  "light pink":        "#FBC1D6",
    "charcoal":           "#3F4343",  "dark heather":      "#47484B",
    "athletic heather":   "#A8ABAE",  "ash":               "#D4D2D0",  "heather grey":  "#B7B5B3",
    "sport grey":         "#9EA5AE",  "grey":              "#8B8D8E",
    "brown":              "#5C3A2E",  "dark chocolate brown": "#3A2418",
    "sand":               "#D4C4A8",  "natural":           "#E8DDC1",  "khaki":         "#A68B60",
    "maroon":             "#66253F",  "cardinal":          "#8A1538",
    "light blue":         "#A7C7E7",  "carolina blue":     "#8DB4D4",  "sky":           "#8DB4D4",
    "teal":               "#1B6E7F",  "mint":              "#9FD8B8",
    "safety green":       "#DAEF1E",  "neon green":        "#A4F713",
    "safety yellow":      "#FFF33B",
    "heather navy":       "#2B3A57",  "heather red":       "#A83C48",
    "heather royal":      "#3E52A1",
    "coyote brown":       "#72604A",  "dark khaki":        "#6F5B3E",
    # === Expanded color mappings (added 2026-05-01) ===
    # Comfort Colors signature pigments
    "pepper": "#3F3F3D", "blue jean": "#5F7A99", "ivory": "#E8DDC1",
    "crimson": "#7B1F2C", "denim": "#4A6B8A", "true navy": "#1B2C55",
    "flo blue": "#5C7BA8", "blue spruce": "#2E4844", "light green": "#A8D5A8",
    "seafoam": "#9FD8B8", "watermelon": "#E5566D", "chambray": "#8FA6B8",
    "butter": "#F5E89A", "neon violet": "#9B5FCC", "yam": "#C75A2D",
    "neon pink": "#FF6FA0", "neon blue": "#3FA1E0",
    "amethyst": "#7A4D8C", "citrine": "#D9B440", "clay": "#B0664A",
    "fern": "#6B8E5C", "ocean": "#3F7AA8", "smoke": "#7A7A7A",
    "violet": "#7C5AA0", "orchid": "#C77FB8", "terracotta": "#B86A50",
    "topaz blue": "#5494B8", "dusk": "#7A8FA6", "rose quartz": "#D8A5B0",
    "espresso": "#3D2920", "hydrangea": "#7A8FBC", "peachy": "#F2B499",
    "chalky mint": "#9FD8B8", "moss": "#5C6B3A", "graphite": "#3F4042",
    "berry": "#7A2A4D",
    # Heathers
    "heather": "#A8ABAE", "dark heather grey": "#47484B",
    "heather charcoal": "#3F4343", "heather forest": "#3D5246",
    "heather kelly": "#1F8557", "heather maroon": "#5E3340",
    "heather purple": "#5A4078", "heather sapphire": "#2E548C",
    "heather slate": "#5C6770", "heather indigo": "#3D4A6B",
    "heather military green": "#5C6B4A", "graphite heather": "#5A5C5F",
    "olive heather": "#7A7B5C",
    # Brand-specific (Port Authority, Sport-Tek, OGIO, Richardson)
    "petrol": "#2E5566", "wasabe": "#A8B85A", "loden": "#4A5538",
    "dark loden": "#3A4329", "quarry": "#6F7378", "coffee": "#6F4E37",
    "cream": "#F2EBD8", "kelly": "#008E5A", "army olive": "#5B5C3D",
    "army green": "#4B5320", "olive": "#6B7240", "olive drab": "#5C5A3D",
    "lilac": "#C7B0D9", "smoke blue": "#6B859E", "smoke gray": "#7A7A7A",
    "smoke green": "#5C6B5A", "columbia blue": "#9BCBEB",
    "patina green": "#8AA89F", "patina": "#8AA89F",
    "amber gold": "#D4A52B", "vegas gold": "#C5A56F", "old gold": "#C9A227",
    "dark gold": "#B8860B", "buck": "#A89072", "biscuit": "#D9C8A8",
    "birch": "#E8DDC1", "tan": "#C8A878", "light tan": "#D8C5A0",
    "pale khaki": "#C2B591", "driftwood": "#9C8B73", "rhino": "#5C6065",
    "stone": "#8E8579", "stone gray": "#9A9690", "dark stone": "#6B6357",
    "dark olive": "#3D4029",
    # Greys
    "ice grey": "#C8CCD1", "ice gray": "#C8CCD1", "ash grey": "#D4D2D0",
    "light grey": "#B7BABE", "light gray": "#B7BABE",
    "medium grey": "#9A9DA0", "medium gray": "#9A9DA0",
    "dark grey": "#5C5E61", "dark gray": "#5C5E61",
    "gunmetal": "#4A4D52", "silver": "#C4C4C4", "aluminum": "#A8ABAE",
    "iron grey": "#5C5E61", "iron gray": "#5C5E61",
    "pewter": "#8B8E91", "steel": "#71797E", "slate": "#637480",
    "fog": "#C8CCD1", "graphite gray": "#5A5C5F", "graphite grey": "#5A5C5F",
    # Blues
    "blue steel": "#4A6580", "midnight": "#1A2138",
    "midnight navy": "#1A2138", "deep navy": "#1A2138",
    "atlantic": "#2B5C7A", "atlantic blue": "#2B5C7A", "lake": "#3F6B85",
    "tidewater": "#3F7A8A", "marine blue": "#1F4566",
    "neptune blue": "#3F708A", "true blue": "#2C5FA8",
    "tropic blue": "#1F8FBF", "aqua": "#5BC4D5", "aqua blue": "#5BC4D5",
    "turquoise": "#3FB8C2", "moonlight blue": "#4A6B8A",
    "ombre blue": "#3D6788", "cobalt blue": "#0B4D8C", "cobalt": "#0B4D8C",
    "horizon blue": "#7AA8C4", "patriot blue": "#1B355C",
    "carolina": "#8DB4D4", "mineral blue": "#4A6B8A",
    # Yellows / oranges / reds / pinks
    "lime": "#A4F713", "lime green": "#A4F713", "neon coral": "#FF6B5C",
    "coral": "#E6826F", "salmon": "#F0816B", "peach": "#F2B499",
    "apricot": "#F2A878", "rust": "#A04B2B", "burnt orange": "#9C3F1A",
    "dark orange": "#D45A1F", "hot pink": "#E6428A",
    "raspberry": "#A82E5C", "wine": "#5E2438", "burgundy": "#5E1F2D",
    "burnt red": "#9C3A2E", "red rock": "#A04330",
    "lemon": "#F5E040", "amber": "#D49A1F", "candy yellow": "#F2D43F",
    "mineral red": "#9C3A48",
    # Browns / earth
    "chocolate chip": "#4A3528", "chocolate": "#3D2A1C",
    "mocha": "#6B4A33", "caramel": "#9C6B3F",
    "saddle": "#8B5A2B", "saddle brown": "#8B5A2B",
    "rich brown": "#5C3A2E", "grey brown": "#7A6657",
    "mink beige": "#A89378",
    # Greens
    "patriot green": "#1A4D2E", "deep green": "#1A3D2A",
    "hunter": "#2A4F3A", "hunter green": "#2A4F3A",
    "evergreen": "#1F3A2C", "sage": "#9CAA8B", "sage green": "#9CAA8B",
    "neon kelly": "#1FA864", "mineral teal": "#3F6E70",
    # Whites / off-whites
    "antique white": "#F0E8D6", "off white": "#F2EDE0",
    "ecru": "#D9CDB6", "vintage white": "#F0EBD8", "snow": "#F8F8F8",
    "garment dyed": "#D9CDB6",
    # Vintage / mineral / camo brand fallbacks
    "vintage red": "#9C3340", "vintage navy": "#2A3A55",
    "vintage black": "#2A2A2A",
    "mossy oak": "#5C5E3F", "realtree": "#5A5238",
    "kryptek": "#5A5538", "multicam": "#7B6E50",
}

# Screen-print pricing matrix (per location, per color count, per qty break).
# Copied from the POC so the JSON can be published with default pricing embedded.
# You can override these in filters.json later if you want per-customer pricing.
SP_BREAKS = [24, 36, 50, 72, 144, 300, 500, 1000, 2500, 5000]
FRONT_SP = {
    24: {1: 2.85, 2: 3.75, 3: 4.50, 4: 5.25, 5: 6.00, 6: 6.75, 7: 7.50, 8: 8.25},
    36: {1: 2.40, 2: 3.15, 3: 3.85, 4: 4.55, 5: 5.20, 6: 5.85, 7: 6.50, 8: 7.15},
    50: {1: 2.10, 2: 2.75, 3: 3.40, 4: 4.00, 5: 4.55, 6: 5.10, 7: 5.65, 8: 6.20},
    72: {1: 1.85, 2: 2.45, 3: 3.00, 4: 3.50, 5: 4.00, 6: 4.50, 7: 5.00, 8: 5.50},
    144: {1: 1.55, 2: 2.00, 3: 2.45, 4: 2.90, 5: 3.30, 6: 3.70, 7: 4.10, 8: 4.50},
    300: {1: 1.30, 2: 1.70, 3: 2.05, 4: 2.40, 5: 2.75, 6: 3.05, 7: 3.35, 8: 3.65},
    500: {1: 1.15, 2: 1.50, 3: 1.80, 4: 2.10, 5: 2.40, 6: 2.65, 7: 2.90, 8: 3.15},
    1000: {1: 1.00, 2: 1.30, 3: 1.55, 4: 1.80, 5: 2.05, 6: 2.30, 7: 2.55, 8: 2.80},
    2500: {1: 0.90, 2: 1.15, 3: 1.40, 4: 1.60, 5: 1.85, 6: 2.05, 7: 2.25, 8: 2.45},
    5000: {1: 0.80, 2: 1.05, 3: 1.25, 4: 1.45, 5: 1.65, 6: 1.85, 7: 2.05, 8: 2.25},
}
SLEEVE_SP_ADDER = 1.50  # flat per-piece surcharge for sleeve location (screen print)
HT_BREAKS = [[10, 12.75], [20, 8.00], [50, 5.41], [100, 4.95], [200, 4.33],
             [300, 4.15], [500, 4.11], [1000, 4.08], [2500, 4.03], [5000, 4.00]]
HT_SLEEVE = 3.00
EM_BREAKS = [[12, 8.50], [24, 7.00], [50, 6.00], [100, 5.25], [200, 4.75], [500, 4.25]]

TURNAROUND = {
    "std":   {"days": 10, "surcharge_pct": 0},
    "rush":  {"days": 7,  "surcharge_pct": 15},
    "super": {"days": 5,  "surcharge_pct": 25},
}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def log(msg):
    print(f"[sync-sanmar] {msg}", flush=True)


def size_sort_key(s):
    """Return a comparable key so sizes sort like a sane human expects."""
    order = ["XS", "S", "M", "L", "XL", "2XL", "3XL", "4XL", "5XL", "6XL", "7XL",
             "XXL", "XXXL", "XXXXL"]
    s = s.strip().upper()
    if s in order:
        return (0, order.index(s))
    # youth sizes: YXS, YS, YM, YL, YXL
    if s.startswith("Y"):
        return (1, order.index(s[1:]) if s[1:] in order else 99)
    # numeric (like "4", "6", "8" for youth) or anything else — push to end
    return (2, s)


def guess_hex(color_name):
    """Best-effort hex lookup. Always returns a 7-char hex string."""
    key = (color_name or "").strip().lower()
    if key in COLOR_HEX:
        return COLOR_HEX[key]
    # Try the last word (e.g. "Heather Royal" -> "royal")
    parts = key.split()
    if parts and parts[-1] in COLOR_HEX:
        return COLOR_HEX[parts[-1]]
    return "#888888"


def normalize_size(s):
    """SanMar uses 'XX-Large', 'X-Small' etc. in some rows. Normalize to 'XL', 'XS'."""
    if not s:
        return ""
    s = s.strip().upper()
    mapping = {
        "X-SMALL": "XS", "SMALL": "S", "MEDIUM": "M", "LARGE": "L",
        "X-LARGE": "XL", "XX-LARGE": "2XL", "XXX-LARGE": "3XL",
        "XXXX-LARGE": "4XL", "XXXXX-LARGE": "5XL",
    }
    return mapping.get(s, s)


def parse_float(x):
    if x is None or x == "":
        return None
    try:
        return float(str(x).replace("$", "").replace(",", "").strip())
    except (ValueError, TypeError):
        return None


# ---------------------------------------------------------------------------
# SFTP download
# ---------------------------------------------------------------------------
def download_sanmar_files(out_dir: Path):
    """SFTP in, download SDL + sale items. Returns (sdl_path, sale_path or None)."""
    user = os.environ.get("SANMAR_FTP_USER")
    pw = os.environ.get("SANMAR_FTP_PASSWORD")
    host = os.environ.get("SANMAR_FTP_HOST", SANMAR_HOST_DEFAULT)
    port = int(os.environ.get("SANMAR_FTP_PORT", SANMAR_PORT_DEFAULT))

    if not user or not pw:
        raise RuntimeError(
            "Missing SANMAR_FTP_USER / SANMAR_FTP_PASSWORD env vars. "
            "In GitHub Actions these come from repo Secrets."
        )

    log(f"Connecting to {host}:{port} as {user}…")
    transport = paramiko.Transport((host, port))
    # SanMar uses password auth; disable the GSS/kerberos probes that sometimes hang
    transport.connect(username=user, password=pw)
    sftp = paramiko.SFTPClient.from_transport(transport)

    def try_download(remote_candidates, local_name):
        """Try each candidate path; return local path on first success, or None."""
        for remote in remote_candidates:
            try:
                local_path = out_dir / local_name
                sftp.get(remote, str(local_path))
                log(f"  downloaded: {remote}  →  {local_path}")
                return local_path
            except FileNotFoundError:
                continue
            except IOError as e:
                # paramiko raises IOError for missing files on some servers
                if "No such file" in str(e) or "not found" in str(e).lower():
                    continue
                raise
        return None

    sdl_path = try_download(SDL_FILENAMES, "SanMar_SDL_N.csv")
    if not sdl_path:
        # List root so the user can see what's actually there
        log("Could not find SDL file at any expected path. Root directory listing:")
        for f in sftp.listdir("."):
            log(f"    {f}")
        try:
            for f in sftp.listdir("SanMarPDD"):
                log(f"    SanMarPDD/{f}")
        except IOError:
            pass
        raise RuntimeError("SDL file not found — see listing above")

    sale_path = try_download(SALE_ITEMS_FILENAMES, "sanmar_sale_items.txt")
    if not sale_path:
        log("  (sale-items file not found — continuing without sale prices)")

    sftp.close()
    transport.close()
    return sdl_path, sale_path


# ---------------------------------------------------------------------------
# CSV parsing
# ---------------------------------------------------------------------------
def parse_sale_items(sale_path: Path):
    """Parse sanmar_sale_items.txt (pipe-delimited) into a dict keyed by
    unique_key (INVENTORY_KEY + SIZE_INDEX)."""
    if not sale_path or not sale_path.exists():
        return {}
    sales = {}
    with open(sale_path, encoding="latin-1") as f:
        reader = csv.reader(f, delimiter="|", quotechar='"')
        header = next(reader, None)
        if not header:
            return {}
        # Column layout per the SanMar FTP Integration Guide v23.4:
        # 1 INVENTORY_KEY, 2 CATALOG_NO, 3 MILL, 4 MILL_STYLE_NO, 5 COLORCAT,
        # 6 COLOR, 7 SIZE, 8 DESCRIPTION, 9 EXT_DESC, 10 EA_SALE_PRICE,
        # 11 DZ_SALE_PRICE, 12 DZ_QTY, 13 CASE_SALE_PRICE, 14 CASE_QTY,
        # 15 CATALOG_PAGE, 16 PIECE_WEIGHT, 17 SIZE_TYPE, 18 SIZE_INDEX,
        # 19 STEVES_GROUP, 20 GTIN, 21 SALE_START_DATE, 22 SALE_END_DATE
        for row in reader:
            if len(row) < 22:
                continue
            inv_key = row[0].strip()
            size_idx = row[17].strip()
            unique_key = f"{inv_key}{size_idx}"
            sales[unique_key] = {
                "ea_sale_price": parse_float(row[9]),
                "case_sale_price": parse_float(row[12]),
                "sale_start_date": row[20].strip() or None,
                "sale_end_date": row[21].strip() or None,
            }
    log(f"  loaded {len(sales)} sale entries")
    return sales


def parse_sdl(sdl_path: Path, sales_by_key: dict, limit=None):
    """Parse SanMar_SDL_N.csv. Rows are keyed by UNIQUE_KEY (one per color+size).
    Group rows by style; within each style, group by color to collect
    per-color image URLs, sizes, and size upcharges."""
    styles = {}  # style_no -> product dict being built

    log(f"Reading {sdl_path}…")
    # SanMar's CSVs are quote-encapsulated, comma-delimited, latin-1 encoded
    with open(sdl_path, encoding="latin-1", newline="") as f:
        reader = csv.DictReader(f)
        # Normalize header keys: strip whitespace & uppercase. Field names from
        # the guide include e.g. STYLE# (with hash), BACK_MODEL _IMAGE_URL
        # (stray space), etc. We remap them.
        def norm(k):
            return re.sub(r"\s+", "", (k or "").upper()).rstrip("#")
        reader.fieldnames = [norm(h) for h in (reader.fieldnames or [])]

        row_count = 0
        for row in reader:
            row_count += 1
            row = {norm(k): (v.strip() if isinstance(v, str) else v) for k, v in row.items()}

            style = row.get("STYLE") or row.get("MILL_STYLE_NO")
            if not style:
                continue
            style = style.strip()

            color_name = row.get("COLOR_NAME", "").strip()
            if not color_name:
                continue

            size = normalize_size(row.get("SIZE", ""))

            case_price = parse_float(row.get("CASE_PRICE"))
            piece_price = parse_float(row.get("PIECE_PRICE"))
            msrp = parse_float(row.get("MSRP"))
            weight = parse_float(row.get("PIECE_WEIGHT"))

            # CATEGORY_NAME in SDL_N may contain semicolons separating main+sub
            cat_raw = row.get("CATEGORY_NAME", "")
            subcat = row.get("SUBCATEGORY_NAME", "")
            if ";" in cat_raw and not subcat:
                parts = [p.strip() for p in cat_raw.split(";") if p.strip()]
                category = parts[0] if parts else ""
                subcategory = "; ".join(parts[1:]) if len(parts) > 1 else ""
            else:
                category = cat_raw
                subcategory = subcat

            inv_key = row.get("INVENTORY_KEY", "").strip()
            size_idx = row.get("SIZE_INDEX", "").strip()
            unique_key = f"{inv_key}{size_idx}"
            sale = sales_by_key.get(unique_key, {})

            # Create or fetch the style entry
            if style not in styles:
                if limit is not None and len(styles) >= limit:
                    continue  # stop adding new styles once we hit the limit
                styles[style] = {
                    "style": style,
                    "name": row.get("PRODUCT_TITLE", "").strip(),
                    "brand": row.get("MILL", "").strip(),
                    "category": category,
                    "subcategory": subcategory,
                    "description": row.get("PRODUCT_DESCRIPTION", "").strip(),
                    "size_chart": row.get("PRODUCT_MEASUREMENT", "").strip() or None,
                    "spec_sheet": row.get("SPEC_SHEET", "").strip() or None,
                    "decoration_spec_sheet": row.get("DECORATION_SPEC_SHEET", "").strip() or None,
                    "case_price": case_price,
                    "case_sale_price": None,
                    "sale_start_date": None,
                    "sale_end_date": None,
                    "msrp": msrp,
                    "piece_weight_lbs": weight,
                    "product_status": row.get("PRODUCT_STATUS", "").strip(),
                    "discontinued": (row.get("PRODUCT_STATUS", "").strip().lower() == "discontinued"),
                    "available_sizes": set(),
                    "size_upcharges": {},   # size -> upcharge vs. base case_price
                    "_base_case_price": case_price,  # reference for upcharge math
                    "_colors_by_name": {},
                }

            entry = styles[style]

            # Track smallest case_price as the "base" and anything above as an upcharge
            if case_price is not None:
                if entry["_base_case_price"] is None or case_price < entry["_base_case_price"]:
                    entry["_base_case_price"] = case_price
                    # If we just found a cheaper base, recompute existing upcharges
                    new_upcharges = {}
                    for s, up_cp in entry.get("_case_price_per_size", {}).items():
                        delta = round(up_cp - case_price, 2)
                        if delta > 0:
                            new_upcharges[s] = delta
                    entry["size_upcharges"] = new_upcharges
                entry.setdefault("_case_price_per_size", {})
                entry["_case_price_per_size"][size] = case_price
                delta = round(case_price - entry["_base_case_price"], 2)
                if delta > 0:
                    entry["size_upcharges"][size] = delta

            # Case sale price: take the lowest sale price across sizes for this style
            case_sale = sale.get("case_sale_price")
            if case_sale is not None:
                if entry["case_sale_price"] is None or case_sale < entry["case_sale_price"]:
                    entry["case_sale_price"] = case_sale
                    entry["sale_start_date"] = sale.get("sale_start_date")
                    entry["sale_end_date"] = sale.get("sale_end_date")

            if size:
                entry["available_sizes"].add(size)

            # Color
            if color_name not in entry["_colors_by_name"]:
                entry["_colors_by_name"][color_name] = {
                    "name": color_name,
                    # SanMar's inventory key for this style+colour: joins the hourly
                    # stock file (sanmar_dip.txt) to this colour (stock_build.py).
                    "ikey": inv_key or None,
                    "code": row.get("SANMAR_MAINFRAME_COLOR", "").strip()
                            or row.get("COLORCAT", "").strip()
                            or color_name[:4].upper(),
                    "hex": guess_hex(color_name),
                    "pms": row.get("PMS_COLOR", "").strip() or None,
                    "images": {
                        "front_model": row.get("FRONT_MODEL_IMAGE_URL", "").strip() or None,
                        "back_model": row.get("BACK_MODEL_IMAGE_URL", "").strip() or None,
                        "front_flat": row.get("FRONT_FLAT_IMAGE_URL", "").strip() or None,
                        "back_flat": row.get("BACK_FLAT_IMAGE_URL", "").strip() or None,
                        "side_model": None,  # SDL_N doesn't provide this; leave null
                    },
                }

    log(f"  parsed {row_count} SKU rows → {len(styles)} styles")
    return styles


def finalize_styles(styles):
    """Convert the in-progress dicts to the final products.json schema."""
    products = []
    for style, entry in styles.items():
        # Promote base case price (the cheapest across sizes) to case_price
        entry["case_price"] = entry["_base_case_price"]

        # Sort sizes in a sensible order
        sizes = sorted(entry["available_sizes"], key=size_sort_key)

        colors = list(entry["_colors_by_name"].values())

        product = {
            "style": entry["style"],
            "name": entry["name"],
            "brand": entry["brand"],
            "category": entry["category"],
            "subcategory": entry["subcategory"],
            "description": entry["description"],
            "case_price": entry["case_price"],
            "case_sale_price": entry["case_sale_price"],
            "sale_start_date": entry["sale_start_date"],
            "sale_end_date": entry["sale_end_date"],
            "msrp": entry["msrp"],
            "piece_weight_lbs": entry["piece_weight_lbs"],
            "product_status": entry["product_status"],
            "discontinued": entry["discontinued"],
            "available_sizes": sizes,
            "size_upcharges": entry["size_upcharges"],
            "colors": colors,
            "source": "sanmar",
        }
        # Size chart / spec sheet links (only when SanMar supplies them, so
        # products.json does not grow nulls for the other ~thousands of rows).
        for k in ("size_chart", "spec_sheet", "decoration_spec_sheet"):
            if entry.get(k):
                product[k] = entry[k]
        products.append(product)

    # Sort alphabetically by style so diffs in git are readable
    products.sort(key=lambda p: p["style"])
    return products


# ---------------------------------------------------------------------------
# Prefer true flat lays over SanMar's "form" shots
# ---------------------------------------------------------------------------
# SanMar publishes two stills per colourway:
#
#   STYLE_colour_flat_front.jpg   true flat lay, square to camera
#   STYLE_colour_form_front.jpg   ghost-mannequin "form" shot, 3/4 angle
#
# FRONT_FLAT_IMAGE_URL is supposed to be the first one. For a few hundred
# styles -- Sport-Tek most of all -- SanMar puts the *form* file in that
# column instead. Those photos are angled AND sit off-centre in the frame, so
# the garment leans, the crop box is loose, and the upload target and artwork
# preview land off to one side.
#
# The true flat usually exists anyway, at the same path with form -> flat.
# This probes for it and swaps when it is really there. A missing image
# answers 302 and redirects to a small HTML error page, so check the SIZE,
# not just the status code.
#
# ALL OR NOTHING PER STYLE+VIEW. crops.json holds ONE crop box per style per
# view. Swapping only some colours of a style would leave the others cropped
# to a box measured from a differently-framed photo. If any colour lacks a
# flat, the whole style+view keeps its form shots and stays self-consistent.
#
# Network failure is not fatal: anything that cannot be confirmed keeps the
# form image, which is exactly what the catalog ships today.
# ---------------------------------------------------------------------------
FLAT_MIN_BYTES = 20000          # a real 1200x1800 still is ~100-400 KB
FLAT_PROBE_WORKERS = 24
FLAT_PROBE_TIMEOUT = 20


def _flat_sibling(url):
    """The flat-lay URL for a form URL, or None if it is not a form URL."""
    if "_form_front" in url:
        return url.replace("_form_front", "_flat_front")
    if "_form_back" in url:
        return url.replace("_form_back", "_flat_back")
    return None


def prefer_flat_images(products):
    import concurrent.futures
    import urllib.request

    groups = {}                 # (style, view) -> {form_url, ...}
    for p in products:
        for c in p.get("colors") or []:
            imgs = c.get("images") or {}
            for key, view in (("front_flat", "f"), ("back_flat", "b")):
                url = imgs.get(key) or ""
                if _flat_sibling(url):
                    groups.setdefault((p["style"], view), set()).add(url)

    if not groups:
        log("  no 'form' images in the catalog -- nothing to upgrade")
        return products

    todo = sorted({u for urls in groups.values() for u in urls})
    log(f"  {len(todo)} form images across {len(groups)} style+view groups "
        f"-- probing for flat lays")

    def has_flat(url):
        target = _flat_sibling(url)
        req = urllib.request.Request(target, method="HEAD")
        try:
            with urllib.request.urlopen(req, timeout=FLAT_PROBE_TIMEOUT) as r:
                size = int(r.headers.get("Content-Length") or 0)
                return url, r.status == 200 and size >= FLAT_MIN_BYTES
        except Exception:
            return url, False

    found = {}
    with concurrent.futures.ThreadPoolExecutor(FLAT_PROBE_WORKERS) as pool:
        for url, ok in pool.map(has_flat, todo):
            found[url] = ok

    upgrade = {k for k, urls in groups.items() if all(found.get(u) for u in urls)}
    swapped = 0
    for p in products:
        for view, key in (("f", "front_flat"), ("b", "back_flat")):
            if (p["style"], view) not in upgrade:
                continue
            for c in p.get("colors") or []:
                imgs = c.get("images") or {}
                target = _flat_sibling(imgs.get(key) or "")
                if target:
                    imgs[key] = target
                    swapped += 1

    kept = len(groups) - len(upgrade)
    log(f"  upgraded {len(upgrade)} style+view groups to flat lays "
        f"({swapped} images); {kept} kept their form shots (no flat published)")
    log("  NOTE: crops.json must be regenerated for the upgraded styles")
    return products


# ---------------------------------------------------------------------------
# Per-style fix: SanMar's "front flat" column holds a non-front view
# ---------------------------------------------------------------------------
# For some colourways SanMar puts the cap's UNDERSIDE (or inside / side shot)
# in FRONT_FLAT_IMAGE_URL, e.g. C819 Realtree Edge ships
# ..._flat_underside.jpg there, while the real front is in FRONT_MODEL_IMAGE_URL
# as ..._flat_front.jpg. Styles listed in filters.json "fix_front_image_styles"
# get front_flat swapped to that front shot -- but only for colours where the
# current front_flat is clearly a non-front view AND the front_model URL is
# clearly a flat-front file. Everything else is left exactly as SanMar sent it.
# Opt-in by style so crops.json stays valid (check the new photo fits the box).
# ---------------------------------------------------------------------------
_WRONG_FRONT_VIEW = ("_underside", "_inside", "_interior", "_side.")


def fix_front_images(products, styles):
    wanted = {str(s).strip().upper() for s in (styles or [])}
    if not wanted:
        return products
    fixed = 0
    for p in products:
        if str(p.get("style", "")).strip().upper() not in wanted:
            continue
        for c in p.get("colors") or []:
            imgs = c.get("images") or {}
            cur = (imgs.get("front_flat") or "").lower()
            alt = imgs.get("front_model") or ""
            if (any(t in cur for t in _WRONG_FRONT_VIEW)
                    and alt.lower().endswith("_flat_front.jpg")):
                imgs["front_flat"] = alt
                fixed += 1
    log(f"  fixed {fixed} wrong-view front images for styles {sorted(wanted)}")
    return products


# ---------------------------------------------------------------------------
# Hats: show a straight-on front (and a back) wherever SanMar publishes one
# ---------------------------------------------------------------------------
# For caps SanMar's FRONT columns usually hold an ANGLED shot: "_hat_left",
# "_flat_right", and even "_flat_front" is a 3/4 view for most caps (checked
# by eye, Dec 2026). NE501 shipped with no front_flat at all, so the page fell
# back to the uncropped "_hat_left" model shot. The square-on photo usually
# exists at the same path under another view name:
#
#   _hat_straight / _flat_straight   always square-on
#   _full_front / _hat_front         square-on (Port Authority, Richardson...)
#
# For every cap colour whose front is not already one of those, probe them in
# that order (in the colour's own file-name casing) and move the first that
# really exists into front_flat. Colours with no back get _hat_back /
# _flat_back the same way. apply_color_crops then measures the new photos
# (they are tall 1200x1800 frames with the cap at the top, so the crop matters).
# Network failure is not fatal: unconfirmed photos stay as they are.
# ---------------------------------------------------------------------------
HAT_FRONT_OK = re.compile(r"_(?:hat|flat|full)_straight\.jpg$|_full_front\.jpg$|_hat_front\.jpg$", re.I)
HAT_FRONT_TRY = ("hat_straight", "flat_straight", "full_front", "hat_front")
HAT_BACK_TRY = ("hat_back", "flat_back")


def _view_variants(url, view):
    """Same file with a different two-word view suffix, in the source casing."""
    m = re.search(r"_([A-Za-z]+)_([A-Za-z0-9]+)\.jpg$", url or "")
    if not m:
        return []
    pre = url[:m.start()]
    a, b = view.split("_")
    out = []
    if m.group(1).isupper():
        out.append(f"{pre}_{a.upper()}_{b.upper()}.jpg")
    if m.group(1)[:1].isupper():
        out.append(f"{pre}_{a.title()}_{b.title()}.jpg")
    out.append(f"{pre}_{a}_{b}.jpg")
    return list(dict.fromkeys(out))


def is_cap(p):
    return str(p.get("category", "")).strip().lower() in ("caps", "headwear", "hats")


def prefer_front_on_hat_images(products):
    import concurrent.futures
    import urllib.request

    jobs = []   # (colour images dict, key to set, [candidate urls])
    for p in products:
        if not is_cap(p):
            continue
        for c in p.get("colors") or []:
            imgs = c.setdefault("images", {})
            fr = imgs.get("front_flat") or imgs.get("front_model") or ""
            if "sanmar.com" not in fr:
                continue
            srcs = [u for u in (fr, imgs.get("front_model"), imgs.get("back_flat"),
                                imgs.get("back_model")) if u]
            if not HAT_FRONT_OK.search(fr):
                cands = [v for view in HAT_FRONT_TRY for u in srcs for v in _view_variants(u, view)]
                jobs.append((imgs, "front_flat", list(dict.fromkeys(cands))))
            if not (imgs.get("back_flat") or imgs.get("back_model")):
                cands = [v for view in HAT_BACK_TRY for u in srcs for v in _view_variants(u, view)]
                jobs.append((imgs, "back_flat", list(dict.fromkeys(cands))))
    if not jobs:
        return products

    todo = sorted({u for _, _, cands in jobs for u in cands})
    log(f"  hats: {len(jobs)} cap photos to improve, probing {len(todo)} candidate files")

    def exists(url):
        req = urllib.request.Request(url, method="HEAD")
        try:
            with urllib.request.urlopen(req, timeout=FLAT_PROBE_TIMEOUT) as r:
                size = int(r.headers.get("Content-Length") or 0)
                return url, r.status == 200 and size >= FLAT_MIN_BYTES
        except Exception:
            return url, False

    found = {}
    with concurrent.futures.ThreadPoolExecutor(FLAT_PROBE_WORKERS) as pool:
        for url, ok in pool.map(exists, todo):
            found[url] = ok

    fronts = backs = 0
    for imgs, key, cands in jobs:
        hit = next((u for u in cands if found.get(u)), None)
        if hit:
            imgs[key] = hit
            if key == "front_flat":
                fronts += 1
            else:
                backs += 1
    log(f"  hats: {fronts} fronts switched to a straight-on photo, {backs} backs added")
    return products


def apply_front_overrides(products, overrides):
    """filters.json "front_image_overrides": {"STYLE|Colour name": url}.
    Hand-made, correctly framed photos (hosted in media/fixed/) for colours
    where SanMar has no usable front shot in the right shape."""
    if not overrides:
        return products
    want = {str(k).strip().upper(): v for k, v in overrides.items()
            if not str(k).startswith("_")}
    done = 0
    for p in products:
        for c in p.get("colors") or []:
            key = (str(p.get("style", "")).strip() + "|" + str(c.get("name", "")).strip()).upper()
            if key in want:
                c.setdefault("images", {})["front_flat"] = want[key]
                done += 1
    log(f"  applied {done} front image overrides")
    return products


# ---------------------------------------------------------------------------
# Per-colour photo crops
# ---------------------------------------------------------------------------
# SanMar's flat photos differ in size and framing from one colour to the next
# (e.g. 1200x1245, 1200x1343 and 1200x1800 inside one style), so a single crop
# box per style stretched or cut off the other colours. crops-c.json holds one
# measured box per colour photo: {"STYLE|Colour|f": [url, [x0,y0,x1,y1,w/h]]}
# (per-mille ints; f = front_flat, b = back_flat). Boxes are only applied when
# the recorded url still matches, and photos with no box are shown whole.
# Missing ones are measured here (capped per run) when Pillow + numpy exist.
CROP_SIDES = (("f", "front_flat"), ("b", "back_flat"))

# SanMar centres the product in the frame. Measured across the 40,429 crop
# boxes that sibling colours agree on, 99.9% of them sit within 0.042 of the
# frame's horizontal centre and none exceeds 0.065. A box further out than
# this is either a failed measurement or a product that genuinely sits off
# centre (a shoulder bag, a holdall), which is why it is only ever used to
# break a tie, never on its own.
CROP_CENTRED_MAX = 0.042

def _runs(mask, gap):
    idx = [i for i, v in enumerate(mask) if v]
    if not idx:
        return None
    best, s, p = None, idx[0], idx[0]
    for i in idx[1:]:
        if i - p > gap:
            if best is None or p - s > best[1] - best[0]:
                best = (s, p)
            s = i
        p = i
    if best is None or p - s > best[1] - best[0]:
        best = (s, p)
    return best

def measure_crop(url):
    """Box around the product in a white-background photo, or None."""
    import io, urllib.request
    import numpy as np
    from PIL import Image
    raw = urllib.request.urlopen(url, timeout=30).read()
    im = Image.open(io.BytesIO(raw))
    W, H = im.size
    im.draft("L", (W // 3, H // 3))
    g = np.asarray(im.convert("L")).astype(int)
    h, w = g.shape
    bg = np.median(np.concatenate([g[0, :], g[-1, :], g[:, 0], g[:, -1]]))
    m = (g < 238) | (abs(g - bg) > 14)
    r = _runs(m.sum(axis=1) >= max(2, 0.008 * w), int(0.03 * h))
    if not r:
        return None
    y0, y1 = r
    c = _runs(m[y0:y1 + 1].sum(axis=0) >= max(2, 0.004 * (y1 - y0 + 1)), int(0.03 * w))
    if not c:
        return None
    x0, x1 = c
    box = [x0 / w, y0 / h, (x1 + 1) / w, (y1 + 1) / h]
    bw, bh, pad = box[2] - box[0], box[3] - box[1], 0.03
    box = [max(0, box[0] - pad * bw), max(0, box[1] - pad * bh), min(1, box[2] + pad * bw), min(1, box[3] + pad * bh)]
    return [round(v * 1000) for v in box] + [round(W / H * 1000)]

def is_bag(p):
    return str(p.get("category", "")).strip().lower().startswith("bag")


def measure_crop_full(url):
    """Box around EVERYTHING that is not background, for bags.

    measure_crop keeps the largest connected run of rows/columns, which cuts
    off thin or pale handles, straps and drawstrings that leave a gap in the
    row counts (BG85 drawstrings, BG917 shoulder strap). Bags are shot alone on
    white, so the full extent of non-white pixels is the product.
    Audit 22 Nov 2026 (tools/bag_crop_audit.py): agrees with the old boxes to
    within 1.5% on 99% of bag views and fixes the rest."""
    import io, urllib.request
    import numpy as np
    from PIL import Image
    raw = urllib.request.urlopen(url, timeout=30).read()
    im = Image.open(io.BytesIO(raw))
    W, H = im.size
    im.draft("L", (W // 3, H // 3))
    g = np.asarray(im.convert("L")).astype(int)
    h, w = g.shape
    bg = np.median(np.concatenate([g[0, :], g[-1, :], g[:, 0], g[:, -1]]))
    m = (g < 246) | (abs(g - bg) > 9)
    rows = np.where(m.sum(axis=1) >= max(2, int(0.002 * w)))[0]
    cols = np.where(m.sum(axis=0) >= max(2, int(0.002 * h)))[0]
    if not len(rows) or not len(cols):
        return None
    box = [cols[0] / w, rows[0] / h, (cols[-1] + 1) / w, (rows[-1] + 1) / h]
    bw, bh, pad = box[2] - box[0], box[3] - box[1], 0.03
    box = [max(0, box[0] - pad * bw), max(0, box[1] - pad * bh), min(1, box[2] + pad * bw), min(1, box[3] + pad * bh)]
    return [round(v * 1000) for v in box] + [round(W / H * 1000)]


def reconcile_crops(products):
    """Replace a colour's crop box with its siblings' when it disagrees.

    measure_crop finds the garment by contrast against SanMar's white
    background. A white or very pale garment leaves almost nothing to find, so
    the box collapses onto whatever does register - a sleeve shadow, a seam, a
    neck label - and the page then shows a sleeve instead of a shirt. Every
    colour of a style is photographed identically, so the other colours are the
    ground truth.

    Only boxes measured from photos of the SAME shape are compared: SanMar
    ships different photo aspect ratios inside one style, and a normalised box
    legitimately differs between them. Three same-shape colours are required
    before anything is overruled, so a style cannot be "corrected" by one or
    two equally bad measurements.
    """
    fixed = 0
    for prod in products:
        if is_bag(prod):
            continue  # bags are measured whole (measure_crop_full); siblings differ in shape
        for side, _img in CROP_SIDES:
            groups = collections.defaultdict(list)
            for c in prod.get("colors") or []:
                b = (c.get("crop") or {}).get(side)
                if b and len(b) == 5 and b[2] > b[0] and b[3] > b[1]:
                    groups[b[4]].append(c)
            for _ar, members in groups.items():
                if len(members) == 2:
                    # No majority is possible with two colours, and the
                    # compression shirts ship exactly two: Black, which
                    # measures correctly, and White, which does not. Use
                    # centredness to break the tie. If both are off centre the
                    # product itself is off centre (bags), so leave them be.
                    off = [abs((c["crop"][side][0] + c["crop"][side][2]) / 2000.0 - 0.5)
                           for c in members]
                    centred = [i for i, o in enumerate(off) if o <= CROP_CENTRED_MAX]
                    askew = [i for i, o in enumerate(off) if o > CROP_CENTRED_MAX]
                    if len(centred) == 1 and len(askew) == 1:
                        good = members[centred[0]]["crop"][side]
                        aspect = members[askew[0]]["crop"][side][4]
                        members[askew[0]]["crop"][side] = list(good[:4]) + [aspect]
                        fixed += 1
                    continue
                if len(members) < 3:
                    continue
                boxes = [c["crop"][side] for c in members]
                med = [statistics.median([b[i] for b in boxes]) for i in range(4)]
                area_m = (med[2] - med[0]) * (med[3] - med[1])
                if area_m <= 0:
                    continue
                for c in members:
                    b = c["crop"][side]
                    inter = (max(0, min(b[2], med[2]) - max(b[0], med[0])) *
                             max(0, min(b[3], med[3]) - max(b[1], med[1])))
                    # how much of the agreed garment box this crop still shows,
                    # and whether it has ballooned well past it
                    covered = inter / area_m
                    area = ((b[2] - b[0]) * (b[3] - b[1])) / area_m
                    if covered < 0.92 or area > 2.5:
                        c["crop"][side] = [int(round(v)) for v in med] + [b[4]]
                        fixed += 1
    log(f"  crop reconcile: {fixed} box(es) replaced from sibling colours")
    return products


def apply_color_crops(products, path="crops-c.json", max_new=4000):
    try:
        data = json.load(open(path, encoding="utf-8")) if Path(path).exists() else {}
    except Exception as e:
        log(f"  crops-c.json unreadable ({e}); measuring from scratch")
        data = {}
    todo, bag_todo = [], []
    for p in products:
        bag = is_bag(p)
        for c in p.get("colors") or []:
            for side, key in CROP_SIDES:
                u = (c.get("images") or {}).get(key)
                k = f"{str(p.get('style','')).strip().upper()}|{c.get('name','')}|{side}"
                if not u:
                    continue
                if bag:
                    # cached bag boxes are re-measured once with the whole-product method
                    if k not in data or data[k][0] != u or len(data[k]) < 3 or data[k][2] != "full":
                        bag_todo.append((k, u, True))
                elif k not in data or data[k][0] != u:
                    todo.append((k, u, False))
    todo = bag_todo + todo
    measured = 0
    if todo:
        try:
            import concurrent.futures as cf
            todo = todo[:max_new]
            def one(t):
                try:
                    return t[0], t[1], t[2], (measure_crop_full if t[2] else measure_crop)(t[1])
                except Exception:
                    return t[0], t[1], t[2], None
            with cf.ThreadPoolExecutor(12) as ex:
                for k, u, full, box in ex.map(one, todo):
                    if box:
                        data[k] = [u, box, "full"] if full else [u, box]
                        measured += 1
        except Exception as e:
            log(f"  crop measuring skipped ({e})")
    if measured:
        # Keep the cache so tomorrow's run doesn't measure the same photos again
        # (sync.yml commits it with products.json).
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, separators=(",", ":"))
        except Exception as e:
            log(f"  crops-c.json not saved ({e})")
    applied = 0
    for p in products:
        st = str(p.get("style", "")).strip().upper()
        seen = {}
        for c in p.get("colors") or []:
            seen[c.get("name")] = seen.get(c.get("name"), 0) + 1
        for c in p.get("colors") or []:
            if seen.get(c.get("name"), 0) != 1:
                continue  # duplicate colour names: the page cannot tell them apart
            crop = {}
            for side, key in CROP_SIDES:
                u = (c.get("images") or {}).get(key)
                e = data.get(f"{st}|{c.get('name','')}|{side}")
                if u and e and e[0] == u:
                    crop[side] = e[1]
            if crop:
                c["crop"] = crop
                applied += 1
    log(f"  colour crops: {applied} colours cropped, {measured} newly measured")
    return products


# ---------------------------------------------------------------------------
# Filtering
# ---------------------------------------------------------------------------
def apply_filters(products, filters):
    def matches_any(value, patterns):
        if not patterns:
            return False
        v = (value or "").strip().lower()
        return any(v == p.strip().lower() for p in patterns)

    cat_wl = filters.get("category_whitelist") or []
    cat_bl = filters.get("category_blacklist") or []
    style_wl = filters.get("style_whitelist") or []
    style_bl = filters.get("style_blacklist") or []
    brand_wl = filters.get("brand_whitelist") or []
    brand_bl = filters.get("brand_blacklist") or []
    incl_disc = filters.get("include_discontinued", False)
    incl_cs = filters.get("include_coming_soon", False)
    min_p = filters.get("min_case_price")
    max_p = filters.get("max_case_price")
    require_image = filters.get("require_image", True)

    kept = []
    dropped_counts = {}

    def drop(reason):
        dropped_counts[reason] = dropped_counts.get(reason, 0) + 1

    for p in products:
        # Status
        status = (p.get("product_status") or "").strip().lower()
        if p.get("discontinued") and not incl_disc:
            drop("discontinued"); continue
        if status == "coming soon" and not incl_cs:
            drop("coming_soon"); continue

        # Style
        if style_wl and not matches_any(p["style"], style_wl):
            drop("style_not_whitelisted"); continue
        if matches_any(p["style"], style_bl):
            drop("style_blacklisted"); continue

        # Brand
        if brand_wl and not matches_any(p["brand"], brand_wl):
            drop("brand_not_whitelisted"); continue
        if matches_any(p["brand"], brand_bl):
            drop("brand_blacklisted"); continue

        # Category — SDL_N category can be 'Tee Shirts; 100% Cotton Tee' etc.
        # Match against the main category only (before the first ';')
        main_cat = (p.get("category") or "").split(";")[0].strip()
        if cat_wl and not matches_any(main_cat, cat_wl):
            drop("category_not_whitelisted"); continue
        if matches_any(main_cat, cat_bl):
            drop("category_blacklisted"); continue

        # Price
        cp = p.get("case_price")
        if cp is None:
            drop("no_case_price"); continue
        if min_p is not None and cp < min_p:
            drop("below_min_price"); continue
        if max_p is not None and cp > max_p:
            drop("above_max_price"); continue

        # Images — drop products where no color has any image
        if require_image:
            has_any_image = False
            for c in p.get("colors", []):
                imgs = c.get("images") or {}
                if any(imgs.get(k) for k in ("front_model", "back_model",
                                             "front_flat", "back_flat")):
                    has_any_image = True
                    break
            if not has_any_image:
                drop("no_image"); continue

        kept.append(p)

    log(f"Filter results: kept {len(kept)} / dropped {sum(dropped_counts.values())}")
    for reason, n in sorted(dropped_counts.items(), key=lambda x: -x[1]):
        log(f"    dropped for {reason}: {n}")
    return kept


# ---------------------------------------------------------------------------
# Custom products (xlsx)
# ---------------------------------------------------------------------------
def load_custom_products(xlsx_path: Path):
    """Read custom-products.xlsx and return a list of product dicts.

    Expected columns (first sheet, header row):
      style, name, brand, category, subcategory, description,
      case_price, case_sale_price, sale_start_date, sale_end_date,
      msrp, piece_weight_lbs, product_status, discontinued,
      available_sizes (comma-separated, e.g. "S,M,L,XL,2XL"),
      size_upcharges (JSON object string, e.g. '{"2XL": 2.00, "3XL": 3.00}'),
      colors (JSON array string — see template)

    Empty/missing rows are skipped.
    """
    if not xlsx_path.exists():
        return []

    wb = load_workbook(xlsx_path, data_only=True)
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []
    headers = [str(h).strip().lower() if h else "" for h in rows[0]]
    def col(row, name):
        if name in headers:
            return row[headers.index(name)]
        return None

    products = []
    for row in rows[1:]:
        style = col(row, "style")
        if not style:
            continue
        style = str(style).strip()

        sizes_raw = col(row, "available_sizes") or ""
        sizes = [s.strip() for s in str(sizes_raw).split(",") if s.strip()]

        upcharges_raw = col(row, "size_upcharges")
        if upcharges_raw:
            try:
                upcharges = json.loads(str(upcharges_raw))
            except json.JSONDecodeError:
                log(f"  warn: size_upcharges for {style} is not valid JSON — skipping that field")
                upcharges = {}
        else:
            upcharges = {}

        colors_raw = col(row, "colors")
        if colors_raw:
            try:
                colors = json.loads(str(colors_raw))
            except json.JSONDecodeError:
                log(f"  warn: colors for {style} is not valid JSON — using single default")
                colors = [{"name": "Default", "code": "DFLT", "hex": "#888888",
                           "images": {}}]
        else:
            colors = [{"name": "Default", "code": "DFLT", "hex": "#888888", "images": {}}]

        products.append({
            "style": style,
            "name": str(col(row, "name") or "").strip(),
            "brand": str(col(row, "brand") or "").strip(),
            "category": str(col(row, "category") or "").strip(),
            "subcategory": str(col(row, "subcategory") or "").strip(),
            "description": str(col(row, "description") or "").strip(),
            "case_price": parse_float(col(row, "case_price")),
            "case_sale_price": parse_float(col(row, "case_sale_price")),
            "sale_start_date": str(col(row, "sale_start_date") or "").strip() or None,
            "sale_end_date": str(col(row, "sale_end_date") or "").strip() or None,
            "msrp": parse_float(col(row, "msrp")),
            "piece_weight_lbs": parse_float(col(row, "piece_weight_lbs")),
            "product_status": str(col(row, "product_status") or "Regular").strip(),
            "discontinued": bool(col(row, "discontinued")),
            "available_sizes": sizes,
            "size_upcharges": upcharges,
            "colors": colors,
            "source": "custom",
        })
    log(f"  loaded {len(products)} custom products from {xlsx_path}")
    return products


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--filters", default="filters.json")
    ap.add_argument("--custom", default="custom-products.xlsx")
    ap.add_argument("--output", default="products.json")
    ap.add_argument("--local", help="Skip SFTP, read SDL CSV from this local path")
    ap.add_argument("--local-sale", help="Optional local path to sanmar_sale_items.txt")
    ap.add_argument("--limit", type=int, help="Process only the first N styles (for testing)")
    ap.add_argument("--dry-run", action="store_true", help="Don't write products.json")
    ap.add_argument("--workdir", default=".cache", help="Where to stash downloaded files")
    args = ap.parse_args()

    # Load filter rules
    filters_path = Path(args.filters)
    if not filters_path.exists():
        raise SystemExit(f"filters file not found: {filters_path}")
    with open(filters_path) as f:
        filters = json.load(f)
    filters = {k: v for k, v in filters.items() if not k.startswith("_")}  # strip comment keys
    log(f"Loaded filters: {sorted(filters.keys())}")

    # Get the SDL + sale-items files
    workdir = Path(args.workdir)
    workdir.mkdir(parents=True, exist_ok=True)

    if args.local:
        sdl_path = Path(args.local)
        sale_path = Path(args.local_sale) if args.local_sale else None
        log(f"Using local SDL file: {sdl_path}")
    else:
        sdl_path, sale_path = download_sanmar_files(workdir)

    # Parse
    sales = parse_sale_items(sale_path) if sale_path else {}
    styles = parse_sdl(sdl_path, sales, limit=args.limit)
    products = finalize_styles(styles)

    # Filter
    products = apply_filters(products, filters)

    # Swap SanMar's angled "form" shots for true flat lays where they exist.
    # Runs AFTER filtering so it only probes the styles we actually ship.
    if filters.get("prefer_flat_images", True):
        products = prefer_flat_images(products)

    # Per-style: replace an underside/inside shot sitting in the front slot.
    products = fix_front_images(products, filters.get("fix_front_image_styles"))
    # Hats: straight-on fronts and backs where SanMar has them (before crops).
    if filters.get("prefer_front_on_hat_images", True):
        products = prefer_front_on_hat_images(products)
    products = apply_front_overrides(products, filters.get("front_image_overrides"))
    products = apply_color_crops(products)
    # A pale garment can defeat the measurement; the other colours correct it.
    products = reconcile_crops(products)

    # Merge custom
    if filters.get("merge_custom_products", True):
        custom_path = Path(args.custom)
        if custom_path.exists():
            custom = load_custom_products(custom_path)
            # Custom products override SanMar items with the same style number
            existing = {p["style"]: p for p in products}
            for c in custom:
                existing[c["style"]] = c
            products = sorted(existing.values(), key=lambda p: p["style"])
            log(f"After merging custom products: {len(products)} total")
        else:
            log(f"  no custom-products.xlsx found at {custom_path} — skipping merge")

    # Assemble final JSON
    output = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "source": f"SanMar SFTP ({SANMAR_HOST_DEFAULT}) + custom-products.xlsx",
        "markup_percent": filters.get("markup_percent", 50),
        "turnaround": TURNAROUND,
        "decoration_pricing": {
            "screen_print": {
                "breaks": SP_BREAKS,
                "front_back_per_color": FRONT_SP,
                "sleeve_per_color": SLEEVE_SP_ADDER,
                "_notes": "Per-piece price. Matrix is qty_break → {color_count → price}. Sleeve is a flat adder per color, not a separate matrix."
            },
            "heat_transfer": {
                "qty_breaks": HT_BREAKS,
                "sleeve_adder": HT_SLEEVE,
                "_notes": "Full color (no color selector). qty_breaks are [min_qty, per_piece_price]."
            },
            "embroidery": {
                "qty_breaks": EM_BREAKS,
                "_notes": "Per location. No color surcharge."
            },
        },
        "product_count": len(products),
        "products": products,
    }

    if args.dry_run:
        log(f"DRY RUN — would write {len(products)} products to {args.output}")
        return

    # Write output atomically
    tmp = Path(args.output + ".tmp")
    with open(tmp, "w") as f:
        json.dump(output, f, indent=2, ensure_ascii=False)
    tmp.replace(args.output)
    log(f"Wrote {args.output} ({len(products)} products, "
        f"{tmp.stat().st_size if tmp.exists() else Path(args.output).stat().st_size} bytes)")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        log(f"FATAL: {e}")
        raise

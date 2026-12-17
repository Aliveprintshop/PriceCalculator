#!/usr/bin/env python3
"""Colour swatches that match the colour name (Austin, 17 Dec 2026).

Audit (17 Dec): of 26,706 catalog colours, 3,375 are two- or three-tone
("Natural/black", "Black/ White/ Red") but carried ONE hex, usually the first
colour (AS Colour) or whatever word the SanMar name map hit first (Richardson
"Black/ White" was drawn white). 4,592 had the placeholder grey #888888 or
#CCCCCC. About 1,500 single-colour hexes were far from their own name.

What this does, per colour:
  - sw: a list of 2-3 hexes for multi-tone colours, one per part, so pages can
    draw a split swatch. Each part is looked up by name.
  - hex: replaced when it was a placeholder grey (and the name is known), or,
    for SanMar colours (whose hex was guessed from the name), when a full-name
    match from a vendor that sends real hexes says otherwise. For a multi-tone
    colour hex is the first part's colour.
Vendor hexes from AS Colour, S&S, Lane Seven, OTTO and PCNA are kept as they are.

The name dictionary is learned from the catalog itself: every single-colour name
with a real hex from a vendor that sends hexes, then the SanMar list in
sync-sanmar.py, then a few extra common names."""
import re
from collections import Counter, defaultdict

PLACEHOLDER = {'#888888', '#808080', '#999999', '#CCCCCC', '#AAAAAA', ''}
TRUSTED_BRANDS = {'AS Colour', 'Lane Seven', 'OTTO CAP', 'Independent Trading Co.', 'Imperial', 'Valucap'}
EXTRA = {
    'natural': '#F3EAD7', 'ecru': '#EFE6D2', 'bone': '#E8E0CC', 'cream': '#F4ECD6', 'stone': '#C9BFAE', 'sand': '#D8C7A3',
    'khaki': '#B8A47E', 'tan': '#C8A97E', 'camel': '#B98A57', 'walnut': '#6B4A33', 'coal': '#3A3A3A', 'midnight': '#1E2433',
    'cardinal': '#8A1538', 'cypress': '#4F5B45', 'liberty': '#2F4E8C', 'charity': '#E7A9B8', 'carolina': '#7BAFD4',
    'sunset': '#F07F3C', 'forest': '#2E5033', 'red': '#B21F2D', 'black': '#000000', 'white': '#FFFFFF', 'navy': '#1B2C55',
    'royal': '#1F3FA3', 'grey': '#8B8D8E', 'gray': '#8B8D8E', 'light grey': '#C9CBCD', 'dark grey': '#4D4F53',
    'heather grey': '#B7B5B3', 'heather gray': '#B7B5B3', 'charcoal': '#3F4343', 'graphite': '#4B4E53', 'silver': '#C0C2C4',
    'gunmetal': '#53565A', 'columbia blue': '#9BC4E2', 'light blue': '#A7C7E7', 'sky blue': '#87CEEB', 'blue': '#2D5DA8',
    'green': '#2E7D32', 'kelly green': '#008E5A', 'dark green': '#2E5033', 'loden': '#4B5A3C', 'olive': '#6B6B3A',
    'army': '#4E4A36', 'orange': '#F36F21', 'yellow': '#FFE535', 'gold': '#D4A52B', 'pink': '#ED6EA7', 'purple': '#603B8E',
    'maroon': '#66253F', 'burgundy': '#6D2235', 'brown': '#5C3A2E', 'chocolate': '#4A2C21', 'teal': '#00827F',
    'aqua': '#3FC1C9', 'neon green': '#39FF14', 'neon blue': '#1B9CFC', 'neon pink': '#FF3FA4', 'neon yellow': '#E6FF00',
    'neon orange': '#FF6A13', 'safety orange': '#F36F21', 'safety yellow': '#E6FF00', 'safety green': '#B6E600',
    'volt': '#D7F205', 'true blue': '#1F4FA8', 'biscuit': '#D9C2A0', 'chocolate chip': '#5A3B2A', 'heather': '#A8ABAE',
    'maize': '#F2C75C', 'lilac': '#C8A2C8', 'lavender': '#B9A6D6', 'mint': '#9FD8B8', 'coral': '#F88379', 'peach': '#F6B98E',
    'mauve': '#B784A7', 'plum': '#5E2A4E', 'wine': '#6B2034', 'rust': '#A0461E', 'copper': '#B4693B', 'mustard': '#D9A520',
    'sage': '#9CAF88', 'denim': '#4A6B8A', 'indigo': '#3B4B7A', 'slate': '#5B6770', 'steel': '#7A8691', 'ice': '#D6E6EE',
    'cement': '#A9A9A3', 'oatmeal': '#D9CFBF', 'mocha': '#7B5B47', 'espresso': '#3C2A21', 'berry': '#8E2A5B', 'fuchsia': '#D6338A',
    'turquoise': '#30B6C0', 'cyan': '#00B7EB', 'lime': '#8BD13A', 'red heather': '#B54A55', 'royal heather': '#4A63B5',
    'navy heather': '#3C4A6B', 'camo': '#6B6B4B',
    'blacktop': '#2B2B2B', 'sapphire': '#0F52BA', 'anthracite': '#383E42', 'scarlet': '#C21E2B', 'sahara': '#D8B98A',
    'oxford': '#6E6E70', 'sangria': '#7B1E3A', 'garnet': '#7A1F2B', 'daisy': '#F6D44B', 'heliconia': '#E0457B',
    'iron gate': '#4A4E52', 'marshmallow': '#F5F1E8', 'truffle': '#6B5444', 'heather dust': '#D9CFC1', 'dust': '#CDBFAE',
    'stargazer': '#3E5C78', 'gardenia': '#F6EFE0', 'tidal wave': '#1F5E6E', 'dark fig': '#4B2E3A', 'heavy metal': '#4A4A48',
    'shiitake': '#A08F7A', 'toast': '#B98A5C', 'alabaster': '#EDEAE0', 'island reef': '#87D3C3', 'realtree': '#6B5B40', 'cool grey': '#9EA2A2', 'quiet shade grey': '#9C9E9F', 'dark heather': '#47484B',
}


def split(name):
    return [p.strip() for p in re.split(r'\s*/\s*|\s+-\s+|\s+&\s+', str(name or '')) if p.strip()]


def norm(s):
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z0-9 ]', ' ', str(s or '').lower())).strip()


def good(hx):
    return bool(re.fullmatch(r'#[0-9A-Fa-f]{6}', hx or '')) and hx.upper() not in PLACEHOLDER


def sanmar_map(path='sync-sanmar.py'):
    try:
        s = open(path, encoding='utf-8').read()
        i = s.index('COLOR_HEX = {')
        j = s.index('}', i)
        return {norm(k): v.upper() for k, v in re.findall(r'"([^"]+)"\s*:\s*"(#[0-9A-Fa-f]{6})"', s[i:j])}
    except Exception:
        return {}


def build_dict(rows, sanmar=None):
    votes = defaultdict(Counter)
    for p in rows:
        if p.get('brand') not in TRUSTED_BRANDS:   # PCNA's names are too generic ("Blue" #0000FF)
            continue
        for c in p.get('colors') or []:
            nm, hx = c.get('name'), (c.get('hex') or '').upper()
            if len(split(nm)) == 1 and good(hx):
                votes[norm(nm)][hx] += 1
    d = {k: v.most_common(1)[0][0] for k, v in votes.items()}
    for k, v in (sanmar or {}).items():
        d.setdefault(k, v)
    for k, v in EXTRA.items():
        d.setdefault(norm(k), v.upper())
    return d


def lookup(d, part):
    n = norm(part)
    if not n:
        return None
    if n in d:
        return d[n]
    w = n.split()
    # "Black Heather" → "black"; "Deep Royal Blue" → "royal blue" → "blue"
    for k in range(1, len(w)):
        tail = ' '.join(w[k:])
        if tail in d and tail not in ('heather',):
            return d[tail]
    for x in w:
        if x in d and x != 'heather':
            return d[x]
    return None


def rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def far(a, b, lim=150):
    return sum((x - y) ** 2 for x, y in zip(rgb(a), rgb(b))) ** .5 > lim


def fix_color(c, d, trusted):
    """Set c['hex'] (and c['sw'] for multi-tone). Returns what changed: 'multi', 'placeholder', 'name', or ''."""
    nm, hx = c.get('name') or '', (c.get('hex') or '').upper()
    parts = split(nm)
    if len(parts) > 1:
        sw = []
        for i, part in enumerate(parts[:3]):
            h = lookup(d, part)
            if i == 0 and good(hx) and (trusted or not h):
                h = hx
            sw.append(h or (hx if good(hx) else '#B9BDC4'))
        if len(set(sw)) > 1:
            c['sw'] = sw
        if not good(hx) or (not trusted and sw[0] != hx):
            c['hex'] = sw[0]
        return 'multi'
    if not good(hx):
        h = lookup(d, nm)
        if h:
            c['hex'] = h
            return 'placeholder'
        return ''
    if not trusted:
        h = d.get(norm(nm))
        if h and far(h, hx):
            c['hex'] = h
            return 'name'
    return ''


def fix_rows(rows, sanmar_path='sync-sanmar.py'):
    d = build_dict(rows, sanmar_map(sanmar_path))
    n = Counter()
    for p in rows:
        trusted = p.get('brand') in TRUSTED_BRANDS or bool(p.get('_pcna'))
        for c in p.get('colors') or []:
            k = fix_color(c, d, trusted)
            if k:
                n[k] += 1
    return n, len(d)

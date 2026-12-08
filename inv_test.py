"""Check: Lane Seven stock via stock_build.lane7_stock (2.0.0) for a few styles."""
import sys, json
sys.argv = ["x", "products.json", "/tmp/stk"]
import stock_build as sb
d = json.load(open("products.json")); P = d.get("products", d)
mine = [p for p in P if p.get("source") == "lane7" and p["style"] in ("LS11001", "LS14001", "LS15000")]
res = sb.lane7_stock(mine)
for st, cols in res.items():
    print(st, json.dumps({c: dict(s) for c, s in list(cols.items())[:3]}))
    w = sb.WH.get(("lane7", st))
    print("  w:", json.dumps({c: {z: dict(ws) for z, ws in list(sz.items())[:3]} for c, sz in list(w.items())[:2]}))
print(sb.WHINFO)

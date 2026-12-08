"""Debug: Lane Seven inventory for one style, v1.2.1 vs v2.0.0 (quantities only)."""
import os, re, collections, urllib.request, urllib.error, xml.etree.ElementTree as ET
ID, PW = os.environ.get("LANE7_ID",""), os.environ.get("LANE7_PASSWORD","")
STY = os.environ.get("STY", "LS11001")
def esc(s): return str(s).replace("&","&amp;").replace("<","&lt;").replace(">","&gt;")
def post(u, x, act):
    req = urllib.request.Request(u, data=x.encode(), method="POST", headers={"Content-Type":"text/xml; charset=utf-8","SOAPAction":act})
    try:
        with urllib.request.urlopen(req, timeout=120) as r: return r.status, r.read().decode("utf-8","replace")
    except urllib.error.HTTPError as e: return e.code, e.read().decode("utf-8","replace")
L = lambda t: t.rsplit("}",1)[-1]
def txt(e, n):
    for c in e.iter():
        if L(c.tag) == n: return (c.text or "").strip()
    return ""
for sty in STY.split(","):
    print(f"\n######## {sty} v1.2.1 inventory.php")
    NS = "http://www.promostandards.org/WSDL/InventoryService/1.0.0/"
    x = (f'<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:ns="{NS}"><soapenv:Header/><soapenv:Body>'
         f'<ns:Request><ns:wsVersion>1.2.1</ns:wsVersion><ns:id>{esc(ID)}</ns:id><ns:password>{esc(PW)}</ns:password><ns:productID>{sty}</ns:productID><ns:productIDtype>Supplier</ns:productIDtype></ns:Request>'
         '</soapenv:Body></soapenv:Envelope>')
    code, raw = post("https://promostandards.lanesevenapparel.com/inventory.php", x, "getInventoryLevels")
    print("HTTP", code, len(raw))
    try:
        root = ET.fromstring(raw)
        rows = [v for v in root.iter() if L(v.tag) == "ProductVariationInventory"]
        print("variations:", len(rows))
        for v in rows[:60]:
            print("  ", {L(c.tag): (c.text or "").strip() for c in v if len(c) == 0})
    except Exception as e:
        print("parse fail", e, raw[:1500])
    print(f"\n######## {sty} v2.0.0 inventory2.php")
    x2 = ('<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" '
          'xmlns:ns="http://www.promostandards.org/WSDL/Inventory/2.0.0/" xmlns:shar="http://www.promostandards.org/WSDL/Inventory/2.0.0/SharedObjects/">'
          '<soapenv:Header/><soapenv:Body><ns:GetInventoryLevelsRequest>'
          f'<shar:wsVersion>2.0.0</shar:wsVersion><shar:id>{esc(ID)}</shar:id><shar:password>{esc(PW)}</shar:password><shar:productId>{sty}</shar:productId>'
          '</ns:GetInventoryLevelsRequest></soapenv:Body></soapenv:Envelope>')
    code, raw = post("https://promostandards.lanesevenapparel.com/inventory2.php", x2, "getInventoryLevels")
    print("HTTP", code, len(raw))
    raw2 = re.sub(r"\s+", " ", raw)
    print(raw2[:4000])
    try:
        root = ET.fromstring(raw)
        for pi in [v for v in root.iter() if L(v.tag) == "PartInventory"][:60]:
            locs = []
            for loc in [c for c in pi.iter() if L(c.tag) == "InventoryLocation"]:
                locs.append((txt(loc, "inventoryLocationName") or txt(loc, "inventoryLocationId"), txt(loc, "value")))
            print("  ", txt(pi, "partId"), txt(pi, "partColor"), txt(pi, "labelSize"), "avail=", txt(pi, "value"), "locs=", locs)
    except Exception as e:
        print("parse fail", e)

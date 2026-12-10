"""SLC Activewear: where is the API, and what's wrong with its certificate?
Sends no login. Prints each address's certificate (who issued it, expiry) and
whether a WSDL answers there. Run by the "SLC Activewear connection test"
workflow before the login check."""
import socket, ssl, datetime, urllib.request, os

HOSTS = [("connect.slcactivewear.com", 444), ("connect.slcactivewear.com", 443),
         ("promostandards.slcactivewear.com", 443), ("api.slcactivewear.com", 443), ("www.slcactivewear.com", 443)]
PATHS = ["/promostandard/services/ProductDataService/?wsdl", "/promostandards/services/ProductDataService/?wsdl"]
out = ["## Certificate and address check (no login sent)", "", "| Address | Certificate | Expires | WSDL |", "|---|---|---|---|"]
for host, port in HOSTS:
    cert, exp, wsdl = "-", "-", "-"
    try:
        ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
        with socket.create_connection((host, port), timeout=8) as s, ctx.wrap_socket(s, server_hostname=host) as t:
            der = t.getpeercert(binary_form=True)
        import subprocess
        p = subprocess.run(["openssl", "x509", "-inform", "DER", "-noout", "-issuer", "-enddate", "-subject"], input=der, capture_output=True)
        info = p.stdout.decode()
        iss = [l for l in info.splitlines() if l.startswith("issuer")]
        end = [l for l in info.splitlines() if l.startswith("notAfter")]
        cert = (iss[0].split("O = ")[-1].split(",")[0] if iss else "?")[:40]
        exp = end[0].split("=", 1)[1] if end else "?"
    except Exception as e:
        cert = "no answer: " + type(e).__name__
    if cert and not cert.startswith("no answer"):
        for pth in PATHS:
            url = f"https://{host}:{port}{pth}"
            try:
                r = urllib.request.urlopen(url, timeout=10)   # normal certificate check
                wsdl = f"OK {r.status} {pth}"; break
            except ssl.SSLError as e:
                wsdl = "certificate refused"; break
            except urllib.error.URLError as e:
                wsdl = "certificate refused" if "CERTIFICATE" in str(e.reason) else f"{str(e.reason)[:40]}"
                if "CERTIFICATE" in str(e.reason): break
            except Exception as e:
                wsdl = f"{type(e).__name__} {getattr(e, 'code', '')}"
    out.append(f"| {host}:{port} | {cert} | {exp} | {wsdl} |")
txt = "\n".join(out) + "\n"
print(txt)
if os.environ.get("GITHUB_STEP_SUMMARY"):
    open(os.environ["GITHUB_STEP_SUMMARY"], "a").write(txt + "\n")

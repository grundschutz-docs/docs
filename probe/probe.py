import http.client, pathlib, sys

port, expect = int(sys.argv[1]), sys.argv[2]
ids = pathlib.Path("probe/ids.txt").read_text().split()


def get(path):
    c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request("GET", path)
    r = c.getresponse()
    r.read()
    out = (r.status, r.getheader("location"))
    c.close()
    return out


bad, n = {"upper": [], "lower": [], "mixed": []}, 0
for i in ids:
    want = (302, f"/grundschutzpp/{i.split('.')[0].lower()}/#{i}")
    for kind, path in (("upper", f"/{i}"), ("lower", f"/{i.lower()}"), ("mixed", f"/{i.capitalize()}/")):
        n += 1
        got = get(path)
        if got != want:
            bad[kind].append((path, got))
print(f"ids={len(ids)} requests={n} wrong=" + str({k: len(v) for k, v in bad.items()}))
for v in bad.values():
    print("  example:", v[:1])

wrong_404 = []
for path in ("/xyz.1.1", "/XYZ.1.1", "/gc", "/gc.", "/gc.a.b", "/gc.5.1.1.x", "/gc..1", "/agc.1", "/gcx.1", "/gc.1/x"):
    if get(path)[0] != 404:
        wrong_404.append((path, get(path)))
print("not 404 but should be:", wrong_404)
for path in ("/gc.5.1.1?a=b", "/g%63.5.1.1", "/gc.1.1%0d%0aX-Test:1"):
    print("  info:", path, get(path))

failed = any(bad.values()) or bool(wrong_404)
sys.exit(0 if failed == (expect == "fail") else 1)

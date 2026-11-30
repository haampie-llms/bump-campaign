import json, sys, urllib.request, time
eco = json.load(open(sys.argv[1]))
queries, keys = [], []
for name, e in eco.items():
    v = e["newest_nondep"]
    if not v:
        continue
    if e["pypi"]:
        queries.append({"package": {"name": e["pypi"].split("/")[0], "ecosystem": "PyPI"}, "version": v}); keys.append(name)
    elif e["cran"]:
        queries.append({"package": {"name": e["cran"], "ecosystem": "CRAN"}, "version": v}); keys.append(name)
res = {}
for i in range(0, len(queries), 500):
    body = json.dumps({"queries": queries[i:i+500]}).encode()
    req = urllib.request.Request("https://api.osv.dev/v1/querybatch", data=body, headers={"Content-Type": "application/json", "User-Agent": "spack-packages-version-survey/0.1"})
    r = json.load(urllib.request.urlopen(req, timeout=120))
    for k, q, rr in zip(keys[i:i+500], queries[i:i+500], r["results"]):
        vulns = [v["id"] for v in rr.get("vulns", [])]
        if vulns:
            res[k] = {"query": q, "vulns": vulns}
    time.sleep(0.5)
json.dump(res, open(sys.argv[2], "w"), indent=1)
print(len(queries), "queried;", len(res), "with vulns")

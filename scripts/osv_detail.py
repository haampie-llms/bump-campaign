import json, sys, urllib.request
d = json.load(open(sys.argv[1]))
out = {}
for pkg, e in d.items():
    pname = e["query"]["package"]["name"].lower().replace("_", "-")
    items = []
    for vid in e["vulns"]:
        req = urllib.request.Request("https://api.osv.dev/v1/vulns/" + vid, headers={"User-Agent": "spack-packages-version-survey/0.1"})
        v = json.load(urllib.request.urlopen(req, timeout=60))
        fixed = []
        for a in v.get("affected", []):
            if a.get("package", {}).get("name", "").lower().replace("_", "-") != pname:
                continue
            for r in a.get("ranges", []):
                if r.get("type") in ("ECOSYSTEM", "SEMVER"):
                    fixed += [ev["fixed"] for ev in r.get("events", []) if "fixed" in ev]
        sev = None
        for s in v.get("severity", []) or []:
            sev = s.get("score")
        dbs = (v.get("database_specific") or {}).get("severity")
        items.append({"id": vid, "aliases": [a for a in v.get("aliases", []) if a.startswith("CVE-")], "summary": (v.get("summary") or "")[:120], "fixed": fixed, "severity": dbs or sev, "published": v.get("published", "")[:10]})
    out[pkg] = {"version": e["query"]["version"], "vulns": items}
json.dump(out, open(sys.argv[2], "w"), indent=1)

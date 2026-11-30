import json, glob, os, sys, collections, re, math
B = sys.argv[1]
J = lambda f: json.load(open(os.path.join(B, f)))
graph, eco, ci, prov = J("depgraph.json"), J("ecosys.json"), J("ci_pkgs.json"), J("providers.json")
prs = J("open_pr_pkgs.json")
osv = J("osv_detail.json") if os.path.exists(os.path.join(B, "osv_detail.json")) else {}

# --- repology
rep = {}
for f in sorted(glob.glob(os.path.join(B, "repology/page*.json"))):
    for proj, entries in json.load(open(f)).items():
        repos = {e["repo"] for e in entries}
        newest = sorted({e["version"] for e in entries if e["status"] == "newest"})
        for e in entries:
            if e["repo"] != "spack":
                continue
            name = e["srcname"]
            cur = rep.get(name)
            if cur and cur["status"] == "newest":
                continue
            rep[name] = {"project": proj, "status": e["status"], "version": e["version"],
                         "newest": newest, "nrepos": len(repos), "vulnerable": bool(e.get("vulnerable"))}

# --- dependents: direct (any edge) and transitive over unconditional link/run edges
g2 = J("depgraph2.json")
LANG = {"c", "cxx", "fortran"}
def expand(d):
    return [d] if d in graph else prov.get(d, [])
direct = collections.defaultdict(set); urdeps = collections.defaultdict(set)
for p, info in g2.items():
    for d in info["all"]:
        if d in LANG: continue
        for t in expand(d): direct[t].add(p)
    for d in info["uncond"]:
        if d in LANG: continue
        # a virtual with several providers is not an unconditional dep on any single one
        if d in graph: urdeps[d].add(p)
tcount = {}
for p in graph:
    seen, stack = set(), [p]
    while stack:
        for q in urdeps.get(stack.pop(), ()):
            if q not in seen: seen.add(q); stack.append(q)
    tcount[p] = len(seen)
dcount = {p: len(direct.get(p, ())) for p in graph}

authors = J("authors2y.json")
CORE_STACKS = {"bootstrap-x86_64-linux-gnu", "developer-bootstrap-x86_64_v3-linux-gnu", "build_systems"}
def tier(p):
    c = ci.get(p, {"stacks": [], "root_in": []})
    ns, r, t, d = len(c["stacks"]), rep.get(p, {}).get("nrepos", 0), tcount[p], dcount[p]
    a = authors.get(p.replace("-", "_"), 0)
    if ns >= 5 or t >= 200 or d >= 100 or a >= 6 or set(c["stacks"]) & CORE_STACKS:
        return 1
    if ns >= 1 or t >= 20 or d >= 20 or a >= 3 or r >= 80:
        return 2
    if d >= 5 or a >= 2 or r >= 30:
        return 3
    return 4

def vtuple(s):
    return [int(x) for x in re.findall(r"\d+", s)[:3]]
def gap(cur, new):
    a, b = vtuple(cur), vtuple(new)
    if not a or not b: return "?"
    if a[0] != b[0]: return "major"
    if a[1:2] != b[1:2]: return "minor"
    return "patch"

rows = []
for p in graph:
    r = rep.get(p)
    c = ci.get(p, {"stacks": [], "root_in": []})
    o = osv.get(p)
    osv_fixable = []
    if o:
        for v in o["vulns"]:
            if v["fixed"]:
                osv_fixable.append(v)
    rows.append({
        "pkg": p, "tier": tier(p), "ci_stacks": len(c["stacks"]), "ci_root": len(c["root_in"]),
        "tdeps": tcount[p], "ddeps": dcount[p], "authors": authors.get(p.replace("-", "_"), 0), "nrepos": r["nrepos"] if r else 0,
        "status": r["status"] if r else "unmapped", "spack_ver": eco[p]["newest_nondep"],
        "repology_spack_ver": r["version"] if r else None, "newest": (r["newest"][-1] if r and r["newest"] else None),
        "gap": gap(r["version"], r["newest"][-1]) if r and r["status"] == "outdated" and r["newest"] else None,
        "rep_vuln": bool(r and r["vulnerable"]),
        "osv_vulns": len(o["vulns"]) if o else 0, "osv_fixable": len(osv_fixable),
        "osv_ids": [v["aliases"][0] if v["aliases"] else v["id"] for v in (o["vulns"] if o else [])],
        "open_prs": prs.get(p.replace("-", "_"), []),
    })
json.dump(rows, open(os.path.join(B, "rows.json"), "w"))

# --- summary
tot = collections.Counter(); out = collections.Counter(); vul = collections.Counter(); unm = collections.Counter(); pr = collections.Counter()
for r in rows:
    t = r["tier"]; tot[t] += 1
    if r["status"] == "unmapped": unm[t] += 1
    if r["status"] == "outdated": out[t] += 1
    if r["status"] == "outdated" and r["open_prs"]: pr[t] += 1
    if r["rep_vuln"] or r["osv_vulns"]: vul[t] += 1
print("tier  total  mapped  outdated  %ofmapped  outdated_w_openPR  vulnerable_newest")
for t in sorted(tot):
    m = tot[t] - unm[t]
    print(f"{t:4} {tot[t]:6} {m:7} {out[t]:9} {100*out[t]/max(m,1):9.0f}% {pr[t]:12} {vul[t]:12}")

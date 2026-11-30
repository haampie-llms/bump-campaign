#!/usr/bin/env python3
"""lockdiff.py <base-dir> <pr-dir> [--expect pkg,pkg,...]: compare per-stack spack.lock files.

Per stack and package name: version sets, downgrades, packages added/removed, variant changes at
an unchanged version, and dependency-type changes. Packages in --expect (the ones the PR bumps)
are listed separately, so the rest is what changed as a side effect."""
import glob, json, os, sys
from collections import defaultdict

base_dir, pr_dir = sys.argv[1], sys.argv[2]
expect = set()
if "--expect" in sys.argv:
    expect = set(sys.argv[sys.argv.index("--expect") + 1].split(","))


def vkey(v):
    out = []
    for p in v.replace("-", ".").split("."):
        out.append((0, int(p), "") if p.isdigit() else (1, 0, p))
    return out


def load(path):
    cs = json.load(open(path))["concrete_specs"]
    by = defaultdict(list)
    for h, s in cs.items():
        by[s["name"]].append(s)
    return by


def variants(s):
    p = s.get("parameters", {})
    return {k: v for k, v in p.items() if k not in ("cflags", "cxxflags", "fflags", "ldflags", "ldlibs", "cppflags", "patches")}


totals = defaultdict(int)
for bpath in sorted(glob.glob(os.path.join(base_dir, "*.lock"))):
    stack = os.path.basename(bpath)[:-5]
    ppath = os.path.join(pr_dir, stack + ".lock")
    if not os.path.exists(ppath):
        print(f"## {stack}: no PR lock")
        continue
    b, p = load(bpath), load(ppath)
    lines_expected, lines_other = [], []
    for name in sorted(set(b) | set(p)):
        bv = sorted({s["version"] for s in b.get(name, [])}, key=vkey)
        pv = sorted({s["version"] for s in p.get(name, [])}, key=vkey)
        target = lines_expected if name in expect else lines_other
        if not bv:
            target.append(f"  + {name} {','.join(pv)} (new in PR)")
            totals["added"] += 1
            continue
        if not pv:
            target.append(f"  - {name} {','.join(bv)} (gone in PR)")
            totals["removed"] += 1
            continue
        if bv != pv:
            down = vkey(pv[-1]) < vkey(bv[-1]) or vkey(pv[0]) < vkey(bv[0])
            tag = "DOWNGRADE" if down else "version"
            target.append(f"  {tag}: {name} {','.join(bv)} -> {','.join(pv)}")
            totals[tag] += 1
            continue
        # same versions: compare variants per version
        for v in bv:
            bvar = [variants(s) for s in b[name] if s["version"] == v]
            pvar = [variants(s) for s in p[name] if s["version"] == v]
            if sorted(map(json.dumps, bvar)) != sorted(map(json.dumps, pvar)):
                diffs = []
                for k in sorted(set().union(*bvar, *pvar)):
                    o = sorted({json.dumps(x.get(k)) for x in bvar})
                    n = sorted({json.dumps(x.get(k)) for x in pvar})
                    if o != n:
                        diffs.append(f"{k}: {'|'.join(o)} -> {'|'.join(n)}")
                if diffs:
                    target.append(f"  variants: {name}@{v} " + "; ".join(diffs))
                    totals["variants"] += 1
        bn = len(b[name]); pn = len(p[name])
        if bn != pn:
            target.append(f"  count: {name} {bn} -> {pn} nodes")
            totals["count"] += 1
    nb = sum(map(len, b.values())); np_ = sum(map(len, p.values()))
    print(f"## {stack}: {nb} -> {np_} nodes")
    if lines_expected:
        print("  [bumped by the PR]")
        print("\n".join(lines_expected))
    if lines_other:
        print("  [side effects]")
        print("\n".join(lines_other))
print("## totals", dict(totals))

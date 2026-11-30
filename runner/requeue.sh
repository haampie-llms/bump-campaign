#!/bin/bash
# requeue.sh <pkg>...: deconcretize unbuilt roots whose tree contains an unbuilt node of any given
# package, and clear unbuilt hashes from attempted.txt, so the loop re-concretizes and rebuilds them
# against the current recipes. Run after integrating recipe fixes.
B=${CAMPAIGN_DIR:-$HOME/bump-campaign}
python3 - "$B" "$@" <<'PY' > "$B/tmp/requeue-hashes"
import json, sys
B = sys.argv[1]
lk = json.load(open(f"{B}/env/spack.lock")); l = lk["concrete_specs"]
inst = json.load(open(f"{B}/store/.spack-db/index.json"))["database"]["installs"]
want = set(sys.argv[2:])
for r in lk["roots"]:
    if inst.get(r["hash"], {}).get("installed"):
        continue
    seen, st = set(), [r["hash"]]
    while st:
        h = st.pop()
        if h in seen: continue
        seen.add(h); st.extend(d["hash"] for d in l[h].get("dependencies", []))
    if any(l[h]["name"] in want and not inst.get(h, {}).get("installed") for h in seen):
        print(r["hash"])
PY
n=$(grep -c . "$B/tmp/requeue-hashes")
[ "$n" -gt 0 ] && $B/runner/podman.sh -- 'spack -e /env deconcretize -y -a --root $(sed "s|^|/|" /tmpbuild/requeue-hashes) > /dev/null; spack -e /env python /runner/status.py uninstalled /logs/attempted.txt > /tmpbuild/unbuilt-rq'
python3 - "$B" <<'PY'
import glob, sys
B = sys.argv[1]
p = f"{B}/logs/attempted.txt"
try:
    un = set(open(f"{B}/tmp/unbuilt-rq").read().split())
except OSError:
    un = set()
for f in glob.glob(f"{B}/logs/inflight/*.txt"):  # keep roots of running passes
    un -= set(open(f).read().split())
keep = [h for h in open(p).read().split() if h not in un]
open(p, "w").write("\n".join(keep) + ("\n" if keep else ""))
PY
echo "requeued $n roots containing: $*"

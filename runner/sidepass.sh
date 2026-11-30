#!/bin/bash
# sidepass.sh: while all runner slots are held by passes that wait on long builds, concretize and
# install the roots that don't need any of the long builds, attached to the governor's jobserver.
# Skips roots whose tree contains a node that already failed at the same hash (see SKIPFILE).
set -e
B=${CAMPAIGN_DIR:-$HOME/bump-campaign}
HEAVY=${HEAVY:-llvm,rust,node-js}
SPACK_ARGS=${SPACK_ARGS:-}  # e.g. "-c config:sandbox:allow_network:true"
INSTALL_ARGS=${INSTALL_ARGS:-}  # e.g. "-j 6": py-torch runs make -j<build_jobs> with a private jobserver
SKIPFILE=${SKIPFILE:-$B/tmp/sidepass-skip}  # node hashes (full) known to fail for reasons a retry won't fix
JOBS=${JOBS:-$(nproc)}
touch "$SKIPFILE"
$B/runner/podman.sh -- "spack -e /env concretize >> /logs/concretize.log 2>&1 || echo concretize failed" | tail -1
python3 - "$B" "$HEAVY" "$SKIPFILE" <<'PY' > "$B/tmp/sidepass.txt"
import json, sys, glob
B = sys.argv[1]
heavy_names = set(sys.argv[2].split(","))
skip = {l.strip() for l in open(sys.argv[3]) if l.strip()}
lk = json.load(open(f"{B}/env/spack.lock")); cs = lk["concrete_specs"]
db = json.load(open(f"{B}/store/.spack-db/index.json"))["database"]["installs"]
inst = {h for h, r in db.items() if r.get("installed")}
inflight = set()
for f in glob.glob(f"{B}/logs/inflight/*.txt"):
    inflight |= {x.strip().lstrip("/") for x in open(f).read().split()}
memo = {}
def bad(h):
    if h in memo: return memo[h]
    memo[h] = False
    r = (cs[h]["name"] in heavy_names and h not in inst) or h in skip or any(
        bad(d["hash"]) for d in cs[h].get("dependencies", []) if d["hash"] not in inst)
    memo[h] = r
    return r
for r in lk["roots"]:
    h = r["hash"]
    if h in inst or bad(h): continue
    print(h)
PY
n=$(wc -l < $B/tmp/sidepass.txt)
[ "$n" -eq 0 ] && { echo "sidepass: nothing to build"; exit 0; }
# the governor's pool: read MAKEFLAGS from the runner loop (stale jobserver dirs may exist)
CID=$(podman ps -q | head -1)
fifo=$(podman exec $CID sh -c 'tr "\0" "\n" < /proc/$(pgrep -P 1 -f runner.sh | head -1)/environ' | sed -n 's/^MAKEFLAGS=.*fifo:\([^ ]*\).*/\1/p')
[ -n "$fifo" ] || { echo "sidepass: no jobserver found"; exit 1; }
ts=$(date -u +%Y%m%dT%H%M%S)
cp $B/tmp/sidepass.txt $B/logs/attempt-$ts.txt
cp $B/tmp/sidepass.txt $B/logs/inflight/$ts.txt
podman exec -d -e "MAKEFLAGS= -j$JOBS --jobserver-auth=fifo:$fifo" $CID bash -c "echo \$\$ > /logs/inflight/$ts.pid; spack --color=always $SPACK_ARGS -e /env install $INSTALL_ARGS \$(sed 's|^|/|' /logs/attempt-$ts.txt) > /logs/install-$ts.log 2>&1; spack -e /env python /runner/status.py record /logs/attempt-$ts.txt; rm -f /logs/inflight/$ts.txt /logs/inflight/$ts.pid"
echo "$ts sidepass install $n roots not waiting on $HEAVY" >> $B/logs/runner.log
echo "sidepass $ts: $n roots"

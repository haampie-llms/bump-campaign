#!/bin/bash
# exit when: a sidepass/inflight pass ends, any llvm/rust/node-js node gets installed, an OOM kill, or timeout
B=${CAMPAIGN_DIR:-$HOME/bump-campaign}; T=${1:-3000}
snap(){ python3 - "$B" <<'PY'
import json, os, sys
db=json.load(open(os.path.join(sys.argv[1], 'store/.spack-db/index.json')))['database']['installs']
print(sum(1 for r in db.values() if r.get('installed') and r['spec']['name'] in ('llvm','rust','node-js')))
PY
}
h0=$(snap); p0=$(ls $B/logs/inflight/*.pid 2>/dev/null | wc -l); o0=$(grep -c OOM_KILL $B/logs/governor.log); start=$(date +%s)
while :; do
  sleep 60
  h=$(snap); p=$(ls $B/logs/inflight/*.pid 2>/dev/null | wc -l); o=$(grep -c OOM_KILL $B/logs/governor.log)
  [ "$h" != "$h0" ] && { echo "heavy installed: $h0 -> $h"; break; }
  [ "$p" -lt "$p0" ] && { echo "pass finished: $p0 -> $p"; break; }
  [ "$o" != "$o0" ] && { echo "OOM kill"; break; }
  [ $(( $(date +%s) - start )) -ge $T ] && { echo timeout; break; }
  p0=$p
done
date +%H:%M; uptime

#!/bin/bash
# tidy-logs.sh: keep only logs of running builds in the stage root, so `tail -f *.log` follows them.
# - log of an installed spec: delete (Spack keeps a copy in <prefix>/.spack/spack-build-out.txt.gz)
# - log of a failed or interrupted build: move to <stage root>/old/
# Only the newest log of an uninstalled build can be running: it counts as running if its stage
# path shows up in a process inside the container, or it was written to in the last 10 minutes.
B=${CAMPAIGN_DIR:-$HOME/bump-campaign}
S=$B/stage/${USER:-$(id -un)}
mkdir -p "$S/old"
CID=$(podman ps -q | head -1)
active=$(podman exec $CID sh -c 'ps -eo args' 2>/dev/null | grep -oE 'spack-stage-[a-z0-9.+_-]+-[a-z0-9]{32}' | sort -u)
python3 - "$B" "$S" "$active" <<'PY'
import json, os, re, sys, time
B, S, active = sys.argv[1], sys.argv[2], set(sys.argv[3].split())
db = json.load(open(os.path.join(B, "store/.spack-db/index.json")))["database"]["installs"]
inst = {h for h, r in db.items() if r.get("installed")}
now, deleted, moved = time.time(), 0, 0
newest = {}  # stage name -> newest log, the only one that can still be written to
for f in os.listdir(S):
    m = re.match(r"(spack-stage-.+-([a-z0-9]{32}))-[^-]+\.log$", f)
    if m and os.path.getmtime(os.path.join(S, f)) > os.path.getmtime(os.path.join(S, newest.get(m.group(1), f))):
        newest[m.group(1)] = f
    elif m:
        newest.setdefault(m.group(1), f)
for f in os.listdir(S):
    m = re.match(r"(spack-stage-.+-([a-z0-9]{32}))-[^-]+\.log$", f)
    if not m:
        continue
    p = os.path.join(S, f)
    if m.group(2) not in inst and newest[m.group(1)] == f and (m.group(1) in active or now - os.path.getmtime(p) < 600):
        continue
    if m.group(2) in inst:
        os.unlink(p); deleted += 1
    else:
        os.rename(p, os.path.join(S, "old", f)); moved += 1
print(f"tidy-logs: deleted {deleted}, moved {moved} to old/, kept {sum(f.endswith('.log') for f in os.listdir(S))}")
PY

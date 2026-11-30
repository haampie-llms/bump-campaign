#!/bin/bash
# One-screen campaign status. Use: watch -c -n5 ~/bump-campaign/runner/dash-plain.sh
B=${CAMPAIGN_DIR:-$HOME/bump-campaign}; L=$B/logs
REPO=${SPACK_PACKAGES_DIR:-$HOME/spack-packages}
BASE=${CAMPAIGN_BASE:-develop}
INTEGRATION=${CAMPAIGN_INTEGRATION:-bump/integration}
printf '\e[1m== runner\e[0m  %s\n' "$(podman ps --filter name=bump-runner --format '{{.Status}}' 2>/dev/null || echo down)"
printf '   mem %s  load %s (of %s cores)\n' \
  "$(podman stats --no-stream --format '{{.MemUsage}}' bump-runner 2>/dev/null)" \
  "$(cut -d' ' -f1-3 /proc/loadavg)" "$(nproc)"
tail -n 3 $L/runner.log 2>/dev/null | sed 's/^/   /'
printf '\e[1m== governor\e[0m (token holds / OOM kills)\n'
tail -n 3 $L/governor.log 2>/dev/null | sed 's/^/   /'
printf '\e[1m== roots\e[0m\n'
python3 - "$B/env/spack.lock" "$B/store/.spack-db/index.json" <<'PY' 2>/dev/null
import json, sys
specs = json.load(open(sys.argv[1]))["concrete_specs"]
db = json.load(open(sys.argv[2]))["database"]["installs"]
nodes = [h for h, n in specs.items() if not n.get("external")]
done = sum(1 for h in nodes if db.get(h, {}).get("installed"))
w = 40; f = int(w * done / max(len(nodes), 1))
print(f"   nodes {done}/{len(nodes)} installed ({100 * done / max(len(nodes), 1):.0f}%)  "
      f"\033[32m{'#' * f}\033[0m{'.' * (w - f)}  ({len(specs) - len(nodes)} external)")
PY
python3 - "$L/status.json" <<'PY' 2>/dev/null
import json, sys
s = json.load(open(sys.argv[1]))
for k, e in sorted(s.items()):
    if e["installed"]:
        mark = "\033[32mok  \033[0m"
    elif e.get("attempted") and e.get("failed"):
        mark = "\033[31mFAIL\033[0m"
    else:
        mark = "... "
    extra = ""
    if not e["installed"] and e.get("attempted") and e.get("failed"):
        extra = "  <- " + ", ".join(f["spec"] for f in e["failed"][:3])
    print(f"   {mark} {e['spec']:<34} {e['hash']}{extra}")
PY
printf '\e[1m== building now\e[0m\n'
f=$(ls -t $L/install-*.log 2>/dev/null | head -1); [ -n "$f" ] && sed -n 's/\r//; /^\(\x1b\[[0-9;]*m\)*\[/p' "$f" | tail -n 6 | sed 's/^/   /; s/$/\x1b[0m/'
printf '\e[1m== agent commits\e[0m (not yet integrated)\n'
cd "$REPO"
for wt in $(git worktree list --porcelain | awk '/^worktree .*(claude\/worktrees|bump-campaign\/wt)/{print $2}'); do
  br=$(git -C "$wt" rev-parse --abbrev-ref HEAD)
  pending=$(git cherry "$INTEGRATION" "$br" "$BASE" 2>/dev/null | awk '/^\+/{print $2}')
  [ -z "$pending" ] && continue
  printf '   %s\n' "$br"
  for c in $pending; do git log -1 --format='      %h %s' $c; done
done
printf '\e[1m== integration branch\e[0m\n'
git -C "$B/packages" log --format='   %h %s' "$BASE..HEAD" | head -n 15

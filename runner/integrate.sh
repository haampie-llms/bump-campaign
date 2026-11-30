#!/bin/bash
# integrate.sh <commit>... -- <spec>...
#   Cherry-pick commits onto the integration branch and add the specs as env roots, in three spack calls:
#   deconcretize the specs that are already concretized (so a fixed recipe gets a new hash), rm the
#   specs already listed, then add all of them.
set -e
B=${CAMPAIGN_DIR:-$HOME/bump-campaign}
commits=(); while [ "$1" != "--" ] && [ $# -gt 0 ]; do commits+=("$1"); shift; done; shift || true
cd $B/packages
for c in "${commits[@]}"; do git cherry-pick -x --allow-empty "$c" >/dev/null && echo "picked $c -> $(git rev-parse --short HEAD)"; done
[ $# -eq 0 ] && exit 0
eval "$(python3 - "$B/env" "$@" <<'PY'
import json, re, shlex, sys
env, specs = sys.argv[1], sys.argv[2:]
try:
    locked = {r["spec"]: r["hash"] for r in json.load(open(env + "/spack.lock"))["roots"]}
except (OSError, ValueError):
    locked = {}
block = re.search(r"^  specs:\n((?:  - .*\n)+)", open(env + "/spack.yaml").read(), re.M)
listed = {l[4:].strip().strip("'\"") for l in block.group(1).splitlines()} if block else set()
q = lambda xs: " ".join(shlex.quote(x) for x in xs)
# deconcretize by root hash: a spec string can also match non-root nodes ("matches multiple")
print("DECONC=" + shlex.quote(q(["/" + locked[s] for s in specs if s in locked])))
print("RM=" + shlex.quote(q([s for s in specs if s in listed])))
print("ADD=" + shlex.quote(q(specs)))
PY
)"
cmd=""
[ -n "$DECONC" ] && cmd+="spack -e /env deconcretize -y -a --root $DECONC 2>&1 | grep -v 'No matching' || true; "
[ -n "$RM" ] && cmd+="spack -e /env rm $RM > /dev/null; "
cmd+="spack -e /env add $ADD | grep -c Adding | sed 's/^/added: /'"
$B/runner/podman.sh -- "$cmd"

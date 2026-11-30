"""status.py pending: print hashes of env roots that are neither installed nor attempted.
status.py record ATTEMPT: mark those hashes attempted; rewrite /logs/status.json."""
import glob, json, os, sys
from spack.active_environment import active_environment
import spack.store

ATTEMPTED = "/logs/attempted.txt"
env = active_environment()
attempted = set(open(ATTEMPTED).read().split()) if os.path.exists(ATTEMPTED) else set()
roots = [(str(a), c) for a, c in env.concretized_specs()]


def installed(s):
    return bool(spack.store.STORE.db.query_local(f"/{s.dag_hash()}", installed=True))


if sys.argv[1] == "uninstalled":  # hashes from FILE that are not installed
    want = set(open(sys.argv[2]).read().split())
    for _, c in roots:
        if c.dag_hash() in want and not installed(c):
            print(c.dag_hash())
    sys.exit(0)

if sys.argv[1] == "pending":
    for _, c in roots:
        h = c.dag_hash()
        if h not in attempted and not installed(c):
            print(h)
    sys.exit(0)

# runner.sh marks hashes attempted when it launches a pass; record only reports

inflight = set()
for f in glob.glob("/logs/inflight/*.txt"):
    inflight.update(open(f).read().split())
status = {}
for a, c in roots:
    entry = {"hash": c.dag_hash()[:7], "spec": c.format("{name}@{version}"), "installed": installed(c)}
    if not entry["installed"]:
        missing = []
        for d in c.traverse(order="post"):
            if d.external or installed(d):
                continue
            logs = sorted(glob.glob(f"/stage/*/spack-stage-{d.name}-{d.version}-{d.dag_hash()}-*.log") + glob.glob(f"/stage/*/old/spack-stage-{d.name}-{d.version}-{d.dag_hash()}-*.log"), key=os.path.getmtime)[-1:]
            if logs or d is c:
                missing.append({"spec": d.format("{name}@{version}/{hash:7}"), "log": logs[0] if logs else None})
        entry["failed"] = missing
        entry["attempted"] = c.dag_hash() in attempted or c.dag_hash() in open(sys.argv[2]).read()
        entry["inflight"] = c.dag_hash() in inflight
    status[a] = entry
json.dump(status, open("/logs/status.json", "w"), indent=1)
ok = sum(e["installed"] for e in status.values())
print(f"status: {ok}/{len(status)} roots installed")

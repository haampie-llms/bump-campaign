import json, glob, os, sys, collections
base = sys.argv[1]
res = collections.defaultdict(lambda: {"stacks": set(), "root_in": set()})
for lock in glob.glob(os.path.join(base, "locks/*/jobs_scratch_dir/*/concrete_environment/spack.lock")):
    stack = lock.split("/")[-3]
    d = json.load(open(lock))
    roots = {r["hash"] for r in d["roots"]}
    for h, node in d["concrete_specs"].items():
        n = node["name"]
        if node.get("external"):
            continue
        res[n]["stacks"].add(stack)
        if h in roots:
            res[n]["root_in"].add(stack)
out = {k: {"stacks": sorted(v["stacks"]), "root_in": sorted(v["root_in"])} for k, v in res.items()}
json.dump(out, open(os.path.join(base, "ci_pkgs.json"), "w"), indent=0)
print(len(out))

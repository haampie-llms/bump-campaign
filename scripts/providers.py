import json, sys, collections
import spack.repo
repo = spack.repo.PATH
prov = collections.defaultdict(set)
for name in repo.all_package_names():
    cls = repo.get_pkg_class(name)
    for when, specs in getattr(cls, "provided", {}).items():
        for s in specs:
            prov[s.name].add(name)
json.dump({k: sorted(v) for k, v in prov.items()}, open(sys.argv[1], "w"))
print(len(prov))

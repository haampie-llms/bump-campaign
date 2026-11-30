import json, sys
import spack.repo
repo = spack.repo.PATH
out = {}
for name in repo.all_package_names():
    cls = repo.get_pkg_class(name)
    deps = set()
    for when, d in cls.dependencies.items():
        deps.update(d.keys())
    vers = []
    for v, info in cls.versions.items():
        vers.append([str(v), bool(info.get("deprecated", False))])
    out[name] = {
        "deps": sorted(deps),
        "versions": vers,
        "virtuals": sorted(str(x) for x in getattr(cls, "provided_virtual_names", lambda: [])()) if callable(getattr(cls, "provided_virtual_names", None)) else [],
        "maintainers": list(getattr(cls, "maintainers", []) or []),
        "homepage": getattr(cls, "homepage", None),
        "git": getattr(cls, "git", None),
        "url": getattr(cls, "url", None),
    }
json.dump(out, open(sys.argv[1], "w"))
print(len(out))

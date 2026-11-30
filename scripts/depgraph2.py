import json, sys
import spack.repo
repo = spack.repo.PATH
out = {}
for name in repo.all_package_names():
    cls = repo.get_pkg_class(name)
    alld, unc = set(), set()
    for when, d in cls.dependencies.items():
        w = str(when)
        for dn, dep in d.items():
            alld.add(dn)
            if w in ("", "platform=linux") and dep.depflag & 0b0011:
                unc.add(dn)
    out[name] = {"all": sorted(alld), "uncond": sorted(unc)}
json.dump(out, open(sys.argv[1], "w"))

import json, sys
import spack.repo
from spack.version import StandardVersion
repo = spack.repo.PATH
out = {}
for name in repo.all_package_names():
    cls = repo.get_pkg_class(name)
    vs = [v for v, i in cls.versions.items() if isinstance(v, StandardVersion) and not v.isdevelop()]
    nondep = [v for v in vs if not cls.versions[v].get("deprecated")]
    pref = [v for v in vs if cls.versions[v].get("preferred")]
    out[name] = {
        "pypi": getattr(cls, "pypi", None),
        "cran": getattr(cls, "cran", None),
        "newest": str(max(vs)) if vs else None,
        "newest_nondep": str(max(nondep)) if nondep else None,
        "preferred": str(pref[0]) if pref else None,
        "n_versions": len(vs),
        "n_deprecated": len(vs) - len(nondep),
    }
json.dump(out, open(sys.argv[1], "w"))

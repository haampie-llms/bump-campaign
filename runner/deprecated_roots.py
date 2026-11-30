"""Print env roots that request a now-deprecated version of any package they name with @=."""
import re
import spack.repo
from spack.active_environment import active_environment

env = active_environment()
for s in env.user_specs:
    for m in re.finditer(r"(?:^|[\s%^])([a-z0-9-]+)@=(\S+)", str(s)):
        name, ver = m.groups()
        cls = spack.repo.PATH.get_pkg_class(name)
        for v, info in cls.versions.items():
            if str(v) == ver and info.get("deprecated"):
                print(str(s))

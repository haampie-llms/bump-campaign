# Worked Example: `py-mako`

This example demonstrates the expected commit message structure, reference-style permalink evidence, and recipe diff for a security version bump. (In a real commit, always verify the `sha256` with `spack checksum`.)

## Commit Message

```text
py-mako: add v1.4.3, deprecate older versions

Every version in the recipe is affected by path traversal in
TemplateLookup (all affected ranges start at 0):

* [CVE-2026-41205, fixed in 1.3.11][1]
* [CVE-2026-44307, fixed in 1.3.12][2]
* [CVE-2026-102991, fixed in 1.4.2][3]

No dependent sets an upper bound on py-mako, so nothing is forced onto a
deprecated version.

1.4.0 raised these requirements (last 1.3.x release -> first 1.4 release),
and [1.4.3 has the same ones][10]:

* python: [>=3.8][4] -> [>=3.10][5]
* py-setuptools: [>=47][6] -> [>=77][7]
* py-markupsafe: [>=0.9.2][8] -> [>=2.0][9]

[1]: https://github.com/sqlalchemy/mako/security/advisories/GHSA-v92g-xgxw-vvmm
[2]: https://github.com/sqlalchemy/mako/security/advisories/GHSA-2h4p-vjrc-8xpq
[3]: https://github.com/sqlalchemy/mako/security/advisories/GHSA-5639-2j2p-m4mx
[4]: https://github.com/sqlalchemy/mako/blob/d4d1639222d2da4f18c32d11f32c37f172f603bd/setup.cfg#L33
[5]: https://github.com/sqlalchemy/mako/blob/94f84e3e53f34d68c4ebfdba233e5b09cf50dffe/pyproject.toml#L27
[6]: https://github.com/sqlalchemy/mako/blob/d4d1639222d2da4f18c32d11f32c37f172f603bd/pyproject.toml#L3
[7]: https://github.com/sqlalchemy/mako/blob/94f84e3e53f34d68c4ebfdba233e5b09cf50dffe/pyproject.toml#L2
[8]: https://github.com/sqlalchemy/mako/blob/d4d1639222d2da4f18c32d11f32c37f172f603bd/setup.cfg#L37
[9]: https://github.com/sqlalchemy/mako/blob/94f84e3e53f34d68c4ebfdba233e5b09cf50dffe/pyproject.toml#L28
[10]: https://github.com/sqlalchemy/mako/blob/6b833ae06fc8866b89ea7939e5d36dd71699cf05/pyproject.toml#L1-L28
```

Tags resolved to commit SHAs: `rel_1_3_12` (`d4d16392`), `rel_1_4_0` (`94f84e3e`), `rel_1_4_3` (`6b833ae0`).

## Recipe Diff

```diff
-    version("1.3.10", sha256="99579a6f...")
-    version("1.2.4", sha256="d60a3903...")
-    ...
+    version("1.4.3", sha256="cd6537fe88d5fec315c55c2f8529bc4ce7a9a352ad7db3eeaa6a66e2dd4ec37a")
+
+    with default_args(deprecated=True):
+        version("1.3.10", sha256="99579a6f...")
+        version("1.2.4", sha256="d60a3903...")
+        ...

+    depends_on("python@3.10:", when="@1.4:", type="build")
     depends_on("python@3.8:", when="@1.3:", type="build")
     depends_on("python@3.7:", when="@1.2:", type="build")
+    depends_on("py-setuptools@77:", when="@1.4:", type="build")
     depends_on("py-setuptools@47:", when="@1.2.2:", type="build")
     depends_on("py-setuptools", type="build")

+    depends_on("py-markupsafe@2:", when="@1.4:", type=("build", "run"))
     depends_on("py-markupsafe@0.9.2:", type=("build", "run"))
```

Note: `url_for_version` already handles the lowercase `mako-` sdist filename for `>= 1.3.6`, so it does not need to be changed.

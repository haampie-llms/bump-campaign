# Version-Bump Campaign Policy

This document defines how packages are prioritized, how individual bump commits are written and verified, how the containerized build loop is configured, and how changes are batched for upstream submission.

All survey data can be regenerated from a fresh checkout using the scripts in `scripts/`.

## 1. Prioritization & Package Importance

Because Spack has no install telemetry, package importance is approximated using five complementary signals:

| Signal | What it measures | Source |
| --- | --- | --- |
| `ci` | Binary cache presence: number of CI stacks whose concrete lockfile includes the package | `develop` CI generate-job artifacts |
| `ddeps` | Direct fan-in: direct dependents across all edge types (virtuals expanded to providers; `c`/`cxx`/`fortran` excluded) | Package recipes |
| `tdeps` | Hard transitive fan-in: transitive dependents over unconditional `link`/`run` edges only | Package recipes |
| `authors` | Active maintenance demand: distinct contributors to the recipe in the last 2 years (excluding bulk commits touching >5 packages) | `git log` |
| `distros` | Broader ecosystem adoption: number of Repology repositories packaging the project | Repology |

> **Note:** Transitive dependents over *all* edges are not informative because conditional dependencies create a single giant cycle that gives core libraries identical scores.

### Importance Tiers

Each package is assigned the highest tier satisfied by any of its signals:

- **T1 (Core):** `ci >= 5`, `tdeps >= 200`, `ddeps >= 100`, `authors >= 6`, or part of a bootstrap / `build_systems` stack.
- **T2 (Shipped / Used):** `ci >= 1`, `tdeps >= 20`, `ddeps >= 20`, `authors >= 3`, or `distros >= 80`.
- **T3 (Secondary):** `ddeps >= 5`, `authors >= 2`, or `distros >= 30`.
- **T4 (Long Tail):** Everything else.

### Outdatedness & Security Signals

- **Repology outdatedness** is measured as `outdated / (outdated + newest)`. Spack-only packages and rolling/dev-only projects are excluded. Be aware that Repology produces false positives (roughly 1 in 9 in T1) due to mismatched project mappings or differing version schemes (for example, readline/bash patchlevels, `libedit`, `xproto`, `gnuconfig`, `qt` vs. Qt 6, or vendor toolchains). Always verify against upstream before bumping.
- **Repology `vulnerable` flag** uses NVD CPE matching and can be noisy—it also flags packages already on the newest release when CVEs are unfixed or disputed. Only treat a package as actionable when it is both `vulnerable` *and* `outdated`, and a fixed release is confirmed upstream.
- **OSV.dev** provides accurate vulnerability data for Python (`pypi=`) and R (`cran=`) packages by querying their newest non-deprecated Spack version.

### Priority Queue (`queue.csv`)

- **P0:** Confirmed fixable security vulnerability in T1, or in T2 with `ci >= 1` or `authors >= 3`.
- **P1:** Outdated T1 packages.
- **P2:** Outdated T2 packages shipped in CI or actively maintained, plus security fixes in the rest of T2.
- **P3:** Remaining outdated T2 packages. T3 and T4 are out of scope unless pulled in as dependencies.

### Excluded Toolchains

Skip maintainer-coordinated toolchains unless their maintainers explicitly request updates: `gcc`, `llvm*`, `rust*`, `cuda`, `rocm`/`hip*`, `intel-oneapi-*`, `python`, `openmpi`/`mpich`, and `boost`. They follow their own release processes and typically have active PRs already.

## 2. Avoiding Overlap with Open PRs

- If an open upstream PR touches `packages/<pkg>/` and modifies **10 or fewer files**, treat `<pkg>` as blocked and skip it.
- Cross-cutting PRs modifying **more than 10 files** (for example, repository-wide refactors or backports) do not block a bump. Keep your diff minimal—touch only `version()` entries and new `depends_on()` lines—so rebasing remains trivial on either side.
- Re-check `gh pr list --search "<pkg> in:title"` right before starting work on a package and again before pushing, since survey snapshots go stale quickly.

## 3. Rules for a Single Bump

1. **One commit per package.**
   Use the subject format `<pkg>: add vX.Y.Z` (or `<pkg>: add vX.Y.Z, deprecate ...` when deprecating). Add only the latest release, plus the latest patch release of any older release series (such as LTS branches) that the recipe already tracks. Do not add intermediate releases.

2. **Check the recipe's existing source URLs before adding an override.**
   Start with the unchanged recipe's URL resolution for the exact target version, including any mirror mixin or `url_for_version()` method. Obtain the checksum with `spack checksum <pkg> X.Y.Z`. Check that the final recipe fetches the intended archive through its configured source URLs with the recorded checksum. Checksum discovery and an HTTP success alone can point to a different archive.

   - Add just the version and checksum when the existing resolution works. Compare archive checksums when considering a different mirror or a redirect. A release tarball and a Git tag archive can contain different files. If you switch archives, obtain the new checksum with Spack and verify the build.
   - Use a per-version `url=` for a release that needs a different source. Record why the existing recipe cannot fetch the intended archive. Retry transient download failures before adding a URL override for them.
   - For a permanent source move, consider a package-level `url` or `url_for_version()` change. Check each affected existing version against its recorded checksum and preserve version-specific exceptions for older archives as needed. Review a package-wide source migration as a recipe change, separately from version-only bumps.

3. **Back every change with permalink evidence.**
   Every recipe modification must be justified in the commit body using Markdown reference-style links (`[claim][1]` with `[1]: <permalink>` at the bottom). Pin all repository links to full commit SHAs (resolve tags with `gh api repos/<owner>/<repo>/commits/<tag> --jq .sha`) and link to the exact line numbers.

4. **Prove `when=` bounds with minimal reviewer effort.**
   A changed dependency bound needs at most three links:
   - the relevant line at the *last* tag with the old requirement,
   - the relevant line at the *first* tag with the new requirement, and
   - the relevant line at the newly added version.

   Set the `when=` bound to that first tag so a reviewer can verify it in three clicks without bisecting. Even if that intermediate version is not listed in the recipe, naming it in the bound (e.g., `@1.4:`) is fine as long as both boundary tags are linked.

5. **Provide evidence when nothing changed.**
   If dependencies did not change, link the upstream build-metadata files (`pyproject.toml`, `CMakeLists.txt`, `configure.ac`, `meson.build`, etc.) at both the old and new tags—or a GitHub compare URL between the two commit SHAs—and state which files were compared.

6. **Deprecate on security fixes or upstream EOL.**
   - Deprecate any version affected by a security fix—including upstream security advisories or release notes without a formal CVE ID—provided a fixed version remains available in the recipe, or when upstream has declared a series end-of-life.
   - Cite the advisory (GHSA, CVE, or upstream notice), the affected version range, and the published severity rating. Recording advisory IDs and severities now makes it straightforward to migrate to Spack's structured `deprecated(..., reason="vuln", severity=..., labels=[...])` syntax once `spack-packages` requires Spack v1.3.
   - Wrap three or more deprecated versions in `with default_args(deprecated=True):`.
   - **Never remove existing versions.**
   - Before deprecating, search dependent recipes for upper bounds (e.g., `depends_on("<pkg>@:X")`). If deprecating a version would force a dependent onto a deprecated version, leave that version non-deprecated and note why in the commit message.

7. **Handle `preferred=True` and forward-compatibility bounds cleanly.**
   - `preferred=True` is often a historical artifact. When touching a recipe that has one, remove it in a **separate commit** if its original reason no longer applies (check `git log -S preferred` and explain why).
   - If a bump breaks dependents, add forward-compatibility bounds for those dependents in **separate commits before the bump** in the same PR, using `depends_on("dep@:X.Y", when="@:A.B")` (colon before the version in both). Every bound requires evidence that the dependent actually breaks, not merely that it is untested.
   - Keep unrelated recipe cleanups in their own separate commits (or separate PRs) with their own evidence.

8. **Style and Python compatibility.**
   Recipes must remain compatible with Python 3.6 (no walrus operator `:=`, no `f"{x=}"`) and pass `.ci/style_check.sh develop`.

## 4. Build Verification Loop

- **Container image:** Run builds in the pinned `ghcr.io/spack/linux-gnu:<tag>` image used by Spack CI, with a Spack checkout that includes the new installer and Landlock sandbox. The image has a minimal `/usr` and provides ~170 tools via `/opt/view` on `PATH`, while intentionally omitting `perl`, `diff`, `cmp`, and `m4`.
- **Single environment:** Use one environment with `concretizer: unify: false` and `reuse: false`. Workers only run `spack add <pkg>@=X.Y.Z` (never concretize directly). A single runner process loops over concretizing new roots and launching `spack install` passes. Failures are handed back with their build logs.
- **Sandbox:** Enable Spack's Landlock sandbox (`installer: new`, `sandbox: {enable: true, allow_read: ["/"], allow_network: false, allow_write: ["/tmp", "/dev/shm"]}`). Writes are restricted to the build stage, install prefix, `$TMPDIR`, `/tmp`, and `/dev/shm`, so out-of-prefix writes and unexpected network calls fail immediately.
- **Memory management:** On hosts with limited RAM or `systemd-oomd`, use four layers of protection:
  1. **Hard container memory limit with no swap** (`--memory=<cap> --memory-swap=<cap>`, no `memory.high`). Throttling or swapping can sustain high memory pressure and cause `systemd-oomd` to kill the entire container; a hard cap ensures the kernel OOM-kills only the offending build process inside the container.
  2. **PSI-aware jobserver governor (`governor.py`).** Expose an outer jobserver via `MAKEFLAGS=--jobserver-auth=fifo:...`. The governor withholds tokens whenever cgroup `memory.pressure` (PSI) rises and returns them once pressure drops, throttling jobserver-aware tools (`make`, `ninja >= 1.13`, `cargo`).
  3. **Isolated retries for non-compliant builds.** Build systems that ignore the jobserver (such as Bazel, large LTO links, or `nvcc`) are caught by layer 1. When cgroup `memory.events` records an `oom_kill` or a build log shows `Killed signal terminated program`, retry that spec alone at `-j4`. Move packages that OOM twice onto the `HEAVY` list so they build in isolation.
  4. **Disk-backed temp space.** Point `TMPDIR` and Spack's build stage at disk rather than an in-memory `/tmp` tmpfs.

## 5. Batching & Upstream Submission

### Staging on a Fork

During the campaign, group bumps by ecosystem (up to ~10 packages per branch) and open each batch as a draft PR on your fork against your campaign base branch. Mark a fork PR ready once all its roots and selected dependents build cleanly.

Do not reference upstream `spack/spack` or `spack/spack-packages` issues or PRs (`#123`, `owner/repo#N`, or URLs) in commit messages or fork PR bodies—this avoids creating noisy cross-reference pings on upstream issues while staging.

### Bulk Upstream Submission

Once the campaign builds cleanly, cherry-pick commits onto fresh branches based on the latest completed GitLab `develop` pipeline commit (no force-pushing) and submit:

1. **One security PR** containing all security-related bumps and deprecations, plus any forward-compatibility bounds and recipe fixes they require. Designed for rebase-merge, with a concise summary, a single line describing how it was tested, and an **Advisories by severity** table.
2. **One general bumps PR** containing the remaining version bumps and their bounds, grouped together to avoid flooding the PR queue, with one commit per package for rebase-merge and a concise testing summary.
3. **Small standalone PRs** for any unrelated recipe fixes discovered along the way.

Make sure upstream PR bodies do not contain fork PR numbers (a bare `#19` will resolve to an unrelated upstream PR). After submitting upstream, close the staging fork PRs.

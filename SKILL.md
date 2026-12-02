---
name: spack-bump-campaign
description: Run a coordinated version-bump and security-update campaign on spack-packages. Surveys outdated recipes and security advisories (Repology, GHSA, OSV, NVD), updates and deprecates versions with permalink evidence, builds everything in Spack's Linux CI container under a Landlock sandbox with a memory-aware jobserver, delegates build-failure fixes, and prepares bulk upstream pull requests. Use when asked to bump outdated packages, run a CVE sweep, deprecate vulnerable versions, or update many Spack recipes at once.
---

# Spack Version-Bump & Security Campaign

A workflow and toolkit for updating large batches of recipes in `spack-packages`, verifying them in Spack's CI container environment, and submitting clean upstream pull requests.

Read [`POLICY.md`](POLICY.md) before starting. It defines the prioritization criteria, per-commit evidence rules, build environment setup, and PR submission guidelines. This file covers the day-to-day workflow, tooling, and practical lessons learned from running campaigns.

## Workspace & Tools

The runner scripts default to working in `~/bump-campaign` (override with `CAMPAIGN_DIR`). Copy the toolkit from this skill directory into your campaign workspace:

```bash
mkdir -p ~/bump-campaign
cp -r <skill-dir>/{runner,scripts,briefs,examples,POLICY.md} ~/bump-campaign/
```

### Directory Overview

| Path | Purpose |
| --- | --- |
| `scripts/` | Survey pipeline: `fetch_repology.py` (uses a generic User-Agent), `depgraph.py` / `depgraph2.py`, `ecosys.py`, `providers.py`, `ci_pkgs.py`, `osv.py` / `osv_detail.py`, and `analyze.py` (outputs `queue.csv`). |
| `runner/podman.sh` | Runs commands inside the pinned `linux-gnu` CI container with campaign bind mounts and a hard memory limit (`CONTAINER_MEMORY`, default `26g`). |
| `runner/runner.sh` | Main build loop: concretizes newly added roots and runs up to `MAXPASSES` (default `3`) overlapping `spack install` passes. |
| `runner/governor.py` | Owns the shared GNU make jobserver FIFO, withholds tokens under memory pressure (PSI), and logs OOM kills. |
| `runner/integrate.sh` | Cherry-picks fix or bump commits onto the integration branch and adds or refreshes their environment roots (`integrate.sh <commits...> -- <specs...>`). |
| `runner/sidepass.sh` | Launches an extra install pass for roots that do not depend on long-running `HEAVY` builds. Configurable via `SPACK_ARGS`, `INSTALL_ARGS`, and `SKIPFILE`. |
| `runner/requeue.sh` | Deconcretizes unbuilt roots affected by updated recipes and clears them from `attempted.txt` so the runner retries them. |
| `runner/status.py`, `runner/tidy-logs.sh`, `runner/wait-event.sh` | Tracks build status, cleans up completed build logs in the stage directory, and blocks until a heavy build finishes, a pass ends, or an OOM kill occurs. |
| `runner/dash.sh`, `runner/dash-plain.sh` | Live campaign dashboard. `dash.sh` is a Rich TUI (`--once` renders a single frame, links logs with OSC 8, reports tab progress with OSC 9;4; requires `rich`). `dash-plain.sh` is a plain-text version for `watch -c -n5`. |
| `runner/gl-locks.py`, `runner/lockdiff.py`, `runner/gl-watch.py` | Fetches and diffs GitLab CI `spack.lock` artifacts between a PR pipeline and the base `develop` pipeline. |
| `runner/spack.yaml.example` | Starting environment configuration for the build container. |
| `briefs/common-fix.md` | Handoff brief given to agents (or contributors) fixing build failures. |
| `examples/py-mako.md` | Worked example of a commit message and diff with permalink evidence. |

## Workflow

1. **Survey and build the queue** (`POLICY.md` §1–2).
   Run the survey scripts to score packages by importance, outdatedness, and security advisories, filtering out packages that already have active upstream PRs. Review the resulting `queue.csv` and confirm scope with the user before editing recipes.

2. **Bump recipes in ecosystem batches** (`POLICY.md` §3).
   Group related packages into small batches (roughly 10 packages per batch), with one fork PR branch per batch based on your campaign base branch. Write one commit per package. Parallel agents can work on separate batches in isolated git worktrees. Back every changed dependency or constraint with reference-style permalinks pinned to full commit SHAs, and verify that every `when=` range holds across all versions it covers.

   Check Spack's existing URL resolution and the archive checksum before adding a version-specific `url=`. Use the source-selection rules in [`POLICY.md` §3](POLICY.md#3-rules-for-a-single-bump) when the archive or source location changes.

3. **Build in the CI container** (`POLICY.md` §4).
   Maintain a single Spack environment with `concretizer: unify: false` containing one root per bumped package plus selected dependents (`dependent %pkg@=X`). Start `runner.sh` inside the container via `podman.sh` (it automatically launches under `governor.py`), point the user to `runner/dash.sh`, and wait for progress using `wait-event.sh` in the background rather than polling in a loop.

4. **Triage and fix failures**.
   Classify each build failure as caused by the bump, pre-existing, or an environment/sandbox issue. Delegate each failure group to a fix agent with `briefs/common-fix.md`, the relevant PR branch, and the build log path. Avoid editing the same failure yourself while an agent owns it. Review the agent's diff, fast-forward push it to the batch PR branch, run `integrate.sh`, and requeue affected roots with `requeue.sh`.

5. **Run the network pass (with user approval)**.
   Some ecosystems download dependencies during the build and cannot succeed with `allow_network: false` (see below). After confirming with the user, build those roots in a dedicated sidepass:

   ```bash
   SKIPFILE=/dev/null \
   SPACK_ARGS="-c config:sandbox:allow_network:true" \
   INSTALL_ARGS="-j 8" \
   runner/sidepass.sh
   ```

6. **Review and submit upstream** (`POLICY.md` §5).
   Mark fork PRs ready for review with an exact summary of what was built. When the user is ready to submit upstream, cherry-pick commits onto fresh branches based on the latest passing GitLab `develop` pipeline commit: one bulk security PR, one bulk version-bumps PR, and small standalone PRs for unrelated recipe fixes. Close the staging fork PRs afterward.

## Practical Notes & Gotchas

### Container & Sandbox

- **Allow `/dev/shm` in `sandbox.allow_write`.** Without write access to `/dev/shm`, CPython's `configure` check for `sem_open` fails and `_multiprocessing` is silently built without `SemLock`, causing downstream failures in packages like `py-grpcio`. Verify with:
  ```bash
  python -c "import _multiprocessing as m; print(hasattr(m, 'SemLock'))"
  ```
- **Missing vs. preinstalled host tools.** The `linux-gnu` CI image intentionally omits `perl`, `diff`, `cmp`, and `m4`—failures involving those are missing build dependencies in the recipe, not image bugs. Conversely, `/opt/view` puts ~170 tools (such as `pkg-config` and `help2man`) on `PATH`, which can mask missing build dependencies that other CI stacks catch. Before submitting bumped Autotools or Meson packages, grep their build logs for tools resolved under `/opt/view` and verify each one is declared as a build dependency.
- **Check CI lockfile diffs after opening PRs.** Use `runner/gl-locks.py`, `runner/lockdiff.py`, and `runner/gl-watch.py` to compare each CI stack's `spack.lock` against the base `develop` pipeline and catch unexpected downgrades, added/dropped packages, or variant changes.
- **Builds that require network access.** Cargo (Rust), Go, and Arrow download dependencies during the build phase and fail under `allow_network: false` (affecting `py-maturin`, `cargo-c`, `py-cryptography`, `py-rpds-py`, `librsvg`, `fzf`, `arrow`, and their dependents). Do not assign fix agents to these—handle them in the network pass.
- **Writes to `$HOME`.** Packages that write to `$HOME` during a build (e.g., npm cache, IPython config dir, Go build cache) fail inside the sandbox. These are real recipe bugs and should be fixed upstream.

### Runner & Concretization

- **Keep `concretizer: reuse: false`.** With `reuse: true`, Spack can select already-installed deprecated specs that `spack install` will subsequently refuse to install.
- **Avoid duplicate heavy builds under `unify: false`.** Different roots can pull in multiple copies of huge packages like `llvm` that differ only in build dependencies. Pin later roots to an already-installed heavy node (e.g., `^llvm/<hash>`) instead of rebuilding it.
- **Work around long builds with `sidepass.sh`.** Packages like `llvm`, `rust`, `node-js`, and `py-torch` can occupy runner passes for hours. While those are running, use `sidepass.sh` to keep building roots that do not depend on the `HEAVY` list.
- **Watch out for builds that ignore the jobserver.** Some recipes (such as `py-torch` passing `make -j<MAX_JOBS>`) spawn their own job pool instead of using the shared jobserver, which can trigger OOM kills if two run simultaneously. Build those with an explicit `INSTALL_ARGS="-j 6"` and avoid running parallel retries.
- **Stale metadata-only prefixes.** A failed build can leave behind a prefix containing `.spack/spec.json` without being registered in the Spack database. Subsequent retries then fail with a secondary `PermissionError` on `.garbage`—look above it for the original error, and remove unregistered prefixes (with no active process and a log older than 10 minutes) before retrying.
- **Check installation state in the database.** A spec is installed only if its `installed` flag is `true` in `store/.spack-db/index.json`, not merely because its prefix directory exists.
- **Overwriting specs that depend on newly deprecated versions.** `spack install --overwrite` requires allowing those specific deprecations via a config directory (`-C <dir>`) containing `packages: {<pkg>: {deprecation: {allow: [{severity: critical}]}}}`; the inline `-c` flag cannot express this structure.
- **Keep stage logs readable.** Spack leaves logs of successful builds in the stage root until the invocation exits. Run `runner/tidy-logs.sh` periodically so `tail -f *.log` follows only active builds.
- **Re-check lock hashes after root edits.** `spack install /<hash>` silently skips hashes that are no longer in `spack.lock`.

### Advisories & Citations

- **Severity lookup order.** Check sources in this order:
  1. GitHub Advisory Database (`gh api /advisories?cve_id=...`)
  2. The project's repository advisory (`gh api repos/<owner>/<repo>/security-advisories/GHSA-...`)
  3. OSV.dev
  4. NVD
  If no rating is published, write `unrated`—never invent a score. Only compute a CVSS score manually if an official vector is published.
- **Resolve tags to commit SHAs.** Tags can move or be annotated. Always resolve them with `gh api repos/<owner>/<repo>/commits/<tag> --jq .sha` before building permalinks.
- **Unreachable upstreams.** If an upstream forge (such as GNU Savannah) is unreachable, note clearly which links could not be verified.

### Git & PR Hygiene

- **Avoid force-pushing.** Ask the user before force-pushing; prefer fresh branches with cherry-picks when reorganizing commits for upstream submission.
- **Commit metadata.** Use the repository's default git identity and omit `Co-Authored-By` trailers.
- **Explicit approval for upstream PRs.** Always get explicit user confirmation before opening upstream pull requests on `spack/spack-packages`.
- **Keep updates concise.** While waiting on long builds, give the user brief status updates and avoid cluttering recipe PRs with unrelated Spack-core bug reports.

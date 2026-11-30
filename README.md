# spack-bump-campaign

An agent skill and toolkit for running coordinated version-bump and security-update campaigns on [`spack/spack-packages`](https://github.com/spack/spack-packages).

It covers the full lifecycle:

1. **Survey & prioritize** outdated packages and known vulnerabilities (Repology, OSV.dev, GitHub Advisories, NVD) weighted by CI presence, dependency fan-in, and maintainer activity.
2. **Bump & deprecate** recipes in small batches with commit-SHA permalink evidence.
3. **Build & verify** inside Spack's `linux-gnu` CI container under a Landlock sandbox, governed by a memory-pressure-aware GNU make jobserver.
4. **Triage & fix** build failures with a consistent handoff brief and live TUI dashboard.
5. **Submit** clean, rebase-mergeable upstream pull requests.

## Installation

Copy this directory into your agent's skills folder, for example:

```bash
cp -r . ~/.claude/skills/spack-bump-campaign
```

Then read [`SKILL.md`](SKILL.md) and [`POLICY.md`](POLICY.md).

## Prerequisites

- **Linux host with `podman`** (with cgroup v2 memory pressure / PSI support for `governor.py` and Landlock support for Spack's build sandbox).
- **Spack checkout** with the new installer and sandbox support, plus a checkout of `spack/spack-packages` (and your fork remote).
- **GitHub CLI (`gh`)** authenticated for checking open PRs, resolving git tags, and querying advisories.
- **Python 3** (plus [`rich`](https://github.com/Textualize/rich) for the live TUI dashboard `runner/dash.sh`).

## Configuration

The runner scripts default to `~/bump-campaign` and `~/spack-packages`. Override defaults with environment variables:

| Variable | Default | Description |
| --- | --- | --- |
| `CAMPAIGN_DIR` | `~/bump-campaign` | Campaign workspace (env, store, stage, cache, logs). |
| `SPACK_PACKAGES_DIR` | `~/spack-packages` | Local `spack-packages` checkout. |
| `SPACK_CI_IMAGE` | `ghcr.io/spack/linux-gnu:...` | Pinned CI container image used by `runner/podman.sh`. |
| `CONTAINER_MEMORY` | `26g` | Hard `--memory` and `--memory-swap` limit for the build container. |
| `JOBS` | `$(nproc)` | Total jobserver token budget for `governor.py` and `sidepass.sh`. |
| `MAXPASSES` | `3` | Maximum overlapping `spack install` passes in `runner/runner.sh`. |
| `CAMPAIGN_FORK` | *(unset)* | Fork `owner/repo` (e.g. `you/spack-packages`) shown in `runner/dash.py`. |
| `CAMPAIGN_BASE` | `develop` | Base branch for staging PRs and dashboard diffs. |
| `CAMPAIGN_INTEGRATION` | `bump/integration` | Integration branch used by `runner/integrate.sh` and the dashboard. |
| `CAMPAIGN_BRANCH_PREFIX` | `bump/` | Branch prefix filtered by `runner/dash.py` when listing staging PRs. |

## Repository Layout

- [`SKILL.md`](SKILL.md) — Skill entry point, workflow steps, and practical gotchas.
- [`POLICY.md`](POLICY.md) — Prioritization rules, commit evidence standards, build loop design, and PR batching policy.
- [`briefs/common-fix.md`](briefs/common-fix.md) — Handoff brief for fixing build failures.
- [`examples/py-mako.md`](examples/py-mako.md) — Worked example of a commit message and recipe diff.
- `scripts/` — Survey pipeline for generating `queue.csv`.
- `runner/` — Container wrapper, jobserver governor, build loop, dashboard, and CI lockfile diff tools.

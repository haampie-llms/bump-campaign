# Build-Failure Fix Brief

You are fixing one or more build failures discovered during a `spack-packages` version-bump campaign.

Each batch of bumps lives on a staging branch on `origin`. The build runner tests all bumped packages and selected dependents inside Spack's `linux-gnu` CI container (minimal `/usr`, tools from `/opt/view` on `PATH`, Landlock sandbox restricting writes to the build stage, install prefix, `/tmp`, and `/dev/shm`, with **no network access** during builds).

Your goal is to fix each assigned failure with the smallest well-justified recipe change.

## Workspace Setup

1. Create an isolated worktree from the PR branch you were assigned (adjust paths if your repos are not in `~/spack-packages` and `~/bump-campaign`):
   ```bash
   git -C ~/spack-packages fetch origin
   git -C ~/spack-packages worktree add -b <fix-branch> ~/bump-campaign/wt/<fix-branch> origin/<pr-branch>
   ```
2. Commit your changes on `<fix-branch>`. **Do not push**, do not open PRs, and do not modify other branches or worktrees—the campaign coordinator will review and cherry-pick your commits.
3. Use the repository's default git author/committer identity and do not add `Co-Authored-By` trailers.
4. Do not reference `spack/spack` or `spack/spack-packages` issues or PRs (no `#123` or links to them) in commits; link to upstream project commits, tags, and files instead.

## Guidelines for a Good Fix

- Read `POLICY.md` (especially §3 on per-bump rules and forward-compatibility bounds) and the worked commit example in `examples/py-mako.md`.
- **Back every claim with a permalink.** Use reference-style links (`[claim][1]` with `[1]: https://github.com/<org>/<repo>/blob/<full-commit-sha>/<path>#L<a>-L<b>` or a commit URL). Never link to mutable branch or tag names—resolve tags to full commit SHAs with `gh api repos/<org>/<repo>/commits/<tag> --jq .sha` or `git ls-remote`.
- **Verify every version range.** Make sure any `when=` bound holds for every version it covers.
- **Prefer fixes in this order:**
  1. An existing upstream fix—either a newer release we can add, or `patch("<upstream-commit>.patch", sha256=..., when=...)`.
  2. A forward-compatibility bound (`depends_on("foo@:X", when="@:Y")`) placed next to the dependency it constrains.
  3. A minimal recipe change (such as a missing build dependency or configure flag).
- **Keep diffs focused.** Do not reformat unrelated code.
- **Keep recipe comments concise and factual.** Explain *why* a flag or constraint is needed rather than describing how the build tool works.
- **Python 3.6 compatibility.** Avoid newer syntax such as walrus operators (`:=`) or debug f-strings (`f"{x=}"`).
- **Checksums.** Always compute checksums with Spack (network access is allowed for you on the host, just not inside container builds):
  ```bash
  cd ~/spack && source .venv/bin/activate && ./bin/spack checksum <pkg> <version>
  ```

## Verification Before Reporting

1. **Style check:**
   ```bash
   cd <worktree> && source ~/spack-packages/.venv/bin/activate && ./.ci/style_check.sh origin/<pr-branch>
   ```
   If the script requires a local `develop` branch, run `ruff format --diff` and `ruff check` on the files you modified.

2. **Concretization check:** Verify that the failing root spec concretizes with the expected versions against your worktree:
   ```bash
   cd ~/spack && source .venv/bin/activate
   ./bin/spack -c "repos:builtin:<worktree>/repos/spack_repo/builtin" spec <failing-root-spec>
   ```

3. **Container builds:** You do not need to run the full container build—the coordinator will build after integrating your fix. Reproducing a quick configure or compile check on the host is optional.

4. **Avoid broad filesystem scans** (such as `find /`); ask Spack for paths instead.

## What to Include in Your Report

When you finish, report:

- **Branch & commits:** the fix branch name, commit SHA(s), and a one-line summary of what each commit changes and why.
- **Root causes:** a one-sentence root cause for each failure, and whether it was introduced by the bump or pre-existing.
- **Gaps:** anything you could not verify or back with permalink evidence, stated plainly.

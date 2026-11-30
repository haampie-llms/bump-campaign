#!/usr/bin/env python3
"""gl-watch.py [--once] [--timeout S] PR...: watch the GitLab pipelines of spack/spack-packages PRs.

Each poll: PR head sha -> ci/gitlab-ci status -> pipeline id, then the pipeline and its child
pipelines (bridges) on gitlab.spack.io. Prints a summary and exits when a job newly fails, a
pipeline reaches a final state, or the timeout passes. State lives in gl-watch.state.json.
"""
import json, os, subprocess, sys, time, urllib.request

GL = "https://gitlab.spack.io/api/v4/projects/57"
STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gl-watch.state.json")
UA = {"User-Agent": "spack-packages-version-survey/0.1"}
FINAL = {"success", "failed", "canceled", "skipped"}


def gl(path):
    for attempt in range(3):
        try:
            req = urllib.request.Request(GL + path, headers=UA)
            return json.load(urllib.request.urlopen(req, timeout=60))
        except Exception:
            time.sleep(10)
    return None


def gh(path):
    r = subprocess.run(["gh", "api", path], capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else None


def pipeline_of(pr):
    p = gh(f"repos/spack/spack-packages/pulls/{pr}")
    if not p:
        return None, None
    st = gh(f"repos/spack/spack-packages/commits/{p['head']['sha']}/status") or {}
    for s in st.get("statuses", []):
        if s["context"] == "ci/gitlab-ci" and "/pipelines/" in (s.get("target_url") or ""):
            return int(s["target_url"].rstrip("/").split("/")[-1]), s["state"]
    return None, None


def jobs_of(pid):
    out, page = [], 1
    while True:
        js = gl(f"/pipelines/{pid}/jobs?per_page=100&page={page}&include_retried=false")
        if not js:
            break
        out += js
        if len(js) < 100:
            break
        page += 1
    return out


def snapshot(pr):
    pid, ghstate = pipeline_of(pr)
    if not pid:
        return {"pr": pr, "pipeline": None, "status": "no-pipeline"}
    p = gl(f"/pipelines/{pid}") or {}
    pids = [pid]
    for b in gl(f"/pipelines/{pid}/bridges?per_page=100") or []:
        d = b.get("downstream_pipeline") or {}
        if d.get("id"):
            pids.append(d["id"])
    counts, failed = {}, []
    for q in pids:
        for j in jobs_of(q):
            counts[j["status"]] = counts.get(j["status"], 0) + 1
            if j["status"] == "failed" and not j.get("allow_failure"):
                failed.append({"id": j["id"], "name": j["name"], "stage": j["stage"], "pipeline": q})
    return {"pr": pr, "pipeline": pid, "status": p.get("status", "?"), "github": ghstate,
            "children": len(pids) - 1, "counts": counts, "failed": failed}


def main():
    args = sys.argv[1:]
    once = "--once" in args
    timeout = 3300
    if "--timeout" in args:
        timeout = int(args[args.index("--timeout") + 1])
    if "--timeout" in args:
        del args[args.index("--timeout") : args.index("--timeout") + 2]
    prs = [a for a in args if a.isdigit()]
    old = json.load(open(STATE)) if os.path.exists(STATE) else {}
    end = time.time() + timeout
    while True:
        snap = {str(pr): snapshot(pr) for pr in prs}
        events = []
        for pr, s in snap.items():
            o = old.get(pr, {})
            if s.get("pipeline") != o.get("pipeline") and o and s.get("pipeline"):
                events.append(f"#{pr}: new pipeline {s.get('pipeline')}")
            seen = {f["id"] for f in o.get("failed", [])} if o.get("pipeline") == s.get("pipeline") else set()
            for f in s.get("failed", []):
                if f["id"] not in seen:
                    events.append(f"#{pr}: job failed: {f['name']} (job {f['id']})")
            if s.get("status") in FINAL and o.get("status") != s.get("status"):
                events.append(f"#{pr}: pipeline {s['pipeline']} {s['status']}")
        json.dump(snap, open(STATE, "w"), indent=1)
        if events or once or time.time() > end:
            print(time.strftime("%H:%M"), "events:" if events else "no events")
            for e in events:
                print("  " + e)
            for pr, s in snap.items():
                c = " ".join(f"{k}={v}" for k, v in sorted(s.get("counts", {}).items()))
                print(f"#{pr} pipeline {s.get('pipeline')} {s.get('status')} children={s.get('children')} {c}")
            return
        old = snap
        time.sleep(300)


main()

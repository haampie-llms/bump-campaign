#!/usr/bin/env python3
"""gl-locks.py <pipeline-id> <outdir>: save each stack's concrete spack.lock from a pipeline's
finished generate jobs (public artifacts on gitlab.spack.io). Prints stacks still pending."""
import io, json, os, sys, urllib.request, zipfile
from concurrent.futures import ThreadPoolExecutor

GL = "https://gitlab.spack.io/api/v4/projects/57"
UA = {"User-Agent": "spack-packages-version-survey/0.1"}
pid, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)


def get(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=300).read()


jobs = json.loads(get(f"{GL}/pipelines/{pid}/jobs?per_page=100"))
gen = [j for j in jobs if j["name"].endswith("-generate")]


def fetch(j):
    stack = j["name"][: -len("-generate")]
    dst = os.path.join(out, stack + ".lock")
    if os.path.exists(dst):
        return stack, "cached"
    if j["status"] != "success":
        return stack, j["status"]
    z = zipfile.ZipFile(io.BytesIO(get(f"{GL}/jobs/{j['id']}/artifacts")))
    names = [n for n in z.namelist() if n.endswith("concrete_environment/spack.lock")]
    if not names:
        return stack, "no-lock"
    open(dst, "wb").write(z.read(names[0]))
    return stack, "ok"


with ThreadPoolExecutor(6) as ex:
    for stack, st in ex.map(fetch, gen):
        print(f"{stack}: {st}")

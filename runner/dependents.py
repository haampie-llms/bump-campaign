#!/usr/bin/env python3
"""dependents.py pkg@=ver ... : print `dependent %pkg@=ver` roots for the dependents that CI builds
against pkg with a link/run edge (from the develop lockfiles in data/locks), skipping expensive ones.
At most 4 per package, most-built first."""
import collections, glob, json, os, sys
HEAVY = {"hipblaslt", "hipsparselt", "amdsmi", "qt", "qt-base", "openfoam", "xyce", "dd4hep", "py-torch",
         "py-tensorflow", "py-jax", "py-jaxlib", "llvm", "llvm-amdgpu", "gcc", "paraview", "vtk", "trilinos",
         "py-timm", "py-segmentation-models-pytorch", "py-torch-geometric", "py-torchgeo",
         "py-tensorflow-datasets", "py-arkouda", "hpctoolkit", "chapel", "julia", "ospray",
         "root", "sherpa", "mesa", "arrow", "rocblas", "rocsolver", "composable-kernel"}
specs = dict(a.split("@=") for a in sys.argv[1:])
edges = collections.defaultdict(lambda: collections.defaultdict(set))
B = os.environ.get("CAMPAIGN_DIR", os.path.expanduser("~/bump-campaign"))
for lock in glob.glob(os.path.join(B, "data/locks/*/jobs_scratch_dir/*/concrete_environment/spack.lock")):
    stack = lock.split("/")[-3]
    d = json.load(open(lock))["concrete_specs"]
    for n in d.values():
        for e in n.get("dependencies", []):
            dn = d.get(e["hash"], {}).get("name")
            if dn in specs and set(e.get("parameters", {}).get("deptypes", [])) & {"link", "run"}:
                edges[dn][n["name"]].add(stack)
roots = collections.OrderedDict()
for p, v in specs.items():
    ranked = sorted(((len(s), k) for k, s in edges[p].items() if k not in HEAVY and k not in specs), reverse=True)
    for _, k in ranked[:4]:
        roots.setdefault(k, []).append(f"%{p}@={v}")
for k, cs in roots.items():
    print(" ".join([k] + cs))

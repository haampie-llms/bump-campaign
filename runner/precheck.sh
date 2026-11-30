#!/bin/bash
# precheck.sh FILE: try to concretize each line of FILE (4 at a time); print OK/UNSAT per spec.
# Uses a throwaway copy of the env config so the runner's lockfile is untouched.
mkdir -p /tmpbuild/precheck
awk '/^  specs:/{print "  specs: []"; skip=1; next} skip && /^  - /{next} {skip=0; print}' /env/spack.yaml > /tmpbuild/precheck/spack.yaml
check() {
  out=$(timeout 900 spack -e /tmpbuild/precheck spec "$1" 2>&1)
  if [ $? -eq 0 ]; then echo "OK     $1"; else echo "UNSAT  $1 :: $(echo "$out" | grep -m1 -E 'Error|error' | cut -c1-160)"; fi
}
export -f check
xargs -P 4 -d '\n' -I{} bash -c 'check "$@"' _ {} < "$1"

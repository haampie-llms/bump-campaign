#!/bin/bash
# Install loop with overlapping passes, all sharing one jobserver (governor.py owns it):
# every minute, concretize new roots and launch `spack install` for roots that are neither installed,
# attempted nor in flight, as long as fewer than MAXPASSES passes are running.
# One instance only (flock on /logs/runner.lock, held by the governor). Stop with: touch ~/bump-campaign/env/STOP (running passes finish).
if [ -z "$GOVERNED" ]; then
  # Wait for any other loop to finish (a second instance, e.g. the container's PID 1 re-exec'ing
  # into this script, blocks here instead of exiting, which would stop the container).
  exec 9>/logs/runner.lock
  flock 9
  [ -e /env/STOP ] && exit 0
  export GOVERNED=1
  exec /runner/governor.py -j "${JOBS:-$(nproc)}" --log /logs/governor.log -- /runner/runner.sh  # inherits the lock
fi
MAXPASSES=${MAXPASSES:-3}
mkdir -p /logs/inflight
cd /env
while [ ! -e /env/STOP ]; do
  for f in /logs/inflight/*.pid; do  # drop finished passes
    [ -e "$f" ] || continue
    kill -0 "$(cat "$f")" 2>/dev/null || rm -f "$f" "${f%.pid}.txt"
  done
  running=$(ls /logs/inflight/*.pid 2>/dev/null | wc -l)
  if [ "$running" -lt "$MAXPASSES" ]; then
    # roots that request a version deprecated since they were queued would fail the whole concretize
    for r in $(spack -e /env python /runner/deprecated_roots.py 2>/dev/null | sort -u | tr ' ' '\001'); do
      r=$(echo "$r" | tr '\001' ' '); spack -e /env rm "$r" > /dev/null && echo "$(date -Is) removed deprecated root: $r" >> /logs/runner.log
    done
    spack -e /env concretize >> /logs/concretize.log 2>&1 || echo "$(date -Is) concretize failed" >> /logs/runner.log
    spack -e /env python /runner/status.py pending > /tmpbuild/pending 2>> /logs/runner.log
    if [ -s /tmpbuild/pending ]; then
      ts=$(date +%Y%m%dT%H%M%S)
      cp /tmpbuild/pending /logs/attempt-$ts.txt
      cp /tmpbuild/pending /logs/inflight/$ts.txt
      cat /tmpbuild/pending >> /logs/attempted.txt
      echo "$ts install $(wc -l < /tmpbuild/pending) roots (pass $((running + 1)) of max $MAXPASSES)" >> /logs/runner.log
      (
        spack --color=always -e /env install $(sed 's|^|/|' /logs/attempt-$ts.txt) > /logs/install-$ts.log 2>&1
        rm -f /logs/inflight/$ts.txt
        if grep -q "are deprecated and cannot be installed" /logs/install-$ts.log; then
          # recipes changed under a concretized pass: requeue its unbuilt roots for re-concretization
          spack -e /env python /runner/status.py uninstalled /logs/attempt-$ts.txt > /tmpbuild/requeue-$ts
          spack -e /env deconcretize -y -a --root $(sed 's|^|/|' /tmpbuild/requeue-$ts) >> /logs/runner.log 2>&1
          grep -v -x -F -f /tmpbuild/requeue-$ts /logs/attempted.txt > /tmpbuild/attempted-$ts || true
          cat /tmpbuild/attempted-$ts > /logs/attempted.txt
          echo "$(date +%Y%m%dT%H%M%S) requeued $(wc -l < /tmpbuild/requeue-$ts) roots of $ts (deprecated deps)" >> /logs/runner.log
        fi
        spack -e /env python /runner/status.py record /logs/attempt-$ts.txt >> /logs/runner.log 2>&1
      ) &
      echo $! > /logs/inflight/$ts.pid
    fi
  fi
  sleep 60
done
wait

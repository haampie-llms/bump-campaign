#!/bin/bash
# podman.sh [-d --name N] -- cmd...: run in the pinned linux-gnu CI image with the campaign mounts.
B=${CAMPAIGN_DIR:-$HOME/bump-campaign}
IMG=${SPACK_CI_IMAGE:-ghcr.io/spack/linux-gnu:2026-11-26-45857315229}
MEM=${CONTAINER_MEMORY:-26g}
extra=(); while [ "$1" != "--" ] && [ $# -gt 0 ]; do extra+=("$1"); shift; done; shift
exec podman run --rm --init --userns=keep-id "${extra[@]}" \
  --memory="$MEM" --memory-swap="$MEM" \
  -v $B/spack:/spack:ro -v $B/packages:/repo:ro -v $B/runner:/runner:ro \
  -v $B/env:/env -v $B/store:/store -v $B/cache:/cache -v $B/stage:/stage -v $B/tmp:/tmpbuild -v $B/logs:/logs \
  -e HOME=/cache/home -e SPACK_DISABLE_LOCAL_CONFIG=1 -e SPACK_USER_CACHE_PATH=/cache/user -e TMPDIR=/tmpbuild \
  -e PATH=/spack/bin:/opt/view/gcc/bin:/opt/view/bin:/usr/local/bin:/usr/bin:/bin \
  $IMG bash -c "$*"

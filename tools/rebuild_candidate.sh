#!/usr/bin/env bash
# Run from an exact checkout. Only wheel acquisition and the image pull need network access.
set -euo pipefail
revision=$(git rev-parse --verify HEAD)
test "$revision" = "${GITHUB_SHA:-$revision}"
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
mkdir "$stage/source" "$stage/wheels"
git archive "$revision" | tar -x -C "$stage/source"
cd "$stage/source"
image=$(python3 -B -S -c 'from portal.behavior_container import IMAGE; print(IMAGE)')
[[ "$image" =~ ^python:3\.12-slim@sha256:[0-9a-f]{64}$ ]]
python3 -m pip download --disable-pip-version-check --quiet --require-hashes --only-binary=:all: \
  --dest "$stage/wheels" -r requirements-rehearsal.txt
chmod -R a+rX "$stage/source" "$stage/wheels"
printf 'Candidate %s on %s\n' "$revision" "$image"
docker run --rm --platform linux/amd64 --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges --user 65534:65534 --tmpfs /tmp:rw,exec,nosuid,nodev,mode=1777,size=512m \
  --mount "type=bind,source=$stage/source,target=/source,readonly" \
  --mount "type=bind,source=$stage/wheels,target=/wheels,readonly" \
  --workdir /source --env HOME=/tmp "$image" sh -eu -c '
    python3 -m venv /tmp/venv
    /tmp/venv/bin/python3 -m pip install --no-index --no-cache-dir --quiet --only-binary=:all: \
      --find-links /wheels --require-hashes -r requirements-rehearsal.txt
    /tmp/venv/bin/python3 -m pip check
    /tmp/venv/bin/python3 -B -m tools.frozen_build
  ' | tee "$stage/result"
test "$(grep -c '^REBUILD ' "$stage/result")" -eq 1
receipt=$(grep '^REBUILD ' "$stage/result" | sha256sum | cut -d ' ' -f1)
if [[ -n "${FIRST_RECEIPT+x}" && "$receipt" != "$FIRST_RECEIPT" ]]; then
  echo 'The two frozen build receipts differ or the first is missing.' >&2
  exit 1
fi
if [[ -n "${GITHUB_OUTPUT:-}" ]]; then
  echo "receipt=$receipt" >> "$GITHUB_OUTPUT"
fi
echo "Frozen receipt $receipt"

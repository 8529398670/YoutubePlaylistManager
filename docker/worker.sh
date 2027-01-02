# The worker beside the app, which listens to videos for bad words
# (docker/Dockerfile.worker). Sourced by docker/run.sh, after docker/lib.sh.
#
# Its limits are here and not in config.yaml, which the app's container can
# write. The app works without it, so nothing in this file stops a start: what
# goes wrong is a warning.

WORKER_KEY="$( pwd )/config/worker.key"
WORKER_PORT=8200
WORKER_CPUS=4
WORKER_MEMORY=6g
# Docker's own default is 1024: everything else on the machine goes first.
WORKER_CPU_SHARES=128

# worker_image prints the image's name. Its tag is a hash of all it is made
# from, so it is built only when something in it changed.
worker_image() {
  local hash
  hash="$( { cat docker/Dockerfile.worker; find worker -type f \( -name '*.py' -o -name '*.txt' \) | LC_ALL=C sort | while read -r file; do echo "$file"; cat "$file"; done; } | git hash-object --stdin )"
  echo "${docker_image}-worker:${hash:0:16}"
}

# write_worker_key writes its address and a new token, once. The app reads
# them from the same file (app/censor/link.py).
write_worker_key() {
  if [ -d "$WORKER_KEY" ]; then
    echo "WARNING: ${WORKER_KEY} is a directory. Remove it and run this again." >&2
    return 1
  fi
  if [ ! -s "$WORKER_KEY" ]; then
    ( umask 077; echo "http://worker:${WORKER_PORT} $( od -An -N32 -tx1 /dev/urandom | tr -d ' \n' )" > "$WORKER_KEY" ) || return 1
  fi
  # As secret.key: the containers' group may read it, and nobody else.
  docker run --rm --user 0:0 -v "${WORKER_KEY}:/worker.key" --entrypoint sh "$IMAGE_ID" \
    -c "chgrp ${APP_GID} /worker.key && chmod 640 /worker.key" >/dev/null 2>&1 || true
}

# start_worker builds it if it must, replaces the container and joins the app
# to its network. That network has a way out, for YouTube and the models. No
# port is published.
start_worker() {
  local name="${docker_container}-worker" network="${docker_container}-worker" image old
  image="$( worker_image )"
  if ! docker image inspect "$image" >/dev/null 2>&1; then
    echo "Building the worker, ${image} (several minutes)..."
    if ! docker build -f docker/Dockerfile.worker -t "$image" .; then
      echo "WARNING: the worker was not built. Videos cannot be scanned for bad words." >&2
      return 0
    fi
  fi
  docker network inspect "$network" >/dev/null 2>&1 || docker network create "$network" >/dev/null || return 0
  docker rm -f "$name" >/dev/null 2>&1 || true
  echo "Starting ${name}..."
  if ! docker run -d \
    --name "$name" \
    --network "$network" \
    --network-alias worker \
    --restart "$docker_restart" \
    --stop-timeout 10 \
    --init \
    -v "${WORKER_KEY}:/app/worker.key:ro" \
    -v "${docker_container}-models:/models" \
    --read-only \
    --tmpfs "/tmp:rw,noexec,nosuid,nodev,mode=1777,size=512m" \
    --cap-drop ALL \
    --security-opt no-new-privileges:true \
    --pids-limit 512 \
    --memory "$WORKER_MEMORY" \
    --cpus "$WORKER_CPUS" \
    --cpu-shares "$WORKER_CPU_SHARES" \
    "$image" >/dev/null; then
    echo "WARNING: ${name} did not start. Videos cannot be scanned for bad words." >&2
    return 0
  fi
  # The app's way out stays Docker's own bridge, which its trusted_proxies name.
  docker network connect --gw-priority -1 "$network" "$docker_container" 2>/dev/null \
    || docker network connect "$network" "$docker_container" \
    || echo "WARNING: ${docker_container} could not join ${network}, so it cannot reach the worker." >&2
  for _ in $( seq 1 30 ); do
    if docker exec "$docker_container" python -c "import urllib.request; urllib.request.urlopen( 'http://worker:${WORKER_PORT}/health' , timeout=3 )" >/dev/null 2>&1; then
      old="$( docker image ls --format '{{.Repository}}:{{.Tag}}' "${docker_image}-worker" | grep -vxF "$image" || true )"
      [ -z "$old" ] || printf '%s\n' "$old" | xargs docker image rm >/dev/null 2>&1 || true
      return 0
    fi
    sleep 1
  done
  echo "WARNING: ${name} is not answering. Videos cannot be scanned for bad words. Its last log lines:" >&2
  docker logs --tail 20 "$name" 2>&1 | sed 's/^/         /' >&2 || true
}

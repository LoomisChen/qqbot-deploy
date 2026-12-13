#!/bin/sh
# Keep trying to obtain micuks/waylay:0.4.3 until it is present locally.
IMG="micuks/waylay:0.4.3"
MIRRORS="docker.1ms.run hub.rat.dev dockerproxy.net docker.1panel.live"

has_image() {
  docker images --format '{{.Repository}}:{{.Tag}}' | grep -qx "$IMG"
}

n=0
while true; do
  n=$((n + 1))
  if has_image; then
    echo "$(date) IMAGE_READY $IMG"
    exit 0
  fi
  echo "$(date) round $n start"
  for m in $MIRRORS; do
    echo "$(date) trying $m"
    if timeout 2400 docker pull "$m/micuks/waylay:0.4.3"; then
      docker tag "$m/micuks/waylay:0.4.3" "$IMG" && echo "$(date) TAGGED_OK" && exit 0
    fi
    echo "$(date) mirror $m did not finish, switching"
    if has_image; then
      echo "$(date) IMAGE_READY $IMG"
      exit 0
    fi
  done
  echo "$(date) all mirrors failed in round $n, backoff 60s"
  sleep 60
done

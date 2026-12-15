set -euo pipefail
for image in "$@";do
docker pull "$image"
docker save "$image" | docker exec -i fw19-local ctr -n k8s.io images import --local --platform=linux/amd64 --snapshotter=native -
done

#!/usr/bin/env bash
set -euo pipefail
docker run -d --name fw19-local --tmpfs /run --tmpfs /var/run --privileged \
 rancher/k3s:v1.32.5-k3s1 server --snapshotter=native \
 --disable=traefik,servicelb,local-storage --flannel-backend=host-gw \
 --kubelet-arg=feature-gates=KubeletInUserNamespace=true \
 --kubelet-arg=cgroup-driver=cgroupfs --kubelet-arg=fail-swap-on=false \
 --kubelet-arg=cgroups-per-qos=false --kubelet-arg=enforce-node-allocatable=

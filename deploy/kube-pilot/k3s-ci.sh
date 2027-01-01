#!/usr/bin/env bash
# Source only on a disposable GitHub-hosted Linux VM.
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted && $(uname -m) == x86_64 ]]
[[ ! -e /etc/rancher/k3s && ! -e /var/lib/rancher/k3s ]]
bin="$RUNNER_TEMP/fw-k3s"
curl -fsSL --retry 3 https://github.com/k3s-io/k3s/releases/download/v1.37.4%2Bk3s1/k3s -o "$bin"
echo "ad6b0a993104a25431e33689048daa021c446e0dbe084da22ab3efe4cea65107  $bin" | sha256sum -c -
chmod 700 "$bin"
"$bin" --version
sudo "$bin" server --disable=traefik,servicelb,metrics-server --secrets-encryption >"$RUNNER_TEMP/k3s.log" 2>&1 &
export KUBECONFIG="$RUNNER_TEMP/fw-kubeconfig"
for i in {1..90};do
  if sudo test -s /etc/rancher/k3s/k3s.yaml;then
    sudo install -o "$(id -u)" -g "$(id -g)" -m 600 /etc/rancher/k3s/k3s.yaml "$KUBECONFIG"
    if kubectl get nodes -o name 2>/dev/null | grep '^node/';then break;fi
  fi
  sleep 2
done
kubectl config rename-context default fw-k3s-isolated
kubectl wait node --all --for=condition=Ready --timeout=90s
# A Ready node can precede the K3s add-on controller and its first Deployment.
for item in local-path-provisioner coredns;do
  kubectl -n kube-system wait --for=create "deploy/$item" --timeout=120s
  kubectl -n kube-system rollout status "deploy/$item" --timeout=120s
done
kubectl get storageclass

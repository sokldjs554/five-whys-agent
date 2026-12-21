#!/usr/bin/env bash
# Only on a fresh GitHub-hosted runner. No public listener, cloud credentials or production data.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
test -c /dev/kvm
test "$(awk '/MemAvailable/{print $2}' /proc/meminfo)" -gt 9500000
test "$(df --output=avail -k . | tail -1)" -gt 11500000
mkdir vm-evidence
out=$PWD/vm-evidence
root=$PWD
work=$(mktemp -d)
cd "$work"
ssh-keygen -q -t ed25519 -N '' -f id
ssh_opts=(-i id -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile="$work/known" -o ConnectTimeout=4 -o BatchMode=yes)
remote() { local guest=$1; shift; ssh "${ssh_opts[@]}" "ubuntu@192.168.173.1$guest" "$@"; }
cleanup(){
  set +e
  for n in 0 1 2;do
    if [[ -f "$n.pid" ]];then kill "$(cat "$n.pid")";fi
  done
}
trap cleanup EXIT
url=https://cloud-images.ubuntu.com/noble/current
image=noble-server-cloudimg-amd64.img
curl -fsSL --retry 3 "$url/SHA256SUMS" -o sums
curl -fsSL --retry 3 "$url/$image" -o "$image"
awk -v n="$image" '$2==("*" n) || $2==n' sums | tee "$out/image.sha256" | sha256sum --check
kurl=https://github.com/k3s-io/k3s/releases/download/v1.33.6%2Bk3s1
curl -fsSL --retry 3 "$kurl/k3s" -o k3s
curl -fsSL --retry 3 "$kurl/sha256sum-amd64.txt" | awk '$2=="k3s" || $2=="*k3s"' | tee "$out/k3s.sha256" | sha256sum --check
sudo ip link add fwlab type bridge
sudo ip address add 192.168.173.1/24 dev fwlab
sudo ip link set fwlab up
for n in 0 1 2;do
  sudo ip tuntap add dev "fwtap$n" mode tap user "$(id -un)"
  sudo ip link set "fwtap$n" master fwlab
  sudo ip link set "fwtap$n" up
  qemu-img create -f qcow2 -F qcow2 -b "$work/$image" "$n.img" 16G
  cat >user <<EOF
#cloud-config
hostname: fw$n
ssh_pwauth: false
ssh_authorized_keys:
  - $(cat id.pub)
EOF
  cat > net <<EOF
version: 2
ethernets:
  wan:
    match:
      macaddress: "52:54:00:12:34:0$n"
    dhcp4: true
  lab:
    match:
      macaddress: "52:54:00:12:35:0$n"
    set-name: lab0
    addresses: [192.168.173.1$n/24]
EOF
  echo "instance-id: fw$n" > meta
  cloud-localds --network-config=net "$n.iso" user meta
  sudo -n runuser -u "$(id -un)" -g kvm -- qemu-system-x86_64 -accel kvm -cpu host -m 3072 -smp 2 -uuid "$(cat /proc/sys/kernel/random/uuid)" \
    -drive file="$n.img",if=virtio,format=qcow2 -drive file="$n.iso",if=virtio,format=raw,readonly=on \
    -nic "user,net=10.25.$n.0/24,model=virtio-net-pci,mac=52:54:00:12:34:0$n" \
    -nic "tap,ifname=fwtap$n,script=no,downscript=no,model=virtio-net-pci,mac=52:54:00:12:35:0$n" \
    -display none -serial "file:$n.log" -pidfile "$n.pid" -daemonize
done
for n in 0 1 2;do
  for try in {1..60};do if remote "$n" true 2>/dev/null; then break; fi; sleep 2; done
  remote "$n" 'hostname; uname -r; ip -br address show lab0; sudo cloud-init status --wait' || { tail -15 "$n.log"; exit 1; }
  remote "$n" 'sudo tee /usr/local/bin/k3s >/dev/null && sudo chmod 755 /usr/local/bin/k3s' < k3s
done
remote 0 'sudo systemd-run --unit=fw-server /usr/local/bin/k3s server --node-ip=192.168.173.10 --advertise-address=192.168.173.10 --flannel-iface=lab0 --disable=traefik,servicelb --write-kubeconfig-mode=600'
for try in {1..60};do if remote 0 'sudo k3s kubectl get nodes' 2>/dev/null; then break; fi; sleep 2; done
for n in 1 2;do
  remote 0 'sudo cat /var/lib/rancher/k3s/server/node-token' | remote "$n" 'sudo install -m 600 /dev/stdin /root/node-token'
  remote "$n" "sudo systemd-run --unit=fw-agent /usr/local/bin/k3s agent --server https://192.168.173.10:6443 --token-file /root/node-token --node-ip=192.168.173.1$n --flannel-iface=lab0"
done
for try in {1..90};do
  if [[ $(remote 0 'sudo k3s kubectl get nodes --no-headers'|awk '$2=="Ready"{n++}END{print n+0}') == 3 ]];then break;fi
  sleep 3
done
remote 0 'sudo k3s kubectl get nodes -o wide; sudo k3s kubectl get pods -A' | tee "$out/nodes.txt"
for n in 0 1 2;do
  docker save fw-api:proof fw-worker:proof fw-model:proof redis:7.4-alpine | remote "$n" 'sudo k3s ctr images import - >/dev/null'
done
cd "$root"
tar cf - experiments/v22/azure/proof.py scale/ha/lab.yaml | (cd "$work"; remote 0 'tar xf -')
cd "$work"
remote 0 'sudo k3s kubectl wait --for=condition=Ready nodes --all --timeout=100s'
sleep 20
rc=0
remote 0 'sudo python3 experiments/v22/azure/proof.py --fresh-disposable-cluster' | tee "$out/request.json" || rc=$?
remote 0 'sudo k3s kubectl -n fw-proof get pods,pvc,svc -o wide; sudo k3s kubectl -n fw-proof get events --sort-by=.lastTimestamp | tail -20' | tee "$out/cluster.txt"
exit "$rc"

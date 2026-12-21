set -euo pipefail
test "$(kubectl config current-context)" = kind-proof
mkdir -p proof
kubectl create ns fw-proof
export LAB_KEY=$(openssl rand -hex 32)
printf '::add-mask::%s\n' "$LAB_KEY"
printf '%s' "$LAB_KEY" | kubectl -n fw-proof create secret generic proof-auth --from-file=token=/dev/stdin
kubectl -n fw-proof get pods -o wide -w >proof/transitions.txt &
kubectl get nodes -w >proof/node-changes.txt &
kubectl apply -f ha/lab.yaml
curl --retry 3 -fsSL https://github.com/kubernetes-sigs/metrics-server/releases/download/v0.7.2/components.yaml -o /tmp/metrics.yaml
kubectl apply -f /tmp/metrics.yaml
kubectl -n kube-system patch deployment metrics-server --type=json -p='[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'
for d in sts/broker sts/sentinel deploy/api deploy/model deploy/worker;do kubectl -n fw-proof rollout status $d --timeout=200s;done
kubectl -n fw-proof get endpoints,pods,sts,deployments,pvc,pdb -o wide | tee proof/before.txt
if test "${LEADER_TEST:-0}" = 1;then python3 -u ha/lost_primary.py;elif test "${MAINT_TEST:-0}" = 1; then python3 -u ha/maintenance.py;elif test "${SCALE_TEST:-0}" = 1;then python3 -u ha/scaling.py;else python3 -u ha/test.py;fi

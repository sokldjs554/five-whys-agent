#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
case "${1:-}" in
  ci)
    [[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
    [[ $(kubectl config current-context) =~ ^(kind-fw-isolated|fw-k3s-isolated)$ ]]
    kubectl create namespace fw-isolated
    k=(kubectl -n fw-isolated)
    sed '/^        runAsNonRoot: true/a\        runAsUser: 1002370000\n        fsGroup: 1002370000' lab.yaml >local.yaml
    file=local.yaml;;
  sandbox)
    ns=$(oc project -q)
    host=$(oc whoami --show-server)
    console=$(oc whoami --show-console 2>/dev/null || true)
    [[ "$ns" == *-dev && ( "$host" =~ ^https://api\.[a-zA-Z0-9.-]+\.openshiftapps\.com:6443$ || "$console" =~ ^https://console-openshift-console\.apps\.[a-zA-Z0-9.-]+\.openshiftapps\.com/?$ ) ]] || { echo 'Use only a Red Hat Developer Sandbox -dev project.'; exit 2; }
    k=(oc -n "$ns")
    file=lab.yaml;;
  *) echo 'Choose ci or sandbox'; exit 2;;
esac
# Never adopt any existing resources. Stop before creating anything on collision.
existing=$("${k[@]}" get deployment/fw-lab service/fw-lab pvc/fw-lab-assets configmap/fw-lab-code --ignore-not-found -o name)
[[ -z "$existing" ]] || { echo 'Existing pilot found. Nothing changed.'; exit 1; }
"${k[@]}" create configmap fw-lab-code --from-file=prepare.sh --from-file=probe.py --from-file=../cpu-space/cpu.py --from-file=../cpu-space/menu.json
"${k[@]}" create -f "$file"
"${k[@]}" rollout status deploy/fw-lab --timeout=900s
"${k[@]}" get pods,pvc,svc -l app=fw-lab
"${k[@]}" exec deploy/fw-lab -c api -- /cache/env/bin/python /pilot/probe.py

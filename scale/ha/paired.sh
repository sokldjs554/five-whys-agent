set -euo pipefail
test "$(kubectl config current-context)" = kind-proof
python3 -m venv /tmp/clientenv
/tmp/clientenv/bin/pip install --quiet aiohttp==3.14.5 pyyaml
/tmp/clientenv/bin/python - <<'PY'
import yaml
for n,p in [('v19','cluster/lab.yaml'),('v20','ha/lab.yaml')]:
 docs=list(yaml.safe_load_all(open(p)))
 for x in docs:
  name=x['metadata']['name']
  if x['kind']=='ConfigMap':x['data'].pop('RATE',None);x['data']['LEASE_MS']='12000'
  if x['kind']=='Service' and name=='api':x['spec'].update(type='NodePort',ports=[dict(port=9090,targetPort=9090,nodePort=30090)])
  if x['kind']=='Deployment' and name!='broker':
   x['spec']['replicas']=2
   t=x['spec']['template']['spec']
   t['containers'][0]['image']='fw-'+name+(':v19' if n=='v19' and name!='model' else ':proof')
   if name=='api':t['containers'][0]['resources']['limits']['memory']='512Mi'
   if name=='worker':t['containers'][0]['resources']['requests']['cpu']='10m'
   t['topologySpreadConstraints']=[dict(maxSkew=1,topologyKey='kubernetes.io/hostname',whenUnsatisfiable='DoNotSchedule',labelSelector=dict(matchLabels=dict(app=name)))]
 yaml.safe_dump_all(docs,open('/tmp/'+n+'.yaml','w'))
PY
curl --retry 3 -fsSL https://github.com/kubernetes-sigs/metrics-server/releases/download/v0.7.2/components.yaml -o /tmp/metrics.yaml
kubectl apply -f /tmp/metrics.yaml
kubectl -n kube-system patch deployment metrics-server --type=json -p='[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'
for v in ${VERSIONS:-v19 v20}; do
 kubectl create ns fw-proof
 export LAB_KEY=$(openssl rand -hex 32)
 printf '::add-mask::%s\n' "$LAB_KEY"
 printf '%s' "$LAB_KEY" | kubectl -n fw-proof create secret generic proof-auth --from-file=token=/dev/stdin
 kubectl apply -f /tmp/$v.yaml
 for n in api model worker;do kubectl -n fw-proof rollout status deploy/$n --timeout=200s;done
 kubectl -n fw-proof get pods,sts,pvc,services -o wide >proof/$v-state.txt
 sleep 22
 if test "${CONTROL:-0}" = 1;then python3 -u ha/control.py; exit;fi
 /tmp/clientenv/bin/python -u ha/${CLIENT:-spikes}.py $v
 if test "$v" = v19;then kubectl delete namespace fw-proof --wait=true --timeout=150s;fi
done

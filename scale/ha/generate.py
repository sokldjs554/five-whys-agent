"""Generate a disposable 3-zone lab. Each hostname is one Kind container."""
import yaml,copy
from pathlib import Path
from copy import deepcopy
def doc(kind,name,spec,api='v1'):
 return dict(apiVersion=api,kind=kind,metadata=dict(name=name,namespace='fw-proof'),spec=spec)
docs=list(yaml.safe_load_all(Path("cluster/lab.yaml").read_text()))
docs[0]['data'].update(REDIS_SENTINELS=','.join(f'vote-{i}' for i in range(3)),RATE='120',LEASE_MS='10000')
extra=[]
for x in docs:
 name=x['metadata']['name']
 if x['kind']=='Service':
  if name=='broker':
   x['spec'].update(clusterIP='None',publishNotReadyAddresses=True)
   extra.append(doc('Service','sentinel',dict(clusterIP='None',publishNotReadyAddresses=True,selector=dict(app='sentinel'),ports=[dict(port=26379,targetPort=26379)])))
  if name in ['api','model']:
   z=deepcopy(x);z['metadata']['name']=name+'-peers';z['spec']['clusterIP']='None';extra.append(z)
  if name=='api':x['spec'].update(type='NodePort',ports=[dict(port=9090,targetPort=9090,nodePort=30090)])
 if x['kind']=='Deployment' and name=='broker':
  clone=deepcopy(x);clone['metadata']['name']='sentinel';extra.append(clone)
# Create ClusterIPs before StatefulSets. Service links supply IPs even when the ordinal is down.
stable=[]
for role,prefix,port in [('broker','target',6379),('sentinel','vote',26379)]:
 for i in range(3):
  selector={'statefulset.kubernetes.io/pod-name':f'{role}-{i}'}
  stable.append(doc('Service',f'{prefix}-{i}',dict(selector=selector,ports=[dict(port=port,targetPort=port)])))
docs[1:1]=stable
docs.extend(extra)
for x in list(docs):
 if x['kind']!='Deployment':continue
 a=x['metadata']['name'];spec=x['spec'];pod=spec['template']['spec'];c=pod['containers'][0]
 match=dict(matchLabels=dict(app=a));spec['selector']=match
 spec['template']['metadata']['labels']=dict(app=a)
 sticky=a in ['broker','sentinel']
 spec['replicas']=3 if sticky else 2
 if sticky:
  x['kind']='StatefulSet';spec.pop('strategy');spec.update(serviceName=a,podManagementPolicy='Parallel')
  port=6379 if a=='broker' else 26379
  c['name']=a;c['ports']=[dict(containerPort=port)]
  c['command']=['sh','-ec',Path('ha/'+a+'.sh').read_text()]
  for key in ['startupProbe','readinessProbe','livenessProbe']:c[key]['tcpSocket']['port']=port
  c['livenessProbe']['failureThreshold']=18
  pod['securityContext']=dict(fsGroup=10001)
  c['volumeMounts']=[dict(name='store',mountPath='/data')]
  spec['volumeClaimTemplates']=[dict(metadata=dict(name='store'),spec=dict(accessModes=['ReadWriteOnce'],resources=dict(requests=dict(storage='300Mi'))))]
 if a=='worker':
  c['resources']['requests']['cpu']='10m'
  pod['tolerations']=[dict(key='node.kubernetes.io/'+t,effect='NoExecute',operator='Exists',tolerationSeconds=15) for t in ('not-ready','unreachable')]
 if a=='api':c['resources']['limits']['memory']='512Mi'
 term=dict(labelSelector=match,topologyKey='kubernetes.io/hostname')
 pod['affinity']=dict(podAntiAffinity=dict(requiredDuringSchedulingIgnoredDuringExecution=[term]) if sticky else dict(preferredDuringSchedulingIgnoredDuringExecution=[dict(weight=100,podAffinityTerm=term)]))
 pod['topologySpreadConstraints']=[dict(maxSkew=1,whenUnsatisfiable='ScheduleAnyway',**term)]
 docs.append(doc('PodDisruptionBudget',a,dict(selector=match,minAvailable=2 if sticky else 1),'policy/v1'))
hpa=yaml.safe_load(Path("cluster/hpa.yaml").read_text());hpa['spec']['minReplicas']=2
with open('ha/lab.yaml','w') as f:yaml.safe_dump_all(docs,f,sort_keys=False)
Path('ha/hpa.yaml').write_text(yaml.safe_dump(hpa))

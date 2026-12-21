"""Emit manifests without secrets. Use the namespace-local throwaway password set at runtime."""
import yaml
lab='fw-proof'
def doc(api,kind,name,**kw):
    return dict(apiVersion=api,kind=kind,metadata=dict(name=name,namespace=lab),**kw)
data=dict(BIND='0.0.0.0',REDIS_HOST='broker',QWEN_SIZE='0.5',FIVEWHYS_LOCAL_ENABLED='1',
          LAB_API='http://api:9090',LAB_MODEL='http://model:9091',OPENBLAS_NUM_THREADS='1',LEASE_MS='15000',RATE='240')
docs=[doc('v1','ConfigMap','settings',data=data)]
for name,port,cpu,ram,limit,mem in [('broker',6379,'30m',64,'500m',256),('api',9090,'50m',96,'1',384),('model',9091,'500m',512,'2',1400),('worker',9092,'20m',192,'1',600)]:
    labels={'app':name}
    c=dict(name=name,image=f'fw-{name}:proof' if name!='broker' else 'redis:7.4-alpine',imagePullPolicy='Never',
        ports=[dict(containerPort=port)],envFrom=[dict(configMapRef=dict(name='settings'))],
        env=[dict(name='PORT',value=str(port))],
        resources=dict(requests=dict(cpu=cpu,memory=f'{ram}Mi'),limits=dict(cpu=limit,memory=f'{mem}Mi')),
        securityContext=dict(runAsNonRoot=True,runAsUser=10001,allowPrivilegeEscalation=False,capabilities=dict(drop=['ALL'])))
    if name!='model':
        c['env'].append(dict(name='LAB_KEY',valueFrom=dict(secretKeyRef=dict(name='proof-auth',key='token'))))
    if name=='broker':
        c['command']=['sh','-ec','exec redis-server --requirepass "$LAB_KEY" --save "" --appendonly no --maxmemory 128mb --maxmemory-policy noeviction']
    for probe in ('startup','readiness','liveness'):
        path='/health' if name=='model' else '/ready' if probe=='readiness' else '/live'
        target={'tcpSocket':{'port':port}} if name=='broker' else dict(httpGet=dict(path=path,port=port))
        c[probe+'Probe']=dict(**target,periodSeconds=3,timeoutSeconds=2,failureThreshold={'startup':60,'readiness':1,'liveness':4}[probe])
    pod=dict(automountServiceAccountToken=False,terminationGracePeriodSeconds=3,containers=[c])
    docs.extend([doc('apps/v1','Deployment',name,spec=dict(replicas=1,selector=dict(matchLabels=labels),
        template=dict(metadata=dict(labels=labels),spec=pod),strategy=dict(type='RollingUpdate',rollingUpdate=dict(maxUnavailable=0,maxSurge=1)))),
        doc('v1','Service',name,spec=dict(selector=labels,ports=[dict(port=port,targetPort=port)]))])
h=doc('autoscaling/v2','HorizontalPodAutoscaler','worker',spec=dict(scaleTargetRef=dict(apiVersion='apps/v1',kind='Deployment',name='worker'),
        minReplicas=1,maxReplicas=4,behavior=dict(scaleDown=dict(stabilizationWindowSeconds=45)),
        metrics=[dict(type='Resource',resource=dict(name='cpu',target=dict(type='Utilization',averageUtilization=75)))]))
for name,objs in [('lab',docs),('hpa',[h])]:
    with open('cluster/'+name+'.yaml','w') as f:yaml.safe_dump_all(objs,f,sort_keys=False)

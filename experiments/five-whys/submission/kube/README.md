# Kubernetes 실험에서 확인된 경계

실험일은 2026-12-15 UTC다. 실제 K3s v1.32.5+k3s1, 단일 노드, rootless Docker 29.9.2, cgroup v2다. 운영 사이트와 분리했고 클라우드 자원을 결제하지 않았다.

**노드는 Ready였고 애플리케이션 Pod는 준비되지 않았다.** [클러스터 응답](../results/kube.log)과 [기동 실패](../results/k3s-startup.log)를 보존했다.

| 항목 | 관찰 결과 |
|---|---|
| 기동 | 첫 시도는 /dev/kmsg 부재, 두 번째는 kubepods cgroup 생성 거부, 세 번째는 VXLAN 미지원으로 중단됐다. 별도의 제어면 단독 기동에서는 노드가 없었다. |
| 등록 | 사용자 네임스페이스용 kubelet 옵션과 host-gw를 사용해 단일 노드가 Ready가 됐다. 설치 중 레지스트리 인증서 오류가 있어 Docker로 가져온 pause, CoreDNS, metrics-server 이미지를 로컬 containerd에 전달했다. |
| 실제 API 요청 | fw19 네임스페이스와 Deployment 3개, ClusterIP Service 3개, ConfigMap, 임시 Secret, HPA가 만들어졌다. 애플리케이션용 키는 실행 중에만 생성했다. |
| 복제와 대체 | 워커 목표 1 → 3, 3개 Pod가 실제 노드에 배정됐다. 하나를 삭제한 뒤 ReplicaSet이 다른 이름의 Pod를 만들었다. |
| 실행 실패 | runc에서 /sys/fs/cgroup/k8s.io 생성 권한이 없어 Pod sandbox 생성에 실패했다. 초기 시스템 Pod부터 같은 문제였다. 애플리케이션 이미지 빌드와 반입은 진행하지 않았다. |
| 미검증 | 실행 중인 워커 확장, Pod 복구 시간, Service 통신, Secret 주입, probe 동작, 자원 제한 강제, HPA 자동 확장은 검증되지 않았다. HPA의 CPU 표시는 unknown이었다. 세 Service 모두 사용 가능한 엔드포인트가 없었다. |

## 세 프로세스 통합 검사

[실행 코드](local.py)와 [실측값](../results/process.jsonl)을 확인할 수 있다. Linux에서 API, Python 워커, llama.cpp를 서로 다른 로컬 프로세스로 실행했다. 임시 키가 없는 요청은 403이었다. 첫 실제 Qwen 조사 후 워커 프로세스를 종료하고 새 프로세스를 시작했다. 전후 각각 1회 모델 호출과 3개 인용을 확인했다. Kubernetes가 수행한 자동 복구로 계산하지 않는다. API는 메모리 DB를 사용하므로 운영용으로 사용할 수 없다.

## 별도 클러스터에서 확인할 경우

[실습 안내](../PRACTICE.md)의 Linux 준비를 마친 뒤 submission 디렉터리에서 실행한다. cluster.sh는 전용 시험용 Docker 환경에서만 실행한다. 중첩 K3s용 privileged 컨테이너가 만들어지고 호스트 데이터 경로는 마운트하지 않는다. 기존 동명 컨테이너가 있으면 중단한다. Docker 엔진에 위임된 cgroup과 충분한 공간이 필요하다.

```bash
bash kube/cluster.sh
docker exec fw19-local kubectl get nodes
docker exec fw19-local kubectl get pods -A
# 시스템 Pod가 실행 가능한 환경에서만 아래 빌드와 이미지 반입을 진행한다.
bash kube/images.sh
bash kube/control.sh
docker exec fw19-local kubectl -n fw19 get deploy,pods,svc,endpoints,hpa
docker exec fw19-local kubectl -n fw19 describe deployment worker
docker exec fw19-local kubectl -n fw19 get events --sort-by=.lastTimestamp
```

현재 실험에서는 cluster.sh와 control.sh에 있는 절차를 실제 실행했다. 중간에 [레지스트리 이미지 반입](import.sh)을 실행했다. [이미지 빌드](images.sh)와 [Dockerfile](Dockerfile)은 다른 호스트에서 후속 확인할 수 있게 남겼으며 실행 증거에 포함되지 않는다. [배포 설정](lab.yaml)은 외부 노출 없는 단일 실험용 네임스페이스 전용이다. 설정상 모델은 2슬롯이다. HPA의 상한이 4여도 API의 동시 처리 제한은 그대로 2다. 노드, Pod, 실제 호출의 상태를 따로 확인해야 한다. 실험에 사용한 임시 클러스터는 종료하고 삭제했다.

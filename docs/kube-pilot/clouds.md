# 무료 Kubernetes 후보를 고른 기준

공개 데모와 별개로 x86-64 CPU에서 Qwen2.5 0.5B를 실행한다. 관리 요금만 면제되는 서비스는 0원 호스팅으로 분류하지 않았다. 계정에 실제 표시된 무료 잔액과 리전별 가용성은 로그인 후 확인해야 한다. 유료 전환이나 카드 등록은 진행하지 않았다.

| 후보와 공식 조건 | 판단 |
|---|---|
| [Red Hat Developer Sandbox](https://developers.redhat.com/developer-sandbox/faq) | 계정과 전화 인증 필요. 카드 없이 공유 OpenShift에서 30일 실습 가능. 연속 12시간이 지난 Pod는 삭제된다. 실습 결과를 만료 전에 내보내고 무중단 운영을 가정하지 않는다. |
| [AWS Free account plan](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/free-tier-plans.html) + [EC2](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/ec2-free-tier-usage.html) + K3s | 신규 Free 계정은 가입 크레딧 100달러, 추가 활동 포함 최대 200달러. 6개월 또는 잔액 소진 중 빠른 시점에 종료. 계정에서 무료 대상인 x86 VM과 디스크만 검토한다. Paid 플랜, Organizations 편입 등 자동 전환 조건은 제외한다. |
| [Google Cloud 체험](https://cloud.google.com/free/docs/free-cloud-features) + [GKE](https://cloud.google.com/kubernetes-engine/pricing) | 신규 적격 계정은 90일간 300달러. 결제 정보와 체험 제한, 리전 및 할당량 확인이 필요하다. 월 74.40달러 GKE 무료 혜택은 특정 클러스터의 관리 요금에 한정된다. 컴퓨팅·디스크·네트워크는 따로 계산한다. |
| [Azure 일반 무료 계정](https://azure.microsoft.com/en-us/pricing/purchase-options/azure-account) + [AKS](https://azure.microsoft.com/en-us/pricing/details/kubernetes-service/) | 학생 프로그램과 별도로 신규 적격 계정에 30일 200달러 체험이 있다. AKS Free는 제어 영역만 무료이며 VM 등에 비용이 발생한다. |
| [Oracle](https://www.oracle.com/cloud/free/faq/) | 기존 계정 접근 및 가용 용량 미확인. 현재 llama.cpp 바이너리는 AMD64 전용이므로 Ampere ARM으로 옮기려면 별도 빌드와 재검증이 필요하다. |
| [Amazon EKS](https://aws.amazon.com/eks/pricing/) | 표준 지원 관리 요금만 시간당 0.10달러, 30일 72달러. 워커·디스크·공인 IPv4 별도. Free 계정에서 EKS가 허용된다고 가정하지 않는다. |
| [Civo](https://www.civo.com/pricing) · [DOKS](https://www.digitalocean.com/pricing/kubernetes) · [Vultr](https://www.vultr.com/kubernetes/) · [OVHcloud](https://www.ovhcloud.com/en/public-cloud/kubernetes/) · [Scaleway](https://www.scaleway.com/en/pricing/containers/) | 무료 제어 영역 또는 기본 플랜이 있다. CPU 노드와 볼륨까지 장기 무료라는 근거를 찾지 못했다. |
| [Akamai LKE](https://www.linode.com/products/kubernetes/) · [IBM Cloud](https://www.ibm.com/products/kubernetes-service/pricing) | 지금 새 계정에서 워커를 포함한 무료 클러스터 생성이 가능하다고 확인할 수 없었다. |
| [KubeHub](https://kubehub.io/) · [Okteto](https://www.okteto.com/free-tier/) · [vCluster](https://vcluster.com/free) | 별도 노드나 기존 클러스터가 필요하다. 여유 Linux 장비가 있으면 자체 K3s도 검토할 수 있다. |
| [GitHub Actions](https://docs.github.com/en/billing/concepts/product-billing/github-actions) | 공개 저장소의 표준 호스팅 러너에서 임시 검증에만 사용한다. 외부 서비스 호스팅에 쓰지 않는다. |

## 장기 운영 전 확인

- [K3s 서버 최소 요구량](https://docs.k3s.io/installation/requirements)은 2코어와 2GB RAM이며 앱 사용량은 별도다. [GCP e2-micro](https://cloud.google.com/compute/docs/general-purpose-machines)는 1GB라 이 구성에 부족하다. 단일 VM은 x86-64 2 vCPU, RAM 4GB 이상에서 시작해 실측 후 결정한다.
- 리전, 공인 IP, 인터넷 전송, 스토리지, 로그, 스냅샷, 부하분산기 비용까지 확인한다. 예산 알림만으로 과금을 차단할 수 없다. 무료 플랜이 없거나 유료 전환이 필요하면 생성 전에 중단한다.
- 실습 VM과 무료 체험은 운영 SLA가 없다. 외부 사용을 열기 전 인증, HTTPS, 요청 제한, 네트워크 정책, 보존 및 삭제 정책을 별도로 검증한다. 실습용 서비스는 ClusterIP로 유지한다.

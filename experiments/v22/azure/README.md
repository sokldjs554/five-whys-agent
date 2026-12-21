# Azure 사전 점검과 K3s 실행 판정

**계정 확인 전에는 리소스를 만들지 않는다.** 현재 Azure 구독·잔여 크레딧·실제 VM과 K3s 실행은 미확인이다. 셸 명령 구성은 모의 CLI로, 검사 조건은 로컬 테스트로 확인했다.

## 가입 후 할 일

1. [Azure Portal](https://portal.azure.com/)에서 구독으로 이동해 사용하려는 구독이 활성 상태인지 확인한다. 학생용, 무료 평가판, 종량제 여부를 확인하고 비용 관리에서 남은 크레딧과 만료일을 확인한다. 결제 전환이나 지출 제한 해제는 필요 없다.
2. 로컬 Azure CLI 또는 Bash Cloud Shell에서 저장소 루트를 열고 아래 명령을 실행한다. Cloud Shell에서 스토리지 생성이 필요하면 중단하고 스토리지 없이 시작할 수 있는 옵션을 확인한다. 로그인 정보, 구독 ID, 액세스 키를 제출 자료에 포함하지 않는다.

```bash
bash experiments/v22/azure/preflight.sh
```

3. 두 공급자의 Registered 상태, 지역 총 잔여 코어와 B 시리즈 잔여 코어 각각 6개 이상, 한국 중부의 Standard_B2s 제한 사항을 확인한다. 빈 SKU 목록이나 누락된 quota는 미확인으로 처리한다. 조회 결과만으로 실제 재고와 무료 사용 여부가 보장되지 않는다.

[Azure Retail Prices API](https://prices.azure.com/api/retail/prices?%24filter=armRegionName%20eq%20%27koreacentral%27%20and%20armSkuName%20eq%20%27Standard_B2s%27)의 Linux 일반 종량제 조회값으로 시간당 USD 0.052 × 3대 × 2시간 = USD 0.312다. 디스크, 아웃바운드 연결, IP, 세금과 초과 실행은 별도다. GPU VM은 포함하지 않는다. 비용 승인 전 배포를 실행하지 않는다.

## 이후 승인된 일회용 클러스터에서만 실행

사전 조건은 격리된 Linux x86-64 K3s 서버 1대와 에이전트 2대, 기본 local-path 스토리지, 사설 노드 통신, 외부 인바운드 차단이다. VM 생성·가입은 자동화하지 않았다. [Kind용 합성 실험](../../../scale/ha/build.sh)의 고정 커밋과 Qwen GGUF를 사용한다. 공개 V21 워커와 버전이 다르다. 원본 이미지 체크섬 검증 실패 시 중단한다.

```bash
# 격리된 Linux Docker 빌더에서 실행. 이력 전체가 있는 저장소가 필요하다.
cd scale
sed '/^kind load docker-image /d' ha/build.sh | bash
docker save -o /tmp/fw-lab.tar fw-api:proof fw-worker:proof fw-model:proof redis:7.4-alpine
sha256sum /tmp/fw-lab.tar
# 비공개 경로로 각 노드에 복사하고 위 해시를 대조한다.
sudo k3s ctr images import /tmp/fw-lab.tar
# 세 노드 모두 import를 마친 뒤 K3s 서버의 저장소 루트에서 한 번 실행한다.
sudo python3 experiments/v22/azure/proof.py --fresh-disposable-cluster
```

검사기는 노드 세 개의 Ready 상태와 서로 다른 VM UUID, 이미지, 네임스페이스 신규 생성, 모든 롤아웃, 노드 분산을 요구한다. 기존 API NodePort를 ClusterIP로 바꾼다. 같은 키로 두 번 제출해 중복 응답, 모델 호출 1회, 생성 토큰, 504와 로그·배포 인용, 결과 저장 1회를 확인한다. 서로 다른 VM UUID만으로 별도 물리 호스트를 증명할 수 없다. Azure 리소스 배치도 따로 확인한다.

스크립트는 기존 네임스페이스를 인수하거나 리소스를 삭제하지 않는다. 실험 시작 전에 종료 시각을 정하고, 실패해도 전용 리소스 그룹에서 이번 실험으로 생성한 항목만 확인해 정리한다. VM 중지만으로 디스크나 IP 비용이 사라지지 않는다.

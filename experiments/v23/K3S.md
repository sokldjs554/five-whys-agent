# K3s · 세 Linux 가상머신에서 장애 조사

[첫 성공 실행](https://github.com/sokldjs554/five-whys-agent/actions/runs/50739718845) · [노드와 Pod, 응답, 초기 경고 발췌](results/k3s-50739718845.txt) · [워크플로](../../.github/workflows/v23-vm.yml) · [VM 생성·실험](vm/guests.sh) · [검증기](../v22/azure/proof.py)

GitHub 호스팅 Ubuntu 24.04 러너 한 대에 KVM 가상머신 세 대를 만들었다. 각 VM은 자체 커널과 시스템 UUID, 디스크, 가상 네트워크 인터페이스를 가진다. 물리 호스트와 자원은 공유한다. 클라우드 사업자가 따로 제공하는 세 인스턴스, 가용 영역 간 장애, 외부 트래픽 처리, 장기 운영은 이번 실험에서 다루지 않았다.

```mermaid
flowchart TB
 subgraph host["GitHub Actions · Ubuntu 24.04 러너 1대"]
  fw0["fw0 · K3s server · 192.168.173.10"]
  fw1["fw1 · K3s agent · 192.168.173.11"]
  fw2["fw2 · K3s agent · 192.168.173.12"]
  bridge["fwlab · TAP 브리지"]
  fw0 --- bridge
  fw1 --- bridge
  fw2 --- bridge
 end
 subgraph app["fw-proof · 세 VM에 분산"]
  api["ClusterIP API ×2"] --> redis["Streams · Redis ×3"]
  sentinel["Sentinel ×3"] --> redis
  redis --> worker["Python 워커 ×2"]
  worker --> model["llama.cpp Qwen ×2"]
 end
 fw0 --> api
```

## 실행 기준

- VM별 2 vCPU, 3,072 MiB, Ubuntu 24.04 클라우드 이미지, K3s v1.33.6+k3s1이다. 다운로드한 이미지와 K3s의 SHA256을 배포처 목록과 대조한다. Ubuntu current와 일부 컨테이너 태그는 이후 바뀔 수 있다.
- [빌드](../../scale/ha/build.sh)에서 고정한 과거의 합성 부하 실험용 에이전트와 Qwen2.5-0.5B-Instruct를 사용한다. V23 도구 선택 실험과 공개 V21은 별도다. 각 VM의 containerd로 이미지를 가져온 뒤 K3s가 보고한 이미지, UUID, Ready, 세 노드의 Pod 배치를 검사한다.
- [리소스 정의](../../scale/ha/lab.yaml)의 외부 NodePort를 제거하고 내부 ClusterIP로만 접근한다. 러너에서 생성한 일회용 키만 쓴다. 운영 DB와 공개 서비스에 요청을 보내지 않는다.
- 같은 합성 504 장애 요청을 같은 ID로 두 번 보낸다. 최초 202, 중복 응답, answered, 실제 모델 호출 1회, 양수 토큰 수, 결과 저장 1회, 로그와 배포 인용 및 504 문구를 검증한다. 다른 질문의 답변 품질이나 모든 장애에서 중복이 없음을 보장하지 않는다.

## 실패와 재검증

1. [최초 실패](https://github.com/sokldjs554/five-whys-agent/actions/runs/50739377304)에서 그룹 전환이 암호 입력을 기다렸다. GitHub 호스팅 러너의 비대화식 sudo와 runuser로 러너 사용자의 KVM 그룹을 선택했다.
2. [첫 성공](https://github.com/sokldjs554/five-whys-agent/actions/runs/50739718845)에서 세 노드가 Ready였다. 앱 Pod 12개 모두 1/1 Running이고 스냅샷에서 재시작 0회, PVC 6개가 Bound였다. 초기 연결 거부와 503이 있었고 준비 후 정상화했다. fw2 워커가 로그·배포·보고서를 인용하고 4토큰을 생성했다. 애플리케이션 기록은 1,769ms이며 모델 호출과 저장이 각 1회였다.
3. [장애 실험 첫 시도](https://github.com/sokldjs554/five-whys-agent/actions/runs/50740845359)에서 Ready 후 20초가 지나도 노드의 images 필드가 없어 Pod 배포 전에 중단됐다. 세 노드의 실제 이미지 목록을 기다리는 검사를 추가했다.
4. [보고 주기 변경 시도](https://github.com/sokldjs554/five-whys-agent/actions/runs/50741577019)에서 kubelet에 node-status-report-frequency를 인자로 추가한 뒤 K3s API 연결이 거절됐다. 당시 서버 저널이 없어 종료 이유를 확정할 수는 없다. 기본 설정으로 되돌리고 이미지 목록 확인을 유지했다. 서버 프로세스가 종료되면 빠르게 실패하도록 바꿨다.

## 재현 방법

공개 저장소의 [Actions](https://github.com/sokldjs554/five-whys-agent/actions/workflows/v23-vm.yml)에서 **Run workflow → main**을 선택한다. 일반 main 변경에는 자동 실행하지 않는다. 수동 실험 전용 브랜치 proof/v23-kvm에서는 워크플로와 vm 폴더 변경에만 반응한다. 테스트는 KVM을 지원하는 일회성 GitHub 호스팅 러너에서만 실행한다. 가용 메모리 9,500,000 KiB, 빈 디스크 11,500,000 KiB 초과가 필요하다. 실행 한도는 32분이며 vm-evidence 아티팩트는 14일 동안 보관한다. 실행 종료 시 해당 실험의 VM을 정리한다.

### 장애 판정 기준

워커가 있는 에이전트 VM 한 대의 QEMU 프로세스를 일시정지하고 Ready가 Unknown 또는 False가 되기까지 측정한다. 4초 뒤 내부 조사 하나를 시도한다. 45초 내 검증 응답을 못 받으면 unconfirmed로 기록한다. 재개한 시점부터 노드 Ready, 앱 Pod 12개 Ready, 새 조사 결과 검증까지를 각각 초 단위로 측정한다. 세 시간은 누적 경과 시간이다. 노드의 이상 감지 시간을 서비스 중단 시간으로 해석할 수 없다. 응답을 확인하지 못한 요청의 저장 여부는 단정하지 않는다.

## 워커 VM 정지와 복귀 실측

[성공 실행 50742578446](https://github.com/sokldjs554/five-whys-agent/actions/runs/50742578446) · [실행 코드 23f626d](https://github.com/sokldjs554/five-whys-agent/tree/23f626df2c597af5b3c49859430b75dc027a9952/experiments/v23/vm) · [노드, Pod, 응답 원본 발췌](results/k3s-50742578446.txt)

세 번째 VM의 이미지 수가 0으로 보고된 두 차례의 대기 후에 필수 이미지가 모두 확인됐다. 최초 요청은 1,884ms였다. fw2를 세 번 정지했고 매회 Unknown을 관측했다. 정지 중 세 요청은 모두 fw0의 워커가 처리했다. 재개 후 첫 회는 복귀한 fw2 워커, 나머지 두 회는 fw0 워커가 처리했다.

| 회차 | 정지 → Unknown | 정지 중 조사 | 재개 → 노드 Ready | 재개 → 12 Pod Ready | 재개 → 새 응답 확인 | 새 조사 |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 53초 | 944ms | 10초 | 11초 | 13초 | 895ms |
| 2 | 48초 | 220ms | 10초 | 11초 | 12초 | 215ms |
| 3 | 51초 | 199ms | 11초 | 12초 | 13초 | 234ms |

밀리초 단위 값은 앱의 ms 필드다. 최초 1건, 정지 중 3건, 복귀 후 3건은 각각 같은 ID를 두 번 제출했고 7건 모두 1회 호출과 1회 결과 저장을 확인했다. 세 인용 근거와 504 검증도 통과했다. 응답 누락이나 중복 저장은 이 표본에서 관측되지 않았다. 이미 실행 중인 작업을 중단해 다른 워커가 회수하는 실험, 연속 가용성 측정, 물리 호스트 장애, Redis 무손실 보장은 이 결과로 판단할 수 없다.

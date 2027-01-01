# 합성 장애 조사와 Pod 교체 결과

[설치 안내](README.md) · [실행 로그 발췌](actions.json) · [검산 코드](verify.py) · [검증한 배포 커밋](https://github.com/sokldjs554/five-whys-agent/commit/a1b1d85942288bfe8e25479d0f4eae0cda7cecf4)

GitHub Actions 공개 저장소의 일회성 Ubuntu 24.04 VM에서 실행했다. Kind는 컨테이너 노드 1개, K3s는 별도 VM에 직접 설치한 단일 노드다. 각 실행에서 같은 합성 게이트웨이 장애를 1회 조사하고 완료된 뒤 Pod를 삭제했다. 새 Pod에서 같은 질문으로 새로운 조사를 1회 수행했다. 실제 참여자나 공개 웹을 사용하지 않았다.

| 실행 | 앱 배포 초 | 첫 조사 ms | 복구 후 조사 ms | 삭제 시작부터 Ready 초 | 삭제 시작부터 재조사 검증 초 |
|---|---:|---:|---:|---:|---:|
| [Kind 1](https://github.com/sokldjs554/five-whys-agent/actions/runs/53133792725/job/164536001863) |46.62|1718|1498|5|7|
| [Kind 2](https://github.com/sokldjs554/five-whys-agent/actions/runs/53134116735/job/164537007306) |56.78|2748|1825|5|7|
| [K3s 1](https://github.com/sokldjs554/five-whys-agent/actions/runs/53134116735/job/164537007552) |스토리지 대기 실패|—|—|—|—|
| [K3s 2](https://github.com/sokldjs554/five-whys-agent/actions/runs/53134210925/job/164537308964) |47.55|2871|2535|5|8|
| [Kind 3](https://github.com/sokldjs554/five-whys-agent/actions/runs/53134210925/job/164537309281) |48.56|2139|1851|4|6|

K3s 첫 시도에서는 노드가 Ready가 된 직후 local-path-provisioner가 아직 생성되지 않아 NotFound가 발생했다. 스토리지와 CoreDNS Deployment 생성 및 준비를 순서대로 기다린 뒤 새 VM에서 통과했다. 앱 배포 시간은 fw-lab Deployment 생성 로그부터 해당 Deployment의 첫 rollout 완료 로그까지로 계산했다. 클러스터 구성 시간은 제외했다. 조사 시간은 클러스터 내부에서 Service를 통해 POST 후 결과를 검증하기까지이며 모델 준비 이후의 값이다. 복구 구간은 셸 SECONDS로 측정한 정수 초 근사치다.

성공한 네 환경에서 총 8회 Qwen2.5-0.5B-Instruct를 실제로 한 번씩 호출했다. 매번 Redis Streams 사용, MCP 응답 검증 3건, 답변 완료, 로그·배포·보고서 인용 ID 일치를 확인했다. 교체 후에는 부팅 ID 변경과 모델 캐시 재사용을 확인했다. 답변 전문의 동일성 또는 일반적인 정답률을 측정한 실험은 아니다.

실제 OpenShift, 상시 가동, 무중단 전환, 대규모 부하, 처리 중 작업 복구, 사용자 데이터 영속성은 이 실험 범위에서 제외했다. PVC에는 모델과 코드만 남긴다. 작업 완료 후 VM이 회수된다.

로그에서 추출한 지표와 검사 조건은 아래 명령으로 다시 확인한다.

```bash
python3 docs/kube-pilot/verify.py
```

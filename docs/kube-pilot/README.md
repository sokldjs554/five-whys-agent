# Five Whys AI · 무료 Kubernetes 격리 검증

[환경별 요금과 제한](clouds.md) · [실행 증거](results.md) · [배포 코드](../../deploy/kube-pilot) · [GitHub Actions 정의](../../.github/workflows/fw-isolated.yml)

개인 계정의 실습용 OpenShift와 일회성 CI를 구분한다. 공개 운영 웹의 DNS·D1·Redis·Render·GPU Space를 연결하지 않는다. 기존 CPU Space의 **V21 워커 코어**와 합성 시나리오 어댑터를 사용한다. 웹 UI 전체나 참여자 데이터, 후속 GPU 경로는 복제하지 않는다.

```text
OpenShift 프로젝트 또는 일회성 CI 네임스페이스
  검증 스크립트 → ClusterIP fw-lab:7860 → 단일 Pod
    ├─ FastAPI · LangGraph · MCP · llama.cpp + Qwen2.5-0.5B-Instruct
    ├─ 127.0.0.1 Redis Streams (임시, 외부 포트 없음)
    └─ 3 GiB PVC (코드, 의존성, 모델 캐시 전용)
```

공개 Route, LoadBalancer, 외부 작업 큐, 사용자별 기록 저장 기능은 없다. 질문은 사전 정의한 합성 사례만 허용한다. init 컨테이너가 공개 저장소와 PyPI, Hugging Face에서 자산을 받는다. 앱 입력 파일 74개와 모델·llama.cpp 다운로드 체크섬을 검사한다. 실행 컨테이너는 PVC를 읽기 전용으로 마운트한다. 서비스 계정 토큰을 마운트하지 않는다. 임의의 non-root UID, 읽기 전용 루트 파일시스템, 기본 seccomp, 전체 Linux capability 제거를 적용한다.

## Red Hat에서 처음 배포

1. [Sandbox](https://developers.redhat.com/developer-sandbox)에서 무료 시작을 누른 후 직접 로그인하고 전화 인증을 마친다. 결제수단은 필요 없다.
2. [OpenShift 웹 콘솔의 우측 상단 터미널](https://developers.redhat.com/learning/learn:openshift:foundations-openshift/resource/resources:use-terminal-window-within-red-hat-openshift-web-console)을 연다. 개인 Sandbox의 새 `-dev` 프로젝트를 선택한다. 기존 서비스를 운영하는 프로젝트에서는 실행하지 않는다.
3. 아래 블록을 한 번 실행한다. [고정 커밋](https://github.com/sokldjs554/five-whys-agent/tree/a1b1d85942288bfe8e25479d0f4eae0cda7cecf4/deploy/kube-pilot)의 배포 디렉터리 두 개만 추출한다. 기존 동명 리소스가 있거나 서버를 확인할 수 없으면 설치 전에 중단한다.

```bash
(
  set -euo pipefail
  cd "$(mktemp -d)"
  rev=a1b1d85942288bfe8e25479d0f4eae0cda7cecf4
  curl -fsSL "https://codeload.github.com/sokldjs554/five-whys-agent/tar.gz/$rev" |
    tar xz --strip-components=1 "five-whys-agent-$rev/deploy/kube-pilot" "five-whys-agent-$rev/deploy/cpu-space"
  bash deploy/kube-pilot/install.sh sandbox
)
```

성공 기준은 `2/2 Running`, PVC `Bound`, `status=answered`, `calls=1`, `dispatch=redis-streams`, 검증된 MCP 응답 2건 이상과 지정된 인용 3종 일치다. 본인 인증 정보, 토큰, kubeconfig는 공유하지 않는다. 결과 JSON과 소요 시간만 별도 기록한다.

### 설치가 멈췄거나 터미널이 끊긴 경우

같은 설치를 반복하기 전에 상태를 읽는다. 첫 실행은 다운로드가 필요하다. PVC Pending은 기본 스토리지 클래스와 할당량, Init 오류는 체크섬·외부 연결·파일 권한, ImagePullBackOff는 이미지 레지스트리 접근을 확인한다.

```bash
oc get pod,pvc,svc,deploy -l app=fw-lab
oc logs deployment/fw-lab -c assets --tail=10
oc logs deployment/fw-lab -c api --tail=10
```

이미 Ready라면 다음 명령으로 합성 조사 한 건을 다시 검증할 수 있다. 별도 자동 호출은 설정하지 않는다.

```bash
oc exec deploy/fw-lab -c api -- /cache/env/bin/python /pilot/probe.py
```

### 중단 및 보존

개인 실습 프로젝트와 리소스 이름을 다시 확인한다. `oc scale deployment/fw-lab --replicas=0`은 실행만 중단한다. `--replicas=1`로 다시 시작할 수 있다. Sandbox에는 12시간 Pod 제한과 30일 체험 만료가 있다. 결과를 직접 내보낸 뒤에만 캐시를 정리한다. 삭제 명령이나 유휴 제한 우회 작업은 자동 실행하지 않는다.

## CI에서 재현

[실행 목록](https://github.com/sokldjs554/five-whys-agent/actions?query=branch%3Alab%2Fopenshift-free-isolated)에서 대상 실행의 Re-run jobs를 선택한다. 이 실험 브랜치에서 배포 코드나 전용 워크플로가 바뀔 때만 자동 실행한다. 문서 변경은 제외한다. 두 작업은 각각 새 공개 저장소 표준 Ubuntu 러너를 사용한다. 한쪽은 Kind, 다른 쪽은 K3s를 직접 설치한다. CI용 스크립트는 운영 클러스터에서 실행하지 않는다.

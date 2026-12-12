# 파일럿 접수율과 완료 지연 측정

## 외부 참여와 실행 기록

[GitHub에서 실제 조사 요청](https://github.com/sokldjs554/five-whys-agent/issues/new?template=desk-pilot.yml) · [참여 방법과 결과 확인 및 운영 집계](public.md)

실사용자 파일럿을 열었을 때 사용할 집계기를 로컬 HTTP 실험에서 검증했다. 워커 1개, 규칙 엔진, 동시 제출 48건, 1회 측정이다. 클라이언트의 응답 코드와 작업별 최종 상태가 서버 집계와 일치했다. 32건 접수, 16건 HTTP 429, 접수 후 답변 16건·보류 16건이었다. 관측 구간 15.624초에서 초당 2.05건이 결과에 도달했고 대기 p95는 13.80초, 완료 p95는 14.51초였다. 합성 부하에서 계측을 확인한 값이며, 실제 이용자 수와 응답 품질 평가는 별도 자료가 필요하다. [클라이언트·서버 집계 원본](loopback.json)

## 같은 방법으로 파일럿 측정

빈 파일럿 디렉터리와 전용 DB를 사용한다. 시작 시각은 첫 요청 전에 기록한다. 아래의 예는 저장소 루트에서 실행하며 로컬 주소에서만 접속할 수 있다.

```bash
pilot_dir=$(mktemp -d)
date +%s.%N > "$pilot_dir/start"
DESK_DB="$pilot_dir/jobs.db" python -m uvicorn fivewhys.api:app \
  --host 127.0.0.1 --port 8000 --access-log --no-use-colors \
  > "$pilot_dir/access.log" 2>&1
```

파일럿 접수를 닫고 마지막 작업이 끝난 뒤 서버를 종료한다. 같은 셸에서 종료 시각을 기록하고 집계한다.

```bash
date +%s.%N > "$pilot_dir/end"
python scripts/measure_pilot.py --db "$pilot_dir/jobs.db" \
  --access-log "$pilot_dir/access.log" \
  --start "$(cat "$pilot_dir/start")" --end "$(cat "$pilot_dir/end")"
```

- 한 관측 구간의 기본 Uvicorn 로그를 빠짐없이 한 번씩 제공한다. 여러 워커가 별도 파일에 썼다면 모두 전달한다. 수집 범위는 서버에 도달한 `POST /desk/jobs`다. 결과 조회와 후속 질문, 서버에 도달하기 전에 거절된 요청은 이 집계에서 빠진다. 타임스탬프가 없는 접근 로그는 이 도구로 기간 필터를 할 수 없어 파일과 DB를 파일럿별로 분리한다.
- 접수율과 429 비율의 분모는 422 등 입력 오류까지 포함한 제출 시도 수다. 재시도는 새 시도다. 202 건수와 DB 행 수가 다르거나 작업 시각이 관측 구간을 벗어나면 집계가 실패한다. 건수 대조만으로 중복 제출이나 실제 사용자 수를 식별할 수는 없다.
- 큐 대기는 접수부터 워커 시작까지, 완료는 접수부터 답변 또는 보류 저장까지의 시간이다. p95는 nearest rank로 계산한다. 실패·대기·실행 중 작업은 상태별로 따로 센다. 처리량의 분모는 유휴 시간까지 포함한 전체 관측 시간이다.
- 실제 참여자 입력과 합성 부하는 다른 파일럿에 기록한다. HTTP 접근 로그에는 주소가, DB에는 원문이 남으므로 공유용 산출물은 집계 JSON으로 만든다. 개인별 재현 여부는 재현한 사람이 버전·명령·관측 결과를 직접 기록한다.

[집계 코드](../../../../scripts/measure_pilot.py) · [경계 조건 테스트](../../../../tests/test_desk_pilot.py) · [기존 Qwen 장시간 부하](../qwen-slots/)

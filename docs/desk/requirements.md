# GenOS AI Engineer 공고 대조

[현재 공고 17개 항목과 V25 웹·V21 워커 대조](../../scale/ha/GENOS.md) · [여섯 기능의 변경 이력](integration.md) · [모델 서빙 및 색인 성능](verification/README.md)

[초기 데스크 기준 대조표](https://github.com/sokldjs554/five-whys-agent/blob/aedfa7f310888ed3ab79bfe83bb3ca95958ec4c8/docs/desk/requirements.md)는 기능 통합 이전의 자료다.

## 로컬 데스크에서 재현할 두 요청

[데스크 실행 방법](README.md)과 [로컬 Qwen 기동 방법](local-model.md)에 따라 두 서버를 실행한 후, 저장소 루트에서 아래 요청을 보낸다. 첫 기록에서는 질문에 없던 504가 어느 도구의 어느 로그에 실제로 등장하는지, 두 번째에서는 피해액을 계산할 자료가 있는지 직접 판독할 수 있다. 재현 일시·커밋·작업 ID와 본인이 내린 판단을 함께 남기면 이번 Codex 실행과 구분된다.

```bash
python scripts/check_desk_api.py --engine local --question '게이트웨이에서 주문 요청이 시간 초과됐습니다. 어떤 배포가 관련됐나요?' --output /tmp/my-gateway.json
python scripts/check_desk_api.py --engine local --question '주문 게이트웨이 지연의 매출 손실은 얼마인가요?' --output /tmp/my-withheld.json
```

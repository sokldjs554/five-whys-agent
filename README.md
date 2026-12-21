---
title: Five Whys Tool Router
emoji: 🔍
colorFrom: indigo
colorTo: blue
sdk: gradio
sdk_version: 5.49.1
python_version: "3.12"
app_file: app.py
models:
  - Qwen/Qwen2.5-0.5B-Instruct
  - sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2
---

# Five Whys AI · 첫 도구 선택

질문 예시를 고르면 두 지시문으로 Qwen을 실행하고 MiniLM이 유사한 자료 유형을 찾는다. 요청한 자료가 명확하면 규칙을 적용하고 나머지는 한국어 Qwen 점수 20%, 검색 점수 80%로 결정한다. 실제 로그 조회와 운영 데이터 저장은 하지 않는다. 기기와 소요 시간을 응답에 포함한다. 요청 대기 시간 및 GPU 할당 시간은 제외한다.

[실험 코드와 합성 평가](https://github.com/sokldjs554/five-whys-agent/tree/main/experiments/v23)

Hugging Face의 Gradio Space에서 무료 ZeroGPU를 선택한다. 로컬 CPU 검증은 FW_SPACE_CPU=1 환경변수로 실행한다. 개인 키는 필요 없다.

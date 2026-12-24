---
title: Five Whys Investigator
emoji: 🔍
colorFrom: indigo
colorTo: blue
sdk: gradio
sdk_version: 6.12.0
python_version: "3.12"
app_file: app.py
models:
  - Qwen/Qwen2.5-0.5B-Instruct
---

# Five Whys AI · 장애 조사

선택한 공개 예제에서 Qwen이 조사 계획을 정하고 Python 에이전트가 MCP로 로그와 배포 기록, 과거 보고서를 조회합니다. 운영 DB에는 접근하지 않습니다. GPU 할당 대기와 일일 한도가 적용됩니다.

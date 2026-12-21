---
title: Five Whys Tool Probe
emoji: 🔎
colorFrom: blue
colorTo: indigo
sdk: gradio
sdk_version: 5.49.1
python_version: "3.12"
app_file: app.py
---

# Qwen + MiniLM

합성 질문 4개만 허용하는 실험입니다. Qwen2.5-0.5B-Instruct가 첫 도구를 고르고 MiniLM이 벡터를 계산합니다. 운영 서비스와 연결되지 않습니다. 대기·할당·콜드 스타트는 내부 시간에 포함되지 않습니다.

Hugging Face의 무료 ZeroGPU 사용 자격이 있는 경우 새 Gradio Space에 이 디렉터리의 파일 3개만 올리고 하드웨어에서 **ZeroGPU**를 선택합니다. 유료 하드웨어는 선택하지 않습니다. 모델은 모듈 로드 시 CUDA에 준비합니다. 요청별 할당 시간은 30초로 지정했습니다. HF 런타임이 spaces 모듈을 제공합니다. 일반 CPU로 재현할 때만 환경변수 FW_SPACE_CPU=1을 사용합니다. 응답의 device를 확인하세요.

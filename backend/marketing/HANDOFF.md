# AI OFFICE 4번 인수인계 · 최종 28쪽 기획서 10-F~H

팀 저장소 루트에 backend 폴더를 병합합니다. 기존 backend 폴더 전체를 교체하지 마세요.
이 패키지에는 backend/marketing과 backend/report만 있습니다. examples는 가상 자료입니다.

## 설치와 오프라인 확인

Python 3.11 가상환경에서 팀 의존성과 requirements-member4.txt의 검증 버전을 비교하세요.
독립 환경에서는 저장소 루트에서 다음 순서로 실행합니다.

    python -m pip install -r backend/marketing/requirements-member4.txt
    python -m unittest backend.marketing.test_member4
    python -m backend.marketing.preflight backend/marketing/examples/input.json backend/marketing/examples/completed.json

## 공통 실행부 연결

    from backend import marketing, report
    marketing_result = marketing.run(ctx, config={"callbacks": callbacks})
    # 공통 실행부에서 완료 저장 후 보고서용 입력을 따로 구성합니다.
    report_result = report.run(report_ctx)

- ctx는 examples/input.json을 참고하세요. input.selected_idea는 확정된 값, model_id는 gpt-6-luna입니다. 실제 호출 시 서버의 OPENAI_API_KEY가 필요합니다. 통합 실행기에서는 공통기획서 모델 목록의 선택값을 사용하며, 실제 모델 ID와 요청 ID를 검증합니다.
- callbacks는 팀 사용량 기록용 콜백 목록입니다. 별도 호출 추적 시 config 인자를 생략할 수 있습니다.
- report_ctx는 examples/completed.json과 같습니다. previous_results.marketing에 완료 결과를 넣고 model_id와 reasoning_effort를 null로 설정합니다. AI 호출이 없습니다.
- 반환값은 summary, data 두 필드입니다. 예외 발생 시 공통 실행부에서 실패 처리합니다. DB 저장, 프로젝트 일치, 상태 및 이벤트 처리는 공통 실행부 담당입니다.
- 선택 사항인 preview 모듈은 독립 검증용입니다. Godot 화면과 연동하지 않아도 됩니다. README.md의 outputs/demo 파일은 python -m backend.marketing.preview 실행 시 생성됩니다.

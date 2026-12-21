# 최종 기획서 20~22쪽 연동

backend.marketing.run(ctx, config={"callbacks": callbacks}) 또는 run(**ctx)를 사용합니다.
ctx는 project_id, input, previous_results, model_id, reasoning_effort를 포함합니다.
outputs/demo/input.json이 예시입니다. 확정된 사업과 완료된 research, strategy, finance만 필요하며 discover는 무시합니다. 개인 실행 모델은 gpt-6-luna입니다.
반환값은 summary와 data뿐입니다. 실패하면 예외를 전달하며 대체 결과를 만들지 않습니다.
2번 공통 모듈에서 사용량 콜백, 프로젝트 일치 여부, 상태와 결과 저장을 처리하세요.
저장 후 previous_results.marketing에 완료 결과를 넣고 model_id와 reasoning_effort를 null로 설정해 backend.report.run(ctx)를 호출합니다.
outputs/demo/completed.json이 보고서 입력 예시입니다.

프로젝트 루트에서 다른 입력으로 실행하는 명령입니다. 첫 명령은 유료, 두 번째는 저장 결과 재조합입니다.

    .\.venv\Scripts\python.exe -m backend.marketing.preview --live --input outputs/demo/input.json
    .\.venv\Scripts\python.exe -m backend.marketing.preview --input outputs/luna/completed.json

공통 DB에는 직접 쓰지 않습니다. 로컬 미리보기의 usage.json은 SDK가 집계한 통계입니다.

## 팀원 자료가 도착하면

프로젝트 루트에서 아래 명령으로 원본을 바꾸지 않고 파일 여러 개를 확인할 수 있습니다.
비용이 들지 않으며 공통 DB를 열거나 API 키를 읽어 호출하지 않습니다.

    .\.venv\Scripts\python.exe -B -m backend.marketing.preflight outputs/demo/input.json outputs/luna/completed.json

- 입력 파일 하나에 공통 요청 객체 한 건이 필요합니다. UTF-8, UTF-8 BOM, UTF-16을 지원합니다.
- 이전 결과에 marketing이 있으면 보고서 단계로 검사합니다. 단계 지정은 --stage marketing 또는 --stage report를 사용합니다.
- 잘못된 필드의 경로를 확인하고 원본 담당자에게 수정을 요청합니다. 통과 시 종료 코드 0, 실패가 있으면 1입니다.
- 개별 부서의 summary/data만 있는 파일은 runner 입력이 아닙니다. 프로젝트 ID와 부서별 완료 상태 일치는 2번 공통 서버에서 확인합니다.
- --input을 사용한 preview는 outputs/projects/<프로젝트 UUID>/<모드-실행 ID>/에 저장합니다. 기존 예시와 원본을 덮어쓰지 않습니다.
- backend에서 실행할 때는 import marketing, import report를 함께 사용합니다. 프로젝트 루트에서는 from backend import marketing, report를 사용합니다.
- 모의 테스트에는 가격 6종, 고객 수 4종, 광고 예산 5종을 조합한 120가지 입력이 포함됩니다. 실제 모델 응답을 평가하는 테스트와 구분합니다.

"""콘솔 가계부 (용돈 기입장).

실행: python -m budget_app <명령> [옵션]

모듈 구성
- cli.py        명령/옵션 해석, 대화형 입력, 출력
- services.py   가계부 규칙 (카테고리 확인, 최신순, 월 요약, 예산, import/export 흐름)
- storage.py    JSONL 파일 읽기/쓰기 (transactions / categories / budgets)
- csv_io.py     import/export CSV 읽기/쓰기
- models.py     데이터 구조(dataclass)와 입력값 검증
- decorators.py 공통 기능 (오류 처리, 실행 로그/시간 측정)
- errors.py     오류 종류와 종료 코드
"""

__version__ = "1.0.0"

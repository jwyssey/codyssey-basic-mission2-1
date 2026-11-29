# 용돈 기입장 — 콘솔 가계부

터미널에서 수입과 지출을 기록하고, 검색·월별 요약·예산 경고·CSV 가져오기/내보내기까지 하는 가계부입니다. Python 표준 라이브러리만 씁니다.

- 저장: JSONL 파일 3개 (`transactions.jsonl` / `categories.jsonl` / `budgets.jsonl`)
- list/search/summary/export는 제너레이터로 파일을 한 줄씩 읽어 처리 (파일 전체를 한 번에 읽지 않음)
- 공통 기능(오류 처리, 실행 로그·시간 측정)은 데코레이터로 분리
- 모든 함수에 타입 힌트, `mypy --strict` 통과
- 테스트 37개 (`python -m unittest`), Python 3.10 / 3.13에서 확인

전체 실행 결과(명령 47개, 종료 코드 포함)는 [docs/demo.md](docs/demo.md)에 있습니다.

## 목차

1. [실행 방법](#실행-방법)
2. [명령 한눈에 보기](#명령-한눈에-보기)
3. [주요 명령 예시](#주요-명령-예시)
4. [정해 둔 동작](#정해-둔-동작)
5. [오류 메시지와 종료 코드](#오류-메시지와-종료-코드)
6. [저장 파일 위치와 형식](#저장-파일-위치와-형식)
7. [import/export CSV 스키마](#importexport-csv-스키마)
8. [코드 구조와 책임 분리](#코드-구조와-책임-분리)
9. [update/delete를 안전하게 처리한 방법](#updatedelete를-안전하게-처리한-방법)
10. [제너레이터 스트리밍 (list/search)](#제너레이터-스트리밍-listsearch)
11. [데코레이터로 분리한 공통 기능](#데코레이터로-분리한-공통-기능)
12. [타입 힌트](#타입-힌트)
13. [설계 판단: JSONL 선택, 10만 건, 깨진 CSV 행](#설계-판단)
14. [테스트](#테스트)
15. [파일 구성](#파일-구성)

## 실행 방법

Python 3.10 이상이면 됩니다. 설치할 외부 라이브러리는 없습니다.

```bash
git clone https://github.com/jwyssey/codyssey-basic-mission2-1.git
cd codyssey-basic-mission2-1
python -m budget_app --help
```

모든 명령은 `python -m budget_app <명령> [옵션]` 형식이고, 명령마다 `--help`로 사용법을 볼 수 있습니다.

```bash
python -m budget_app add --help
python -m budget_app budget set --help
python -m budget_app category remove --help
```

샘플 데이터로 바로 해 보기:

```bash
python -m budget_app import --from samples/import_sample.csv
python -m budget_app list --limit 5
python -m budget_app budget set --month 2026-11 --amount 200000
python -m budget_app summary --month 2026-11 --top 3
```

처음 실행하면 `./data/` 폴더와 저장 파일 3개가 만들어지고, 기본 카테고리가 등록됩니다.

## 명령 한눈에 보기

| 명령 | 입력 방식 | 예시 |
|---|---|---|
| `add` | 대화형 (날짜 → 타입 → 카테고리 → 금액 → 메모 → 태그) | `add` |
| `list` | 옵션 | `list --limit 5` (기본 10건) |
| `search` | 옵션 | `search --from 2026-11-01 --to 2026-11-30 --category food --type expense --q 점심 --tag meal` |
| `summary` | 옵션 | `summary --month 2026-11 --top 3` (기본 TOP 3) |
| `budget set` / `budget list` | 옵션 | `budget set --month 2026-11 --amount 500000` |
| `category add` / `list` / `remove` | 이름은 대화형 또는 `--name` | `category add`, `category remove --name cafe --replace food` |
| `update` | **옵션 방식으로 고정** | `update --id TX-000003 --amount 12000 --memo 저녁` |
| `delete` | 옵션 | `delete --id TX-000003` |
| `import` | 옵션 | `import --from samples/import_sample.csv [--strict]` |
| `export` | 옵션 | `export --out nov.csv --month 2026-11` 또는 `--from 2026-11-01 --to 2026-11-15` |

- 옵션은 모두 `--` 형식입니다 (`--help`, `--limit`, `--from`, `--to`, `--month` ...).
- 공통 옵션 `--data-dir DIR`(기본 `./data`)로 저장 폴더를 바꿀 수 있고, 명령 앞뒤 어디에 써도 됩니다.
  예: `python -m budget_app --data-dir ~/ledger list`, `python -m budget_app list --data-dir ~/ledger`
- search 조건은 함께 쓰면 모두 만족하는 거래만 나옵니다. `--limit`을 주지 않으면 결과 전부를 보여 줍니다.

## 주요 명령 예시

아래는 실제 실행 결과에서 일부를 옮긴 것입니다. 전체는 [docs/demo.md](docs/demo.md)에 있습니다.

**add** — 잘못 입력한 항목은 오류와 힌트를 보여 주고 그 항목만 다시 묻습니다.

```text
$ python -m budget_app add
날짜(YYYY-MM-DD): 2026-13-40
[오류] 존재하지 않는 날짜입니다: 2026-13-40
[힌트] 월은 01~12, 일은 그 달의 마지막 날까지만 쓸 수 있습니다.
날짜(YYYY-MM-DD): 2026-11-28
타입(income/expense): spend
[오류] 허용되지 않은 타입입니다: 'spend'
[힌트] income(수입) 또는 expense(지출) 중 하나를 입력하세요.
타입(income/expense): expense
카테고리(food, transport, rent, shopping, salary, allowance, etc, cafe): game
[오류] 등록되지 않은 카테고리입니다: game
[힌트] 목록에서 고르거나, 새 카테고리라면 먼저 등록하세요: category add --name game
카테고리(food, transport, rent, shopping, salary, allowance, etc, cafe): food
금액(양수): -9000
[오류] 금액은 양수 정수여야 합니다: '-9000'
[힌트] 0보다 큰 숫자만 입력하세요 (원 단위). 예: 15000
금액(양수): 9000
메모(선택): 학식
태그(쉼표로 구분, 없으면 엔터): meal
[저장 완료] id=TX-000001
```

**list** — 최신순

```text
$ python -m budget_app list --limit 5
TX-000001 | 2026-11-28 | expense | food | 9,000 | 학식 | #meal
TX-000016 | 2026-11-27 | expense | shopping | 25,000 | 책 | #study
TX-000015 | 2026-11-21 | expense | food | 31,000 | 생일 모임 | #meal #friends
TX-000014 | 2026-11-18 | expense | etc | 15,000 | 동아리 회비 | #club
TX-000013 | 2026-11-15 | income | salary | 280,000 | 편의점 아르바이트 | #part-time
```

**search**

```text
$ python -m budget_app search --category food --q 학식
[검색 결과] 3건 (최신순)
TX-000001 | 2026-11-28 | expense | food | 9,000 | 학식 | #meal
TX-000009 | 2026-11-02 | expense | food | 7,000 | 학식 | #meal
TX-000003 | 2026-10-03 | expense | food | 8,500 | 학식 | #meal
```

**budget + summary** — 예산을 넘으면 경고합니다.

```text
$ python -m budget_app budget set --month 2026-11 --amount 200000
[저장 완료] 2026-11 예산 200,000원

(add로 지출 12,000원을 하나 더 넣은 뒤)

$ python -m budget_app summary --month 2026-11 --top 3
[2026-11 월별 요약]
총 수입: 580,000원
총 지출: 208,500원
잔액: 371,500원
예산: 200,000원 (사용률 104.2%)
[경고] 예산을 8,500원 초과했습니다!

지출 TOP 3
1) shopping 84,000원
2) food 66,000원
3) transport 31,500원

$ python -m budget_app summary --month 2026-12
[2026-12 월별 요약]
데이터 없음: 2026-12에 기록된 거래가 없습니다.
예산: 설정 안 됨 (budget set --month 2026-12 --amount <금액>으로 설정)
```

**category** — 사용 중인 카테고리는 그냥 지울 수 없습니다.

```text
$ python -m budget_app category remove --name cafe
[오류] 카테고리 'cafe'을(를) 쓰는 거래가 1건 있어 삭제할 수 없습니다.
[힌트] 거래를 다른 카테고리로 옮기면서 지우려면: category remove --name cafe --replace <카테고리>

$ python -m budget_app category remove --name cafe --replace food
[삭제 완료] category=cafe (거래 1건을 food(으)로 옮김)
```

**update / delete**

```text
$ python -m budget_app update --id TX-000003 --amount 8000 --memo "학식 할인"
[수정 완료] TX-000003
  변경 전: TX-000003 | 2026-10-03 | expense | food | 8,500 | 학식 | #meal
  변경 후: TX-000003 | 2026-10-03 | expense | food | 8,000 | 학식 할인 | #meal

$ python -m budget_app delete --id TX-000017
[삭제 완료] TX-000017 | 2026-11-03 | expense | food | 6,500 | 편의점 도시락 | #meal

$ python -m budget_app delete --id TX-000017
[오류] id=TX-000017 거래가 없습니다.
[힌트] list 또는 search로 id를 확인하세요.
```

**import / export**

```text
$ python -m budget_app import --from samples/import_sample.csv
[완료] imported=15, skipped=0
  새 id: TX-000002 ~ TX-000016

$ python -m budget_app export --out nov.csv --month 2026-11
[완료] nov.csv (12 records)
```

## 정해 둔 동작

과제에서 "둘 중 하나를 골라 명확히 하라"고 한 부분과, 그 밖에 동작을 정한 부분입니다.

| 항목 | 정한 동작 |
|---|---|
| update 방식 | **옵션 방식(안 A)으로 고정.** `update --id <id> [--date] [--type] [--category] [--amount] [--memo] [--tags]`. 지정한 항목만 바뀌고, `--memo ""`, `--tags ""`는 값을 비웁니다. 바꿀 항목이 하나도 없으면 오류입니다. |
| 처음 실행 | 저장 폴더와 파일 3개가 없으면 자동으로 만들고 `[안내]` 메시지를 출력합니다. |
| 카테고리 파일이 비었을 때 | **기본 카테고리 자동 생성(안 A).** `food, transport, rent, shopping, salary, allowance, etc` |
| 사용 중인 카테고리 삭제 | 삭제를 막습니다. `--replace <카테고리>`로 대체 카테고리를 주면 거래를 그 카테고리로 옮긴 뒤 삭제합니다. |
| 최신순 | 날짜가 늦은 순. 같은 날짜면 나중에 등록한(id 번호가 큰) 거래가 먼저입니다. |
| id | `TX-000001`부터 1씩 늘어납니다. `tx-3`처럼 입력해도 `TX-000003`으로 알아듣습니다. |
| 예산 경고 | `summary`에서 예산 대비 사용률과 초과 여부를 보여 줍니다. `add`로 지출을 넣어 예산을 넘으면 저장 직후에도 경고합니다. |
| import 깨진 행 | 기본은 부분 성공(올바른 행만 저장 + 건너뛴 행 리포트). `--strict`면 하나라도 틀릴 때 한 건도 저장하지 않습니다. ([자세히](#import-csv에-깨진-행이-섞였을-때)) |

입력값 검증 규칙은 add(대화형), update(옵션), import(CSV)가 모두 같은 함수(`models.py`의 `parse_*`)를 씁니다.

| 필드 | 규칙 |
|---|---|
| date | `YYYY-MM-DD`이고 실제로 있는 날짜 (`2026-02-30` 불가) |
| type | `income` 또는 `expense` (대소문자 무시) |
| amount | 0보다 큰 정수. `15,000`처럼 쉼표는 허용 |
| category | 등록된 카테고리 |
| memo | 선택, 100자까지 |
| tags | 선택, 쉼표로 구분. 빈 값과 중복은 버립니다 |

## 오류 메시지와 종료 코드

오류는 스택트레이스 대신 **원인**과 **해결 힌트** 두 줄로 출력합니다(표준 오류, stderr).

```text
$ python -m budget_app summary --month 2026-13
[오류] 월 형식이 올바르지 않습니다 (YYYY-MM): '2026-13'
[힌트] 예: 2026-11
```

| 종료 코드 | 의미 | 예 |
|---:|---|---|
| 0 | 성공 | |
| 1 | 입력값·규칙 오류 | 잘못된 날짜/금액/타입, 사용 중인 카테고리 삭제, `--strict` import 실패 |
| 2 | 명령·옵션 사용법 오류 | 필수 옵션 누락, `--limit abc`, export 조건 없음, update에 바꿀 항목 없음, add 입력 도중 끝남 |
| 3 | 없는 데이터 | 없는 id를 update/delete, 없는 카테고리 삭제 |
| 4 | 파일 오류 | import 파일 없음/UTF-8 아님, 저장 파일 내용이 깨짐, 쓰기 권한 없음 |
| 130 | Ctrl+C로 중단 | |

확인 방법:

```bash
python -m budget_app delete --id TX-999999; echo $?     # 3   (PowerShell: $LASTEXITCODE)
python -m budget_app import --from nothing.csv; echo $? # 4
```

예상하지 못한 오류(코드 버그)도 화면에는 한 줄 요약과 힌트만 보여 주고 종료 코드 1로 끝납니다. 스택트레이스는 `data/app.log`에만 남깁니다.

## 저장 파일 위치와 형식

- 위치: 실행한 폴더 기준 `./data/` (기본값). `--data-dir`로 바꿀 수 있습니다.
- 형식: **JSONL** (JSON Lines) — 한 줄에 JSON 객체 하나, UTF-8.

| 파일 | 내용 | 한 줄 예시 |
|---|---|---|
| `transactions.jsonl` | 거래 | `{"id": "TX-000001", "type": "expense", "date": "2026-11-28", "amount": 9000, "category": "food", "memo": "학식", "tags": ["meal"]}` |
| `categories.jsonl` | 카테고리 | `{"name": "food"}` |
| `budgets.jsonl` | 월 예산 (한 달에 한 줄) | `{"month": "2026-11", "amount": 200000}` |
| `app.log` | 실행 로그 (데이터 아님) | `2026-11-30 06:12:26,115 INFO cmd_export 성공 (3.9ms)` |

`data/`는 실행할 때 생기는 폴더라 저장소에 올리지 않았습니다(`.gitignore`). 저장 파일을 직접 고치다가 형식이 깨지면, 몇 번째 줄이 문제인지 알려 주고 종료 코드 4로 끝납니다.

## import/export CSV 스키마

| column | required | 설명 |
|---|---|---|
| date | Y | YYYY-MM-DD |
| type | Y | income / expense |
| category | Y | 등록된 카테고리 |
| amount | Y | 양수 정수 |
| memo | N | 문자열 |
| tags | N | 쉼표(,) 구분 문자열 |

- 공통: UTF-8, 첫 줄에 헤더 포함.
- export는 위 순서(`date,type,category,amount,memo,tags`)로 씁니다. 메모나 태그에 쉼표가 있으면 CSV 규칙대로 큰따옴표로 감쌉니다 (`"meal,friends"`).
- import는 헤더 이름으로 컬럼을 찾기 때문에 순서가 달라도 되고, 모르는 컬럼(예: `id`)은 무시합니다. 엑셀의 "CSV UTF-8" 저장 형식(BOM 포함)도 읽습니다.
- CSV에는 `id`를 넣지 않습니다. import할 때 새 id를 붙이므로, export한 파일을 그대로 다시 import할 수 있습니다 ([docs/demo.md 10번](docs/demo.md#10-csv-내보내기-export)).
- export는 `--month YYYY-MM` 또는 `--from YYYY-MM-DD` / `--to YYYY-MM-DD` 중 하나 이상이 필요합니다. 함께 쓰면 모두 만족하는 거래만 내보냅니다. 거래는 저장된 순서대로 한 줄씩 씁니다.
- 샘플: [samples/import_sample.csv](samples/import_sample.csv)(정상 15행), [samples/import_broken.csv](samples/import_broken.csv)(8행 중 6행을 일부러 틀리게 만듦)

## 코드 구조와 책임 분리

```text
budget_app/
├── __main__.py     python -m budget_app 진입점
├── cli.py          명령/옵션 해석, 대화형 입력, 결과 출력
├── services.py     가계부 규칙 (카테고리 확인, 최신순, 검색, 월 요약, 예산, import 흐름)
├── storage.py      JSONL 파일 읽기/쓰기 (거래, 카테고리, 예산)
├── csv_io.py       import/export용 CSV 읽기/쓰기
├── models.py       데이터 구조(dataclass)와 입력값 검증
├── decorators.py   공통 기능 데코레이터 (오류 처리, 실행 로그/시간 측정)
└── errors.py       오류 종류와 종료 코드
```

호출 방향은 한쪽으로만 흐릅니다.

```text
사용자 ─▶ cli.py ─▶ services.py ─▶ storage.py / csv_io.py ─▶ 파일
            │            │                  │
            └────────────┴──── models.py ───┘   (모든 계층이 같은 데이터 구조를 씀)

decorators.py: cli.py의 main()을 handle_errors로, 명령 함수 13개를 log_execution으로 감쌈
```

### 모듈을 나눈 기준

"바뀌는 이유가 다르면 다른 모듈"로 나눴습니다.

| 바꾸고 싶은 것 | 고치는 곳 |
|---|---|
| 화면 문구, 옵션 이름, 입력 순서 | `cli.py`만 |
| 규칙 (사용 중인 카테고리 처리, 최신순 기준, 예산 계산) | `services.py`만 |
| 저장 방식 (JSONL → SQLite 등) | `storage.py`만 |
| 검증 규칙 (금액 범위, 날짜 형식) | `models.py`의 `parse_*` 한 곳 → add/update/import에 모두 적용 |
| 오류 출력 형식, 로그 형식 | `decorators.py`만 |

- `services.py`는 `print`를 하지 않고 결과를 값(`Transaction`, `MonthlySummary`, `ImportReport`)으로 돌려줍니다. 그래서 서비스 테스트는 화면 없이 값만 비교합니다([tests/test_services.py](tests/test_services.py)).
- `storage.py`는 서비스를 모릅니다. 저장소를 바꿔도 위쪽 코드는 그대로입니다.

### 클래스와 책임 경계

| 클래스 | 맡는 일 | 맡지 않는 일 |
|---|---|---|
| `Transaction`, `TransactionInput`, `TransactionPatch`, `Budget` | 데이터 구조, dict 변환 (`frozen` dataclass) | 파일 입출력, 출력 |
| `JsonlFile` | JSONL 파일 하나: 한 줄씩 읽기, 끝에 덧붙이기, 안전하게 통째로 바꾸기 | 데이터의 의미 |
| `TransactionRepository` | `transactions.jsonl` ↔ `Transaction`, id 발급, update/delete | 카테고리가 등록됐는지 검사 |
| `CategoryStore`, `BudgetStore` | `categories.jsonl`, `budgets.jsonl` 읽기/쓰기 | 거래와의 관계 |
| `TransactionService` | 등록된 카테고리만 허용, 최신순, 검색, import 검증·부분 성공 | 파일 형식, 화면 출력 |
| `CategoryService` | 중복 금지, 사용 중이면 삭제 막기 / 대체 카테고리로 옮기기 | |
| `BudgetService` | 예산 저장, 월 요약(수입·지출·잔액·TOP N·사용률·초과액) | |

경계를 정한 기준은 **"파일을 아는 클래스"와 "규칙을 아는 클래스"를 나누는 것**입니다.

- 예 1: "카테고리는 등록된 것이어야 한다"는 `TransactionRepository`가 아니라 `TransactionService`가 확인합니다. 저장소가 카테고리 파일까지 알면 두 파일이 엉키고, 서비스에 두면 add/update/import 세 경로에 같은 규칙이 걸립니다.
- 예 2: "사용 중인 카테고리는 삭제 금지"는 거래와 카테고리 두 저장소를 모두 봐야 하는 규칙이라 `CategoryService`가 두 저장소를 받아서 처리합니다. `CategoryStore`는 이름 목록만 다룹니다.
- 예 3: `MonthlySummary`는 사용률·초과액 계산까지 값으로 가지고, `[경고] ...` 같은 문구는 CLI가 만듭니다.

## update/delete를 안전하게 처리한 방법

JSONL 파일 중간의 한 줄만 바꿀 수는 없어서, update/delete는 파일을 새로 써야 합니다. 이때 원본을 바로 덮어쓰면 쓰는 도중 오류가 나거나 프로그램이 꺼졌을 때 파일이 반쯤 쓰인 채로 남습니다. 그래서 **임시 파일에 다 쓴 뒤 한 번에 바꿔치기**합니다([storage.py](budget_app/storage.py)의 `atomic_open`).

```python
@contextmanager
def atomic_open(path: Path, *, newline: str = "\n") -> Iterator[TextIO]:
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline=newline) as f:
            yield f                 # 1) 호출한 쪽이 임시 파일에 새 내용을 쓴다
            f.flush()
            os.fsync(f.fileno())    # 2) 디스크에 확실히 기록
        _copy_mode(path, tmp_name)
        os.replace(tmp_name, path)  # 3) 원본과 바꿔치기
    except BaseException:
        os.unlink(tmp_name)         # 실패하면 임시 파일만 지우고 원본은 그대로
        raise
```

1. 원본을 한 줄씩 읽으면서(제너레이터) 바뀐 내용을 **같은 폴더의 임시 파일**에 씁니다.
2. 다 쓰면 `flush` + `os.fsync`로 디스크에 기록합니다.
3. `os.replace`로 원본과 바꿉니다. 같은 폴더 안의 rename이라 한 번에 바뀌고, 다음 실행에서는 "옛 파일" 아니면 "새 파일"만 보입니다. 반쯤 쓰인 파일은 생기지 않습니다.
4. 도중에 예외가 나면(디스크 부족, Ctrl+C 등) 임시 파일만 지우고 원본은 그대로 둡니다.

그 밖에 챙긴 것:

- **없는 id**: 파일을 끝까지 읽어도 id가 없으면 제너레이터 안에서 `NotFoundError`를 냅니다. 바꿔치기 전이라 원본은 한 바이트도 바뀌지 않습니다. (테스트: `test_missing_id_leaves_file_untouched`, `test_failure_while_rewriting_keeps_original`)
- **파일 권한**: `mkstemp`는 권한을 0600으로 만들어서, 바꿔치기 전에 원본 권한을 복사합니다.
- **add/import**: 끝에 덧붙이는 방식입니다. 여러 줄도 `write` 한 번에 쓰고 `fsync`합니다. import는 모든 행을 검증한 뒤에 한 번에 씁니다.
- **카테고리 삭제 + 대체**: 거래를 먼저 옮기고 그다음 카테고리를 지웁니다. 둘 사이에서 멈춰도 "없는 카테고리를 쓰는 거래"는 생기지 않습니다.
- **budget set**, **export**도 같은 `atomic_open`을 씁니다.
- 한계: 두 프로그램이 같은 파일을 동시에 고치는 경우(파일 잠금)는 다루지 않습니다. 혼자 쓰는 콘솔 프로그램이라 범위에서 뺐습니다.

## 제너레이터 스트리밍 (list/search)

저장 파일을 읽는 모든 경로가 제너레이터로 이어져 있습니다.

```python
# storage.py — 파일을 한 줄씩
def iter_records(self) -> Iterator[tuple[int, dict[str, Any]]]:
    with self.path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):   # 파일 객체는 한 번에 한 줄만 읽는다
            ...
            yield line_no, json.loads(line)

# storage.py — 한 줄 → Transaction
def __iter__(self) -> Iterator[Transaction]:
    for line_no, record in self._file.iter_records():
        yield Transaction.from_dict(record)

# services.py — 조건에 맞는 것만 흘려보냄
def filter_transactions(source, condition) -> Iterator[Transaction]:
    return (tx for tx in source if condition.matches(tx))

# services.py — 최신순
def latest_first(source, limit=None) -> list[Transaction]:
    if limit is None:
        return sorted(source, key=Transaction.sort_key, reverse=True)
    return heapq.nlargest(limit, source, key=Transaction.sort_key)
```

- 거래 한 건이 파일 → `Transaction` → 조건 검사까지 흘러간 다음에야 다음 줄을 읽습니다. 조건에 맞지 않는 거래는 그 자리에서 버려집니다.
- **list --limit N**: 파일은 등록 순서라 최신 N건을 알려면 끝까지 봐야 합니다. 전부 모아서 정렬하는 대신 `heapq.nlargest`가 "지금까지 본 것 중 최신 N건"만 들고 있습니다. 그래서 파일이 커져도 메모리에는 N건만 남습니다.
- **search**: 조건에 맞은 거래만 모아서 정렬합니다. `--limit`을 주면 list와 같이 N건만 유지합니다.
- **summary**: 합계 숫자와 카테고리별 합계(`Counter`)만 유지합니다.
- **export**: 한 건 읽고 CSV 한 줄 쓰기를 반복합니다.

왜 유리한지 거래 10만 건(12.3MB)으로 재 봤습니다([scripts/benchmark.py](scripts/benchmark.py), WSL2 / Python 3.13).

| 작업 | 시간 | 최대 메모리 |
|---|---:|---:|
| list --limit 10 | 310 ms | 0.05 MB |
| search --category food --q 점심 (결과 약 4천 건) | 291 ms | 1.74 MB |
| summary --month 2026-11 | 285 ms | 0.05 MB |
| 비교: 파일 전체를 리스트로 읽기 (`list(repo)`) | 328 ms | **36.37 MB** |

시간은 비슷하지만, 전체를 리스트로 읽으면 메모리가 파일 크기에 비례해서 늘어납니다(10만 건에 36MB, 100만 건이면 수백 MB). 스트리밍은 건수와 상관없이 거의 일정합니다.

## 데코레이터로 분리한 공통 기능

[decorators.py](budget_app/decorators.py)에 두 개를 만들어 실제로 적용했습니다.

| 데코레이터 | 붙인 곳 | 하는 일 |
|---|---|---|
| `@handle_errors` | `cli.main()` | 예외 → `[오류] 원인` + `[힌트] 해결 방법` 출력, 오류 종류별 종료 코드 반환. 예상 못한 예외는 스택트레이스를 로그 파일에만 남김 |
| `@log_execution` | 명령 함수 13개 (`cmd_add` ~ `cmd_export`) | 명령 이름, 성공/실패, 걸린 시간(ms)을 `data/app.log`에 기록 |

```python
def handle_errors(func: Callable[P, int]) -> Callable[P, int]:
    @functools.wraps(func)
    def wrapper(*args: P.args, **kwargs: P.kwargs) -> int:
        try:
            return func(*args, **kwargs)
        except AppError as e:
            print_error(e.message, e.hint)
            return e.exit_code
        except KeyboardInterrupt:
            ...
            return 130
        except Exception as e:
            logger.exception("예상하지 못한 오류")   # 스택트레이스는 로그 파일에만
            print_error(f"예상하지 못한 오류가 발생했습니다 ({type(e).__name__}: {e})", "...")
            return 1
    return wrapper


@log_execution
def cmd_delete(app: App, args: argparse.Namespace) -> int:
    deleted = app.transactions.delete(parse_id(args.id))
    print(f"[삭제 완료] {format_tx(deleted)}")
    return 0
```

```text
$ tail -n 3 data/app.log
2026-11-30 06:12:26,115 INFO cmd_export 성공 (3.9ms)
2026-11-30 06:12:26,340 WARNING cmd_export 실패 (0.0ms) UsageError: 내보낼 조건이 없습니다.
2026-11-30 06:12:26,455 WARNING cmd_summary 실패 (0.0ms) ValidationError: 월 형식이 올바르지 않습니다 (YYYY-MM): '2026-13'
```

왜 분리했는지:

- 명령이 13개라, 명령마다 `try/except` + 오류 출력 + 시간 측정 + 로그를 넣으면 같은 코드가 13번 반복됩니다. 오류 출력 형식을 바꾸려면 13곳을 고쳐야 하고, 한 곳을 빠뜨리면 그 명령만 스택트레이스가 나옵니다.
- 데코레이터로 빼니 명령 함수에는 "무엇을 하는지"만 남습니다(위 `cmd_delete`는 3줄). 새 명령을 추가해도 `@log_execution`만 붙이면 같은 오류 형식과 로그가 적용됩니다.
- 명령 함수는 오류가 나면 `AppError`를 던지기만 하고, 그걸 어떻게 보여 줄지는 신경 쓰지 않습니다.

## 타입 힌트

모든 함수의 인자와 반환값에 타입을 적었습니다. 코드에서 계약이 드러나는 예:

| 코드 | 알 수 있는 것 |
|---|---|
| `TxType = Literal["income", "expense"]` | type 필드에 들어갈 수 있는 값이 두 개뿐 |
| `def __iter__(self) -> Iterator[Transaction]` | 저장소는 한 건씩 꺼내 쓰는 것이지 리스트가 아님 (인덱싱, `len` 불가) |
| `def get(self, month: str) -> Budget \| None` | 예산이 없는 달이 있으니 None 처리가 필요 |
| `def ask(prompt: str, parse: Callable[[str], T]) -> T` | `ask("금액: ", parse_amount)`의 결과는 `int` |
| `def log_execution(func: Callable[P, R]) -> Callable[P, R]` | 데코레이터를 붙여도 함수의 인자·반환 타입이 그대로 |

**어떻게 확인했는지** — 타입 검사기 `mypy`를 가장 엄격한 옵션으로 돌렸습니다. (mypy는 개발할 때 검사용으로만 썼고, 프로그램 실행에는 필요 없습니다.)

```text
$ mypy --strict budget_app
Success: no issues found in 9 source files
```

일부러 틀린 코드(`typo_check.py`, 확인용으로만 만들고 저장소에는 넣지 않음)를 넣어 보면 실행하기 전에 이렇게 잡힙니다.

```python
def budget_amount(store: BudgetStore, month: str) -> int:
    return store.get(month).amount            # 예산이 없는 달이면 None.amount

def bad_input() -> TransactionInput:
    return TransactionInput(type="spend", date="2026-11-01", amount="15000", category="food")

def first_id(repo: TransactionRepository) -> str:
    return repo[0].id                         # 스트리밍 저장소를 리스트처럼 사용
```

```text
$ mypy --strict budget_app
budget_app/typo_check.py:6: error: Item "None" of "Budget | None" has no attribute "amount"  [union-attr]
budget_app/typo_check.py:10: error: Argument "type" to "TransactionInput" has incompatible type "Literal['spend']"; expected "Literal['income', 'expense']"  [arg-type]
budget_app/typo_check.py:10: error: Argument "amount" to "TransactionInput" has incompatible type "str"; expected "int"  [arg-type]
budget_app/typo_check.py:14: error: Returning Any from function declared to return "str"  [no-any-return]
budget_app/typo_check.py:14: error: Value of type "TransactionRepository" is not indexable  [index]
Found 5 errors in 1 file (checked 10 source files)
```

**왜 도움이 되는지**

- 첫 번째 오류는 실행하면 "예산을 설정하지 않은 달"에만 터지는 버그입니다. 테스트로 그 경우를 빠뜨려도 타입 검사가 먼저 알려 줍니다. 그래서 `MonthlySummary.budget`도 `int | None`으로 두었고, `summary`는 None일 때 "예산: 설정 안 됨"을 출력합니다.
- `"spend"` 같은 오타, CSV에서 읽은 문자열 `"15000"`을 int 자리에 넣는 실수가 실행 전에 잡힙니다.
- `Iterator[Transaction]` 반환 타입 덕분에, 누군가 `list(repo)`로 전부 읽거나 `repo[0]`처럼 쓰려 하면 코드 리뷰나 타입 검사에서 바로 드러납니다. 스트리밍이라는 설계 의도가 타입으로 지켜집니다.
- 에디터 자동완성이 정확해지고, 함수 본문을 읽지 않아도 무엇을 넣고 받는지 알 수 있습니다.

## 설계 판단

### JSONL을 저장 포맷으로 고른 이유

| | JSONL (선택) | CSV |
|---|---|---|
| 한 줄 = 한 건 | 항상 그렇다 → 한 줄씩 읽는 제너레이터와 그대로 맞음 | 메모 안에 줄바꿈이 있으면 한 행이 여러 줄이 됨 |
| 타입 | 숫자·리스트가 그대로 저장 (`"amount": 9000`, `"tags": ["meal"]`) | 모든 값이 문자열. tags 리스트를 문자열로 이어 붙였다가 다시 나눠야 함 |
| 필드 추가 | 키만 추가하면 됨. 옛 줄은 기본값으로 읽음 | 헤더와 모든 행의 컬럼을 맞춰야 함 |
| 깨진 데이터 | 깨진 줄의 줄 번호를 정확히 알려 줄 수 있음 | 따옴표가 하나 틀리면 뒤쪽 행까지 밀림 |
| 사람이 보기 | 텍스트 에디터로는 읽을 수 있지만 엑셀로는 바로 못 엶 | 엑셀로 바로 열림 |
| 크기 | 줄마다 키 이름이 반복돼 더 큼 (10만 건 12.3MB) | 더 작음 |

선택 이유: 저장 파일은 **프로그램이 읽고 쓰는 것**이라 한 줄씩 안전하게 읽고 타입을 그대로 지키는 쪽이 중요했습니다. 특히 tags가 리스트라 CSV로 저장하면 "쉼표로 구분한 태그"를 다시 CSV 칸 하나에 넣는 이중 처리가 필요합니다. CSV의 장점(엑셀로 보기)은 사람이 데이터를 주고받는 import/export에서 살렸습니다. 저장은 JSONL, 교환은 CSV로 역할을 나눴습니다.

### 거래가 10만 건으로 늘어난다면

[scripts/benchmark.py](scripts/benchmark.py)로 거래 10만 건(12.3MB)을 만들어 재 봤습니다.

| 작업 | 시간 | 최대 메모리 |
|---|---:|---:|
| list --limit 10 | 310 ms | 0.05 MB |
| search --category food --q 점심 | 291 ms | 1.74 MB |
| summary --month 2026-11 | 285 ms | 0.05 MB |
| add (다음 id 찾기 + 한 줄 추가) | 302 ms | 0.05 MB |
| update --id (파일 전체 다시 쓰기) | 496 ms | 0.06 MB |
| delete --id (파일 전체 다시 쓰기) | 486 ms | 0.06 MB |

메모리는 스트리밍 덕분에 문제가 없고, 병목은 **시간**입니다.

1. **모든 명령이 파일 전체를 훑습니다.** 한 줄마다 JSON 파싱 + 검증을 하니 건수에 비례해 느려집니다. 파일이 날짜순이 아니라 `list --limit 10`도 끝까지 읽어야 합니다.
2. **add도 전체를 훑습니다.** 다음 id를 알려고 가장 큰 번호를 찾기 때문입니다.
3. **update/delete는 한 건을 고쳐도 12MB 전체를 다시 씁니다.** 가장 느리고 디스크 쓰기도 많습니다.
4. 조건이 넓은 search(`--limit` 없이)는 결과 건수만큼 메모리를 씁니다.

개선 방법 (효과가 큰 순서):

1. **저장소를 SQLite로 바꾸기** — 표준 라이브러리 `sqlite3`이라 제약 안에서 가능합니다. `date`, `category`에 인덱스를 걸면 검색·요약이 전체를 훑지 않고, update/delete는 한 행만 고칩니다. 저장 코드가 `storage.py`에 모여 있어서 서비스와 CLI는 그대로 두고 저장소 클래스만 바꾸면 됩니다.
2. JSONL을 유지한다면 **월별 파일로 나누기** (`transactions/2026-11.jsonl`) — summary/export `--month`는 그 달 파일만 읽고, update/delete도 한 달 파일만 다시 씁니다. list는 최근 달 파일부터 읽다가 N건이 차면 멈출 수 있습니다.
3. **다음 id를 따로 기록**(또는 파일 마지막 줄만 읽기) — add가 전체를 훑지 않게 됩니다.
4. 당장 할 수 있는 것: JSON 파싱 전에 문자열로 먼저 거르기 (예: `--month 2026-11`이면 `"2026-11-"`이 없는 줄은 파싱하지 않음).

### import CSV에 깨진 행이 섞였을 때

[services.py](budget_app/services.py)의 `import_csv`가 처리합니다.

1. **파일 단위 오류**(파일 없음, UTF-8 아님, 필수 헤더 없음)는 한 행도 가져오지 않고 오류로 끝냅니다(종료 코드 4 또는 1).
2. **모든 행을 먼저 검증합니다.** 이 단계에서는 저장 파일을 건드리지 않습니다. 검증은 add와 같은 `parse_*` 함수를 씁니다.
3. 틀린 행은 **CSV 줄 번호와 이유**를 모읍니다. 한 행에서 여러 컬럼이 틀리면 이유를 모두 적습니다.
4. 기본(**부분 성공**): 올바른 행만 한 번에 저장하고, 건너뛴 행 목록을 보여 줍니다.
5. `--strict`(**롤백과 같은 결과**): 하나라도 틀리면 한 건도 저장하지 않고 종료 코드 1로 끝냅니다. 검증을 저장보다 먼저 하기 때문에 되돌릴 것 자체가 생기지 않습니다.
6. 모든 행이 틀렸으면 "가져온 거래가 없습니다" 오류(종료 코드 1)입니다.

```text
$ python -m budget_app import --from samples/import_broken.csv
[부분 완료] imported=2, skipped=6
  새 id: TX-000017 ~ TX-000018
건너뛴 행:
  - 3행: date: 날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).
  - 4행: amount: 금액은 양수 정수여야 합니다: '-1500'
  - 5행: type: 허용되지 않은 타입입니다: 'spend'
  - 6행: category: 등록되지 않은 카테고리입니다: game
  - 7행: amount: 금액은 양수 정수여야 합니다: ''
  - 8행: 값의 개수가 헤더보다 많습니다 (메모에 쉼표가 있으면 큰따옴표로 감싸세요)
[힌트] 건너뛴 행만 고쳐서 새 CSV로 다시 import하세요. (이미 가져온 행을 다시 넣으면 중복됩니다)
```

이렇게 한 이유: 사용자가 믿을 수 있으려면 **무엇이 들어갔고 무엇이 안 들어갔는지 정확히 알아야** 합니다.

- 틀린 행을 조용히 버리지 않습니다 → 줄 번호와 이유를 보여 줍니다.
- 중간에 멈춰서 일부만 들어가는 일이 없습니다 → 검증을 다 끝낸 뒤 한 번에 씁니다.
- 가계부 import는 보통 "은행 내역 몇백 줄 중 몇 줄이 이상한" 경우라 기본은 부분 성공으로 했고, 전부 아니면 전무가 필요한 사람은 `--strict`를 쓰면 됩니다.
- 남은 한계: 같은 파일을 두 번 import하면 거래가 중복됩니다. 지금은 힌트로 안내만 하고, 개선한다면 행 내용(날짜·금액·메모)으로 중복을 검사하거나 건너뛴 행만 `rejected.csv`로 따로 저장해 고친 뒤 다시 넣게 할 수 있습니다.

## 테스트

```bash
python -m unittest
```

```text
.....................................
----------------------------------------------------------------------
Ran 37 tests in 4.753s

OK
```

| 파일 | 확인하는 것 |
|---|---|
| [tests/test_models.py](tests/test_models.py) | 날짜·월·금액·타입·태그 검증, dict 변환, update 패치 |
| [tests/test_storage.py](tests/test_storage.py) | id 발급, 재실행 후 데이터 유지, 제너레이터 여부, 없는 id/쓰기 실패 시 원본 보존, 깨진 줄 보고, 기본 카테고리, 예산 덮어쓰기 |
| [tests/test_services.py](tests/test_services.py) | 최신순, 검색 조건 5종, 월 요약·예산 사용률, 사용 중인 카테고리 삭제, import 부분 성공/strict, export → import 왕복 |
| [tests/test_cli.py](tests/test_cli.py) | 실제로 `python -m budget_app` 실행: 모든 명령 `--help`, add 재입력, 종료 코드 10가지, 스택트레이스가 나오지 않는지 |

## 파일 구성

| 경로 | 내용 |
|---|---|
| [budget_app/](budget_app) | 프로그램 (모듈 8개) |
| [tests/](tests) | 테스트 (`python -m unittest`) |
| [samples/](samples) | import용 샘플 CSV (정상 / 깨진 행 포함) |
| [docs/demo.md](docs/demo.md) | 전체 실행 결과 (명령 47개, 종료 코드 포함) |
| [scripts/make_demo.py](scripts/make_demo.py) | 빈 폴더에서 시나리오를 실제로 실행해 `docs/demo.md`를 다시 만드는 스크립트 (Linux/macOS) |
| [scripts/benchmark.py](scripts/benchmark.py) | 거래 10만 건 성능 측정 |
| [EVALUATION.md](EVALUATION.md) | 평가 항목별 답변 |

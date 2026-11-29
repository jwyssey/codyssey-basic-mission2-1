# 평가 항목별 답변

평가표의 **항목 1~4 질문 16개**를 원래 순서대로 정리했습니다. 답변마다 확인 방법과 근거(코드, 실행 결과) 링크를 달았습니다. 자세한 설명은 [README](README.md)에도 같은 내용이 있습니다.

## 먼저 실행해 보기

```bash
python -m budget_app --help
python -m budget_app import --from samples/import_sample.csv
python -m budget_app list --limit 5
python -m unittest            # 테스트 37개
```

평가 때 보여줄 순서:

1. `--help` → 명령 10개 ([demo 1](docs/demo.md#1-도움말---help))
2. `add`에서 잘못된 값 → 오류 + 힌트 + 재입력 ([demo 3](docs/demo.md#3-거래-추가-add--잘못된-값은-오류--힌트를-보여-주고-다시-묻습니다))
3. `budget set` → `summary` 예산 초과 경고 ([demo 7](docs/demo.md#7-예산과-월별-요약-budget-summary))
4. `import samples/import_broken.csv` 부분 성공 / `--strict` ([demo 4](docs/demo.md#4-csv-가져오기-import))
5. `delete --id TX-999999; echo $?` → 3 ([demo 12](docs/demo.md#12-오류-메시지와-종료-코드))
6. 코드: `storage.py`의 `atomic_open`, `iter_records` → `services.py`의 `latest_first` → `decorators.py`

---

## 항목 1 — 결과물 확인

### 1.1 add/list/search/summary/export/import/update/delete가 요구사항대로 동작하는가?

**답변:** 8개 명령 모두 동작합니다.

| 명령 | 요구사항 | 실행 결과 |
|---|---|---|
| add | 대화형 입력, 등록된 카테고리만, 저장 후 id 출력 | [demo 3](docs/demo.md#3-거래-추가-add--잘못된-값은-오류--힌트를-보여-주고-다시-묻습니다): 잘못된 날짜·타입·카테고리·금액을 다시 묻고 `[저장 완료] id=TX-000001` |
| list | 최신순, `--limit`(기본 10), 스트리밍 | [demo 5](docs/demo.md#5-목록-list--최신순) |
| search | `--from/--to`, `--category`, `--type`, `--q`, `--tag`, 최신순 | [demo 6](docs/demo.md#6-검색-search--최신순) |
| summary | 총수입/총지출/잔액, TOP N(`--top`), 데이터 없는 달 | [demo 7](docs/demo.md#7-예산과-월별-요약-budget-summary) |
| update | **옵션 방식으로 고정**, 없는 id 처리 | [demo 8](docs/demo.md#8-수정-update-옵션-방식과-삭제-delete) |
| delete | `--id`, 없는 id 처리 | [demo 8](docs/demo.md#8-수정-update-옵션-방식과-삭제-delete) |
| import | `--from <csv>`, 처리 건수 | [demo 4](docs/demo.md#4-csv-가져오기-import): `[완료] imported=15, skipped=0` |
| export | `--out <csv>` + `--month` 또는 `--from/--to` 필수, 처리 건수 | [demo 10](docs/demo.md#10-csv-내보내기-export): `[완료] nov.csv (12 records)` |

**확인:** `python -m unittest` — [tests/test_cli.py](tests/test_cli.py)가 실제로 `python -m budget_app`을 실행해 각 명령의 출력과 종료 코드를 검사합니다.

**근거:** [budget_app/cli.py](budget_app/cli.py) (`cmd_*` 함수), [docs/demo.md](docs/demo.md)

### 1.2 프로그램 재실행 후에도 거래/카테고리/예산 데이터가 유지되는가? (저장 파일 3개 이상)

**답변:** 유지됩니다. 명령 하나가 프로세스 하나라서, 모든 명령이 실행될 때마다 파일에서 다시 읽습니다.

| 파일 | 내용 |
|---|---|
| `data/transactions.jsonl` | 거래 |
| `data/categories.jsonl` | 카테고리 |
| `data/budgets.jsonl` | 월 예산 |

- 저장 위치는 기본 `./data`, `--data-dir`로 바꿀 수 있습니다.
- 파일이 없으면 처음 실행할 때 만들고 `[안내]` 메시지를 출력합니다. 카테고리 파일이 비어 있으면 기본 카테고리를 등록합니다(안 A).

**확인:** [demo 11](docs/demo.md#11-재실행-후에도-남아-있는-저장-파일) — 앞의 명령들이 남긴 파일 내용. 테스트 `test_ids_are_sequential_and_data_survives_restart`(저장소를 새로 열어 같은 데이터 확인), `test_add_retries_invalid_input_and_data_survives_restart`(add 후 새 프로세스에서 list).

**근거:** [budget_app/storage.py](budget_app/storage.py) — `TransactionRepository`, `CategoryStore`, `BudgetStore`

### 1.3 category add/list/remove가 정상 동작하는가? (삭제 시 사용 중인 카테고리 처리 포함)

**답변:**

- `category add`: 이름을 대화형으로 입력받습니다(`--name`으로도 가능). 이미 있는 이름은 막습니다.
- `category list`: 카테고리마다 사용 중인 거래 수를 함께 보여 줍니다.
- `category remove`: **사용 중이면 삭제를 막고**, `--replace <카테고리>`로 대체 카테고리를 주면 거래를 옮긴 뒤 삭제합니다. 거래를 먼저 옮기고 카테고리를 지우기 때문에 중간에 멈춰도 "없는 카테고리를 쓰는 거래"가 생기지 않습니다.

```text
$ python -m budget_app category remove --name cafe
[오류] 카테고리 'cafe'을(를) 쓰는 거래가 1건 있어 삭제할 수 없습니다.
[힌트] 거래를 다른 카테고리로 옮기면서 지우려면: category remove --name cafe --replace <카테고리>

$ python -m budget_app category remove --name cafe --replace food
[삭제 완료] category=cafe (거래 1건을 food(으)로 옮김)
```

**확인:** [demo 2](docs/demo.md#2-첫-실행과-카테고리-관리-category-addlistremove), [demo 9](docs/demo.md#9-사용-중인-카테고리-삭제), 테스트 `test_remove_in_use_category`

**근거:** [budget_app/services.py](budget_app/services.py) — `CategoryService.remove`

### 1.4 budget set이 저장되며, summary에서 예산 사용률/초과 여부가 출력되는가?

**답변:** `budget set --month YYYY-MM --amount <금액>`이 `budgets.jsonl`에 저장되고(같은 달은 덮어씀), summary에 사용률과 초과 여부가 나옵니다. add로 지출을 넣어 예산을 넘으면 저장 직후에도 경고합니다.

```text
$ python -m budget_app summary --month 2026-11 --top 3
[2026-11 월별 요약]
총 수입: 580,000원
총 지출: 208,500원
잔액: 371,500원
예산: 200,000원 (사용률 104.2%)
[경고] 예산을 8,500원 초과했습니다!
...
```

예산 안이면 `남은 예산: 3,500원`, 예산이 없으면 `예산: 설정 안 됨`을 출력합니다.

**확인:** [demo 7](docs/demo.md#7-예산과-월별-요약-budget-summary), 테스트 `test_summary_with_budget`, `test_budget_summary_and_warning`, `test_budget_set_replaces_same_month`

**근거:** `BudgetService.summarize`, `MonthlySummary.usage_rate` / `over_budget` ([services.py](budget_app/services.py))

### 1.5 import/export가 명시된 CSV 스키마(UTF-8, 헤더, 컬럼)로 동작하는가?

**답변:** 과제의 스키마 그대로입니다: `date,type,category,amount,memo,tags`, UTF-8, 헤더 포함.

- export는 이 순서로 헤더와 값을 씁니다. 쉼표가 들어간 메모·태그는 큰따옴표로 감쌉니다.
- import는 헤더 이름으로 컬럼을 찾고, 필수 컬럼(date, type, category, amount)이 없으면 한 행도 가져오지 않습니다. 엑셀 "CSV UTF-8"(BOM 포함)도 읽습니다.
- export한 파일을 그대로 다시 import할 수 있습니다(id는 CSV에 넣지 않고 import 때 새로 붙임).

**확인:** [demo 10](docs/demo.md#10-csv-내보내기-export)의 `cat nov.csv`와 export → import 왕복, 테스트 `test_export_then_import_round_trip`

**근거:** [budget_app/csv_io.py](budget_app/csv_io.py), [README — CSV 스키마](README.md#importexport-csv-스키마)

### 1.6 잘못된 입력/파일 오류에서 스택트레이스 없이 오류 메시지와 해결 힌트를 출력하는가?

**답변:** 예상한 오류는 모두 `AppError`(원인 + 힌트)로 올리고, `main()`을 감싼 `@handle_errors`가 두 줄로만 출력합니다.

```text
[오류] 가져올 파일이 없습니다: nothing.csv
[힌트] --from 경로가 맞는지 확인하세요.
```

| 상황 | 동작 |
|---|---|
| add에서 잘못된 날짜·타입·카테고리·금액 | 오류 + 힌트 후 그 항목만 다시 입력받음 |
| 옵션 값 오류 (`--month 2026-13`, `--amount -1`) | 오류 + 힌트, 종료 |
| 옵션 사용법 오류 (`--limit abc`, 필수 옵션 누락) | argparse 기본 출력 대신 같은 형식으로 출력 |
| import 파일 없음, UTF-8 아님, 헤더 오류 | 오류 + 힌트, 한 행도 가져오지 않음 |
| 저장 파일이 깨짐 | 몇 번째 줄인지 + 고치는 방법 |
| 예상 못한 버그 | 한 줄 요약 + 힌트, 스택트레이스는 `data/app.log`에만 |

**확인:** [demo 3](docs/demo.md#3-거래-추가-add--잘못된-값은-오류--힌트를-보여-주고-다시-묻습니다), [demo 12](docs/demo.md#12-오류-메시지와-종료-코드). [tests/test_cli.py](tests/test_cli.py)는 모든 실행 결과에 `Traceback`이 없는지 검사합니다.

**근거:** [budget_app/decorators.py](budget_app/decorators.py) `handle_errors`, [budget_app/errors.py](budget_app/errors.py)

### 1.7 오류 상황에서 종료 코드가 0이 아님을 확인할 수 있는가?

**답변:** 오류 종류마다 종료 코드를 나눴습니다.

| 코드 | 의미 |
|---:|---|
| 0 | 성공 |
| 1 | 입력값·규칙 오류 |
| 2 | 명령·옵션 사용법 오류 |
| 3 | 없는 데이터 (없는 id, 없는 카테고리) |
| 4 | 파일 오류 |
| 130 | Ctrl+C |

**확인:**

```bash
python -m budget_app delete --id TX-999999; echo $?       # 3
python -m budget_app summary --month 2026-13; echo $?     # 1
python -m budget_app export --out a.csv; echo $?          # 2
python -m budget_app import --from nothing.csv; echo $?   # 4
```

[docs/demo.md](docs/demo.md)는 명령마다 종료 코드를 적었고, 테스트 `test_error_exit_codes`가 10가지 오류 상황의 종료 코드를 검사합니다.

**근거:** [budget_app/errors.py](budget_app/errors.py) — 오류 클래스마다 `exit_code`

---

## 항목 2 — 구조 설계

### 2.1 코드가 3개 이상 모듈로 분리되어 있고, 각 모듈의 책임을 "어떻게" 나눴는지 설명할 수 있는가?

**답변:** 모듈 8개로 나눴고, 기준은 **"바뀌는 이유가 다르면 다른 모듈"**입니다.

| 모듈 | 책임 | 이 파일만 고치면 되는 경우 |
|---|---|---|
| `cli.py` | 명령/옵션 해석, 대화형 입력, 출력 | 화면 문구, 옵션 이름 |
| `services.py` | 가계부 규칙 | 사용 중 카테고리 처리, 최신순 기준, 예산 계산 |
| `storage.py` | JSONL 읽기/쓰기 | 저장 방식 변경 (예: SQLite) |
| `csv_io.py` | import/export CSV | CSV 형식 |
| `models.py` | dataclass, 입력값 검증 | 검증 규칙 (add/update/import에 모두 적용) |
| `decorators.py` | 오류 출력, 실행 로그·시간 | 오류/로그 형식 |
| `errors.py` | 오류 종류와 종료 코드 | 종료 코드 |
| `__main__.py` | `python -m budget_app` 진입점 | |

호출 방향은 `cli → services → storage → 파일` 한쪽으로만 흐릅니다. `services.py`는 출력하지 않고 결과를 값으로 돌려주기 때문에 화면 없이 테스트할 수 있습니다([tests/test_services.py](tests/test_services.py)).

**근거:** [README — 코드 구조와 책임 분리](README.md#코드-구조와-책임-분리)

### 2.2 최소 2개 이상의 클래스에 부여한 책임 경계를 "어떻게" 정했는지 설명할 수 있는가?

**답변:** 기준은 **"파일을 아는 클래스"와 "규칙을 아는 클래스"를 나누는 것**입니다.

| 파일을 아는 클래스 (storage.py) | 규칙을 아는 클래스 (services.py) |
|---|---|
| `TransactionRepository` — transactions.jsonl ↔ `Transaction`, id 발급, 안전한 update/delete | `TransactionService` — 등록된 카테고리만 허용, 최신순, 검색, import 검증 |
| `CategoryStore` — 카테고리 이름 목록 | `CategoryService` — 중복 금지, 사용 중이면 삭제 막기/대체 |
| `BudgetStore` — 월 예산 저장 | `BudgetService` — 월 요약, 사용률, 초과액 |

데이터 클래스(`Transaction`, `TransactionInput`, `TransactionPatch`, `Budget`)는 `frozen` dataclass로, 값만 가지고 파일이나 화면을 모릅니다.

경계 예시:

- "카테고리는 등록된 것이어야 한다"는 저장소가 아니라 `TransactionService._require_category`가 확인합니다. 저장소에 넣으면 거래 저장소가 카테고리 파일까지 알아야 하고, 서비스에 두면 add/update/import 세 경로에 같은 규칙이 걸립니다.
- "사용 중인 카테고리 삭제 금지"는 거래와 카테고리를 함께 봐야 하는 규칙이라 `CategoryService`가 두 저장소를 받아 처리합니다.
- 월 요약 계산(`MonthlySummary`)은 서비스가, `[경고] 예산을 ... 초과했습니다!` 문구는 CLI가 만듭니다.

**근거:** [budget_app/storage.py](budget_app/storage.py), [budget_app/services.py](budget_app/services.py), [README — 클래스와 책임 경계](README.md#클래스와-책임-경계)

### 2.3 파일 기반 update/delete를 "어떻게" 안전하게 처리했는지 설명할 수 있는가?

**답변:** **임시 파일에 다 쓴 뒤 `os.replace`로 바꿔치기**합니다 (`storage.py`의 `atomic_open`).

1. 원본을 한 줄씩 읽으면서 바뀐 내용을 같은 폴더의 임시 파일에 씁니다.
2. `flush` + `os.fsync`로 디스크에 기록합니다.
3. `os.replace(임시, 원본)` — 같은 폴더 안의 rename이라 한 번에 바뀝니다. 반쯤 쓰인 파일이 생기지 않습니다.
4. 도중에 예외(디스크 부족, Ctrl+C, 없는 id)가 나면 임시 파일만 지우고 원본은 그대로 둡니다.

- 없는 id는 파일을 끝까지 읽은 뒤 `NotFoundError`를 내므로 바꿔치기가 일어나지 않습니다 → 원본 바이트가 그대로입니다.
- add/import는 끝에 덧붙이기(write 한 번 + fsync), import는 검증을 모두 끝낸 뒤 한 번에 씁니다.
- 카테고리 삭제 + 대체는 거래를 먼저 옮기고 카테고리를 나중에 지웁니다.

**확인:** 테스트 `test_missing_id_leaves_file_untouched`(없는 id → 파일 바이트 동일, 임시 파일 없음), `test_failure_while_rewriting_keeps_original`(쓰는 도중 예외 → 원본 그대로)

**근거:** [budget_app/storage.py](budget_app/storage.py) `atomic_open`, `TransactionRepository.update` / `delete`, [README — 안전한 update/delete](README.md#updatedelete를-안전하게-처리한-방법)

---

## 항목 3 — 핵심 기법

### 3.1 list/search를 제너레이터로 스트리밍 처리한 방식을 "어떻게" 구현했고, "왜" 유리한지 설명할 수 있는가?

**답변:**

**어떻게** — 파일을 읽는 모든 경로가 제너레이터로 이어집니다.

```text
JsonlFile.iter_records()      for line in f: yield json.loads(line)    한 줄씩
  → TransactionRepository.__iter__()   yield Transaction.from_dict(...)     한 건씩
  → filter_transactions()      (tx for tx in source if 조건)               맞는 것만
  → latest_first()             heapq.nlargest(limit, ...)                  최신 N건만 유지
```

- 파일은 등록 순서라 최신 N건을 알려면 끝까지 봐야 합니다. 전부 모아 정렬하지 않고 `heapq.nlargest`가 크기 N의 힙만 유지합니다.
- search는 조건에 안 맞는 거래를 그 자리에서 버리고, 맞은 것만 정렬합니다.
- summary는 합계만, export는 한 건 읽고 한 줄 쓰기를 반복합니다.

**왜** — 거래 10만 건(12.3MB)으로 잰 결과([scripts/benchmark.py](scripts/benchmark.py)):

| 작업 | 시간 | 최대 메모리 |
|---|---:|---:|
| list --limit 10 (스트리밍) | 310 ms | 0.05 MB |
| summary --month (스트리밍) | 285 ms | 0.05 MB |
| 파일 전체를 리스트로 읽기 | 328 ms | 36.37 MB |

전체를 리스트로 읽으면 메모리가 건수에 비례해 늘지만(10만 건에 36MB), 스트리밍은 건수와 상관없이 거의 일정합니다.

**확인:** 테스트 `test_iteration_is_a_generator`

**근거:** [storage.py](budget_app/storage.py) `iter_records`, `__iter__` / [services.py](budget_app/services.py) `filter_transactions`, `latest_first`

### 3.2 데코레이터로 분리한 공통 기능이 무엇이며, "왜" 분리가 필요했는지 설명할 수 있는가?

**답변:**

| 데코레이터 | 붙인 곳 | 하는 일 |
|---|---|---|
| `@handle_errors` | `cli.main()` | 예외 → `[오류]`/`[힌트]` 출력 + 오류별 종료 코드. 예상 못한 예외의 스택트레이스는 로그 파일에만 |
| `@log_execution` | 명령 함수 13개 | 명령 이름, 성공/실패, 걸린 시간(ms)을 `data/app.log`에 기록 |

**왜** — 명령이 13개라 명령마다 `try/except` + 오류 출력 + 시간 측정 + 로그를 넣으면 같은 코드가 13번 반복되고, 형식을 바꿀 때 13곳을 고쳐야 합니다. 한 곳을 빠뜨리면 그 명령만 스택트레이스가 나옵니다. 데코레이터로 빼니 명령 함수에는 기능만 남고(`cmd_delete`는 3줄), 새 명령도 데코레이터만 붙이면 같은 오류 형식과 로그가 적용됩니다.

**확인:** [demo 13](docs/demo.md#13-실행-로그-log_execution-데코레이터) — `tail data/app.log`

**근거:** [budget_app/decorators.py](budget_app/decorators.py), [README — 데코레이터](README.md#데코레이터로-분리한-공통-기능)

### 3.3 타입 힌트를 적용해 얻는 이점을 실제 코드 예로 "어떻게" 확인했고 "왜" 도움이 되는지 설명할 수 있는가?

**답변:**

**어떻게** — 모든 함수에 타입을 달고 `mypy --strict`로 검사했습니다(`Success: no issues found in 9 source files`). mypy는 개발할 때 검사용으로만 썼고 실행에는 필요 없습니다. 일부러 틀린 코드를 넣어 보면 실행 전에 잡힙니다.

```python
return store.get(month).amount                 # get()은 Budget | None
TransactionInput(type="spend", ..., amount="15000", ...)
return repo[0].id                              # __iter__ → Iterator[Transaction]
```

```text
(mypy 출력 일부, 전체는 README의 타입 힌트 절)
error: Item "None" of "Budget | None" has no attribute "amount"  [union-attr]
error: Argument "type" to "TransactionInput" has incompatible type "Literal['spend']"; expected "Literal['income', 'expense']"  [arg-type]
error: Argument "amount" to "TransactionInput" has incompatible type "str"; expected "int"  [arg-type]
error: Value of type "TransactionRepository" is not indexable  [index]
```

**왜**

- `BudgetStore.get(...) -> Budget | None`: 예산이 없는 달은 실행해 봐야 터지는 버그인데, 타입 검사가 먼저 알려 줍니다. `MonthlySummary.budget: int | None`으로 이어져 summary가 "예산: 설정 안 됨"을 처리합니다.
- `TxType = Literal["income", "expense"]`: `"spend"` 같은 오타가 실행 전에 잡힙니다.
- `amount: int`: CSV에서 읽은 문자열을 그대로 넣는 실수가 잡힙니다.
- `Iterator[Transaction]`: 저장소를 리스트처럼 쓰지 못하게 해서 스트리밍 설계가 타입으로 지켜집니다.
- `log_execution(func: Callable[P, R]) -> Callable[P, R]`: 데코레이터를 붙여도 인자·반환 타입이 그대로 유지됩니다.

**근거:** [README — 타입 힌트](README.md#타입-힌트), [budget_app/models.py](budget_app/models.py), [budget_app/decorators.py](budget_app/decorators.py)

---

## 항목 4 — 설계 판단

### 4.1 JSONL과 CSV 중 선택한 저장 포맷의 장단점을 비교하고, "왜" 그 포맷을 택했는지 근거를 말할 수 있는가?

**답변:** **JSONL**을 골랐습니다.

| | JSONL | CSV |
|---|---|---|
| 장점 | 한 줄 = 한 건이 항상 성립 → 한 줄씩 읽는 제너레이터와 맞음 / 숫자·리스트(tags) 타입이 그대로 / 필드 추가가 쉬움 / 깨진 줄 번호를 정확히 알 수 있음 | 엑셀로 바로 열림 / 파일이 작음 |
| 단점 | 엑셀로 바로 못 엶 / 키 이름이 반복돼 파일이 큼 | 모든 값이 문자열 / tags 리스트를 문자열로 이어 붙여야 함 / 메모의 줄바꿈·따옴표 때문에 한 행이 여러 줄이 될 수 있음 |

**왜** — 저장 파일은 프로그램이 읽고 쓰는 것이라, 한 줄씩 안전하게 읽고 타입을 그대로 지키는 쪽이 중요했습니다. 특히 tags가 리스트라 CSV로 저장하면 "쉼표로 구분한 태그"를 CSV 칸 하나에 다시 넣는 이중 처리가 필요합니다. CSV의 장점(엑셀)은 사람이 주고받는 import/export에서 살렸습니다. **저장은 JSONL, 교환은 CSV**로 역할을 나눴습니다.

**근거:** [README — JSONL을 저장 포맷으로 고른 이유](README.md#jsonl을-저장-포맷으로-고른-이유)

### 4.2 거래가 10만 건으로 늘어난다면, 현재 구조에서 병목이 어디이며 "어떻게" 개선할지 설명할 수 있는가?

**답변:** 10만 건(12.3MB)으로 직접 재 봤습니다([scripts/benchmark.py](scripts/benchmark.py)).

| 작업 | 시간 | 최대 메모리 |
|---|---:|---:|
| list --limit 10 | 310 ms | 0.05 MB |
| search --category food --q 점심 | 291 ms | 1.74 MB |
| summary --month 2026-11 | 285 ms | 0.05 MB |
| add | 302 ms | 0.05 MB |
| update --id | 496 ms | 0.06 MB |
| delete --id | 486 ms | 0.06 MB |

메모리는 스트리밍 덕분에 문제없고, **병목은 시간**입니다.

1. 모든 명령이 파일 전체를 훑습니다(줄마다 JSON 파싱 + 검증). 파일이 날짜순이 아니라 `list --limit 10`도 끝까지 읽습니다.
2. add도 다음 id를 찾으려고 전체를 훑습니다.
3. update/delete는 한 건을 고쳐도 12MB 전체를 다시 씁니다 (가장 느림).
4. `--limit` 없는 넓은 search는 결과 건수만큼 메모리를 씁니다.

**개선** (효과가 큰 순서)

1. 저장소를 **SQLite**(표준 라이브러리 `sqlite3`)로 바꾸고 `date`, `category`에 인덱스 → 검색·요약이 전체를 훑지 않고, update/delete는 한 행만 고칩니다. 파일 입출력이 `storage.py`에 모여 있어서 저장소 클래스만 바꾸면 됩니다.
2. JSONL을 유지한다면 **월별 파일로 분할**(`transactions/2026-11.jsonl`) → 월 요약·export는 한 파일만, update/delete도 한 달 파일만 다시 씁니다.
3. **다음 id를 따로 기록** → add가 전체를 훑지 않습니다.
4. JSON 파싱 전에 문자열로 먼저 거르기 (예: `"2026-11-"`이 없는 줄은 건너뜀).

**근거:** [README — 거래가 10만 건으로 늘어난다면](README.md#거래가-10만-건으로-늘어난다면)

### 4.3 import CSV에 일부 깨진 행이 섞이면, "어떻게" 처리해 사용자 신뢰를 지킬지 (부분 성공/롤백/리포트) 설명할 수 있는가?

**답변:**

| 단계 | 처리 |
|---|---|
| 파일 단위 오류 (파일 없음, UTF-8 아님, 필수 헤더 없음) | 한 행도 가져오지 않고 오류 종료 |
| 1. 검증 | 모든 행을 먼저 검증. 이때는 저장 파일을 건드리지 않음 |
| 2. 리포트 | 틀린 행의 **CSV 줄 번호 + 이유**를 모음 (여러 컬럼이 틀리면 모두) |
| 3-a. 기본: **부분 성공** | 올바른 행만 한 번에 저장, 건너뛴 행 목록 출력 |
| 3-b. `--strict`: **롤백** | 하나라도 틀리면 한 건도 저장하지 않음 (종료 코드 1). 검증이 저장보다 먼저라 되돌릴 것 자체가 없음 |
| 모든 행이 틀림 | "가져온 거래가 없습니다" 오류 (종료 코드 1) |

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

사용자 신뢰는 **"무엇이 들어갔고 무엇이 안 들어갔는지 정확히 아는 것"**이라고 봤습니다.

- 틀린 행을 조용히 버리지 않습니다 → 줄 번호와 이유를 보여 줍니다.
- 중간에 멈춰 일부만 들어가는 일이 없습니다 → 검증을 다 끝낸 뒤 한 번에 씁니다.
- 기본을 부분 성공으로 한 이유: 수백 줄 중 몇 줄이 이상한 경우가 흔해서, 나머지를 먼저 반영하고 틀린 줄만 고쳐 다시 넣는 편이 낫습니다. 전부 아니면 전무가 필요하면 `--strict`를 씁니다.
- 남은 한계: 같은 파일을 두 번 import하면 중복됩니다. 개선한다면 행 내용으로 중복 검사, 건너뛴 행을 `rejected.csv`로 저장하는 방법이 있습니다.

**확인:** [demo 4](docs/demo.md#4-csv-가져오기-import), 테스트 `test_import_partial_success_reports_line_numbers`, `test_import_strict_keeps_nothing`, `test_import_partial_success`

**근거:** [budget_app/services.py](budget_app/services.py) `TransactionService.import_csv`, [budget_app/csv_io.py](budget_app/csv_io.py) `row_to_input`

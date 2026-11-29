# 실행 결과

빈 폴더에서 아래 명령을 차례로 실행한 실제 터미널 출력입니다.
대화형 입력(add 등)은 사용자가 입력한 값까지 그대로 보입니다. 각 명령 아래에 종료 코드를 적었습니다.

이 문서는 `python scripts/make_demo.py`로 다시 만들 수 있습니다.

## 1. 도움말 (--help)

모든 명령은 --help로 사용법을 볼 수 있습니다.

```text
$ python -m budget_app --help
usage: python -m budget_app [--help] [--data-dir DIR] <명령> ...

파일(JSONL)에 저장하는 콘솔 가계부

옵션:
  --help          사용법을 보여 주고 종료합니다
  --data-dir DIR  저장 폴더 (기본: ./data)

명령:
  <명령>
    add           거래 추가 (날짜/타입/카테고리/금액/메모/태그를 차례로 입력)
    list          거래 목록 (최신순)
    search        조건으로 거래 검색 (최신순)
    summary       월별 요약 (수입/지출/잔액, 지출 TOP N, 예산 사용률)
    budget        월 예산 설정/조회
    category      카테고리 추가/목록/삭제
    update        거래 수정 (옵션 방식: 바꿀 항목만 지정)
    delete        거래 삭제
    import        CSV에서 거래 가져오기
    export        조건에 맞는 거래를 CSV로 내보내기

예시:
  python -m budget_app add
  python -m budget_app list --limit 5
  python -m budget_app search --from 2026-11-01 --to 2026-11-30 --type expense
  python -m budget_app summary --month 2026-11 --top 3
  python -m budget_app <명령> --help    명령별 사용법
```

종료 코드: `0`

```text
$ python -m budget_app search --help
usage: python -m budget_app search [--data-dir DIR] [--help]
                                   [--from YYYY-MM-DD] [--to YYYY-MM-DD]
                                   [--category CATEGORY] [--type TYPE]
                                   [--q KEYWORD] [--tag TAG] [--limit N]

조건으로 거래 검색 (최신순)

옵션:
  --data-dir DIR       저장 폴더 (기본: ./data)
  --help               사용법을 보여 주고 종료합니다
  --from YYYY-MM-DD    이 날짜부터 (포함)
  --to YYYY-MM-DD      이 날짜까지 (포함)
  --category CATEGORY  카테고리
  --type TYPE          income 또는 expense
  --q KEYWORD          메모에 들어 있는 글자 (대소문자 무시)
  --tag TAG            태그 (대소문자 무시)
  --limit N            최대 개수 (기본: 전부)

예시:
  python -m budget_app search --from 2026-11-01 --to 2026-11-30 --category food
  python -m budget_app search --type income
  python -m budget_app search --q 점심 --tag meal
```

종료 코드: `0`

```text
$ python -m budget_app update --help
usage: python -m budget_app update [--data-dir DIR] [--help] --id ID
                                   [--date YYYY-MM-DD] [--type TYPE]
                                   [--category CATEGORY] [--amount AMOUNT]
                                   [--memo MEMO] [--tags TAGS]

거래 수정 (옵션 방식: 바꿀 항목만 지정)

옵션:
  --data-dir DIR       저장 폴더 (기본: ./data)
  --help               사용법을 보여 주고 종료합니다
  --id ID              수정할 거래 id (예: TX-000003)
  --date YYYY-MM-DD    날짜
  --type TYPE          income 또는 expense
  --category CATEGORY  카테고리 (등록된 것만)
  --amount AMOUNT      금액 (양수 정수)
  --memo MEMO          메모
  --tags TAGS          태그 (쉼표 구분, 기존 태그를 통째로 바꿈)

지정한 항목만 바뀌고 나머지는 그대로입니다. --memo "", --tags ""는 값을 비웁니다.

예시:
  python -m budget_app update --id TX-000003 --amount 12000 --memo 저녁
```

종료 코드: `0`

## 2. 첫 실행과 카테고리 관리 (category add/list/remove)

저장 파일이 없으면 data/ 폴더에 3개 파일을 만들고, 카테고리가 비어 있으면 기본 카테고리를 등록합니다.

```text
$ python -m budget_app category list
[안내] 저장 파일을 만들었습니다: data/ (transactions.jsonl, categories.jsonl, budgets.jsonl)
[안내] 카테고리가 비어 있어 기본 카테고리를 등록했습니다: food, transport, rent, shopping, salary, allowance, etc (category add/remove로 바꿀 수 있습니다)
- food (거래 0건)
- transport (거래 0건)
- rent (거래 0건)
- shopping (거래 0건)
- salary (거래 0건)
- allowance (거래 0건)
- etc (거래 0건)
```

종료 코드: `0`

category add는 이름을 대화형으로 입력받습니다.

```text
$ python -m budget_app category add
카테고리명: cafe
[저장 완료] category=cafe
```

종료 코드: `0`

이미 있는 카테고리는 다시 추가할 수 없습니다.

```text
$ python -m budget_app category add --name food
[오류] 이미 등록된 카테고리입니다: food
[힌트] category list로 목록을 확인하세요.
```

종료 코드: `1`

## 3. 거래 추가 (add) — 잘못된 값은 오류 + 힌트를 보여 주고 다시 묻습니다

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

종료 코드: `0`

## 4. CSV 가져오기 (import)

정상 CSV 15행

```text
$ python -m budget_app import --from samples/import_sample.csv
[완료] imported=15, skipped=0
  새 id: TX-000002 ~ TX-000016
```

종료 코드: `0`

깨진 행이 섞인 CSV를 --strict로 가져오면 한 건도 반영하지 않습니다 (롤백).

```text
$ python -m budget_app import --from samples/import_broken.csv --strict
건너뛴 행:
  - 3행: date: 날짜 형식이 올바르지 않습니다 (YYYY-MM-DD).
  - 4행: amount: 금액은 양수 정수여야 합니다: '-1500'
  - 5행: type: 허용되지 않은 타입입니다: 'spend'
  - 6행: category: 등록되지 않은 카테고리입니다: game
  - 7행: amount: 금액은 양수 정수여야 합니다: ''
  - 8행: 값의 개수가 헤더보다 많습니다 (메모에 쉼표가 있으면 큰따옴표로 감싸세요)
[오류] 오류 행이 6개 있어 한 건도 가져오지 않았습니다 (--strict).
[힌트] 위 행을 고친 뒤 다시 가져오세요. 올바른 행만 먼저 가져오려면 --strict 없이 실행하세요.
```

종료 코드: `1`

--strict 없이 가져오면 올바른 행만 반영하고(부분 성공) 건너뛴 행과 이유를 알려 줍니다.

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

종료 코드: `0`

## 5. 목록 (list) — 최신순

```text
$ python -m budget_app list --limit 5
TX-000001 | 2026-11-28 | expense | food | 9,000 | 학식 | #meal
TX-000016 | 2026-11-27 | expense | shopping | 25,000 | 책 | #study
TX-000015 | 2026-11-21 | expense | food | 31,000 | 생일 모임 | #meal #friends
TX-000014 | 2026-11-18 | expense | etc | 15,000 | 동아리 회비 | #club
TX-000013 | 2026-11-15 | income | salary | 280,000 | 편의점 아르바이트 | #part-time
```

종료 코드: `0`

## 6. 검색 (search) — 최신순

기간 + 타입

```text
$ python -m budget_app search --from 2026-11-01 --to 2026-11-10 --type expense
[검색 결과] 5건 (최신순)
TX-000012 | 2026-11-10 | expense | food | 12,500 | 카페, 디저트 | #cafe
TX-000011 | 2026-11-08 | expense | shopping | 59,000 | 겨울 니트
TX-000010 | 2026-11-04 | expense | transport | 30,000 | 교통카드 충전
TX-000017 | 2026-11-03 | expense | food | 6,500 | 편의점 도시락 | #meal
TX-000009 | 2026-11-02 | expense | food | 7,000 | 학식 | #meal
```

종료 코드: `0`

카테고리 + 메모 키워드

```text
$ python -m budget_app search --category food --q 학식
[검색 결과] 3건 (최신순)
TX-000001 | 2026-11-28 | expense | food | 9,000 | 학식 | #meal
TX-000009 | 2026-11-02 | expense | food | 7,000 | 학식 | #meal
TX-000003 | 2026-10-03 | expense | food | 8,500 | 학식 | #meal
```

종료 코드: `0`

태그

```text
$ python -m budget_app search --tag friends
[검색 결과] 2건 (최신순)
TX-000015 | 2026-11-21 | expense | food | 31,000 | 생일 모임 | #meal #friends
TX-000007 | 2026-10-25 | expense | food | 23,000 | 친구랑 저녁 | #meal #friends
```

종료 코드: `0`

## 7. 예산과 월별 요약 (budget, summary)

```text
$ python -m budget_app budget set --month 2026-11 --amount 200000
[저장 완료] 2026-11 예산 200,000원
```

종료 코드: `0`

```text
$ python -m budget_app summary --month 2026-11 --top 3
[2026-11 월별 요약]
총 수입: 580,000원
총 지출: 196,500원
잔액: 383,500원
예산: 200,000원 (사용률 98.2%)
남은 예산: 3,500원

지출 TOP 3
1) shopping 84,000원
2) food 66,000원
3) transport 31,500원
```

종료 코드: `0`

지출을 추가해서 예산을 넘으면 add 직후에도 경고합니다.

```text
$ python -m budget_app add
날짜(YYYY-MM-DD): 2026-11-29
타입(income/expense): expense
카테고리(food, transport, rent, shopping, salary, allowance, etc, cafe): etc
금액(양수): 12000
메모(선택): 동아리 회식
태그(쉼표로 구분, 없으면 엔터): club,friends
[저장 완료] id=TX-000019
[경고] 2026-11 지출이 예산을 8,500원 초과했습니다 (사용률 104.2%).
```

종료 코드: `0`

```text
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
```

종료 코드: `0`

같은 달 예산을 다시 저장하면 바뀝니다.

```text
$ python -m budget_app budget set --month 2026-11 --amount 250000
[저장 완료] 2026-11 예산 250,000원 (이전 200,000원)
```

종료 코드: `0`

```text
$ python -m budget_app budget set --month 2026-10 --amount 150000
[저장 완료] 2026-10 예산 150,000원
```

종료 코드: `0`

```text
$ python -m budget_app budget list
2026-10 | 150,000원
2026-11 | 250,000원
```

종료 코드: `0`

```text
$ python -m budget_app summary --month 2026-10
[2026-10 월별 요약]
총 수입: 550,000원
총 지출: 103,500원
잔액: 446,500원
예산: 150,000원 (사용률 69.0%)
남은 예산: 46,500원

지출 TOP 3
1) shopping 42,000원
2) food 31,500원
3) transport 30,000원
```

종료 코드: `0`

거래가 없는 달

```text
$ python -m budget_app summary --month 2026-12
[2026-12 월별 요약]
데이터 없음: 2026-12에 기록된 거래가 없습니다.
예산: 설정 안 됨 (budget set --month 2026-12 --amount <금액>으로 설정)
```

종료 코드: `0`

## 8. 수정 (update, 옵션 방식)과 삭제 (delete)

지정한 항목만 바뀝니다.

```text
$ python -m budget_app update --id TX-000003 --amount 8000 --memo "학식 할인"
[수정 완료] TX-000003
  변경 전: TX-000003 | 2026-10-03 | expense | food | 8,500 | 학식 | #meal
  변경 후: TX-000003 | 2026-10-03 | expense | food | 8,000 | 학식 할인 | #meal
```

종료 코드: `0`

```text
$ python -m budget_app update --id TX-000012 --category cafe
[수정 완료] TX-000012
  변경 전: TX-000012 | 2026-11-10 | expense | food | 12,500 | 카페, 디저트 | #cafe
  변경 후: TX-000012 | 2026-11-10 | expense | cafe | 12,500 | 카페, 디저트 | #cafe
```

종료 코드: `0`

없는 id

```text
$ python -m budget_app update --id TX-000999 --amount 1000
[오류] id=TX-000999 거래가 없습니다.
[힌트] list 또는 search로 id를 확인하세요.
```

종료 코드: `3`

```text
$ python -m budget_app delete --id TX-000017
[삭제 완료] TX-000017 | 2026-11-03 | expense | food | 6,500 | 편의점 도시락 | #meal
```

종료 코드: `0`

```text
$ python -m budget_app delete --id TX-000017
[오류] id=TX-000017 거래가 없습니다.
[힌트] list 또는 search로 id를 확인하세요.
```

종료 코드: `3`

## 9. 사용 중인 카테고리 삭제

거래가 쓰고 있으면 삭제를 막습니다.

```text
$ python -m budget_app category remove --name cafe
[오류] 카테고리 'cafe'을(를) 쓰는 거래가 1건 있어 삭제할 수 없습니다.
[힌트] 거래를 다른 카테고리로 옮기면서 지우려면: category remove --name cafe --replace <카테고리>
```

종료 코드: `1`

--replace로 대체 카테고리를 주면 거래를 옮긴 뒤 삭제합니다.

```text
$ python -m budget_app category remove --name cafe --replace food
[삭제 완료] category=cafe (거래 1건을 food(으)로 옮김)
```

종료 코드: `0`

```text
$ python -m budget_app category list
- food (거래 6건)
- transport (거래 3건)
- rent (거래 0건)
- shopping (거래 3건)
- salary (거래 2건)
- allowance (거래 2건)
- etc (거래 2건)
```

종료 코드: `0`

## 10. CSV 내보내기 (export)

```text
$ python -m budget_app export --out nov.csv --month 2026-11
[완료] nov.csv (12 records)
```

종료 코드: `0`

```text
$ cat nov.csv
date,type,category,amount,memo,tags
2026-11-28,expense,food,9000,학식,meal
2026-11-01,income,allowance,300000,11월 용돈,
2026-11-02,expense,food,7000,학식,meal
2026-11-04,expense,transport,30000,교통카드 충전,
2026-11-08,expense,shopping,59000,겨울 니트,
2026-11-10,expense,food,12500,"카페, 디저트",cafe
2026-11-15,income,salary,280000,편의점 아르바이트,part-time
2026-11-18,expense,etc,15000,동아리 회비,club
2026-11-21,expense,food,31000,생일 모임,"meal,friends"
2026-11-27,expense,shopping,25000,책,study
2026-11-13,expense,transport,1500,버스,
2026-11-29,expense,etc,12000,동아리 회식,"club,friends"
```

종료 코드: `0`

```text
$ python -m budget_app export --out oct.csv --from 2026-10-01 --to 2026-10-31
[완료] oct.csv (6 records)
```

종료 코드: `0`

export한 파일은 같은 스키마라 그대로 다시 import할 수 있습니다 (다른 저장 폴더에 가져와 확인).

```text
$ python -m budget_app --data-dir copy_data import --from oct.csv
[안내] 저장 파일을 만들었습니다: copy_data/ (transactions.jsonl, categories.jsonl, budgets.jsonl)
[안내] 카테고리가 비어 있어 기본 카테고리를 등록했습니다: food, transport, rent, shopping, salary, allowance, etc (category add/remove로 바꿀 수 있습니다)
[완료] imported=6, skipped=0
  새 id: TX-000001 ~ TX-000006
```

종료 코드: `0`

조건(--month 또는 --from/--to) 없이는 내보내지 않습니다.

```text
$ python -m budget_app export --out all.csv
[오류] 내보낼 조건이 없습니다.
[힌트] --month YYYY-MM 또는 --from YYYY-MM-DD --to YYYY-MM-DD 중 하나 이상을 지정하세요.
```

종료 코드: `2`

## 11. 재실행 후에도 남아 있는 저장 파일

명령마다 새 프로세스로 실행되므로, 위의 모든 결과는 파일에서 다시 읽은 것입니다.

```text
$ ls data
app.log  budgets.jsonl	categories.jsonl  transactions.jsonl
```

종료 코드: `0`

```text
$ head -n 3 data/transactions.jsonl
{"id": "TX-000001", "type": "expense", "date": "2026-11-28", "amount": 9000, "category": "food", "memo": "학식", "tags": ["meal"]}
{"id": "TX-000002", "type": "income", "date": "2026-10-01", "amount": 300000, "category": "allowance", "memo": "10월 용돈", "tags": []}
{"id": "TX-000003", "type": "expense", "date": "2026-10-03", "amount": 8000, "category": "food", "memo": "학식 할인", "tags": ["meal"]}
```

종료 코드: `0`

```text
$ cat data/categories.jsonl
{"name": "food"}
{"name": "transport"}
{"name": "rent"}
{"name": "shopping"}
{"name": "salary"}
{"name": "allowance"}
{"name": "etc"}
```

종료 코드: `0`

```text
$ cat data/budgets.jsonl
{"month": "2026-10", "amount": 150000}
{"month": "2026-11", "amount": 250000}
```

종료 코드: `0`

## 12. 오류 메시지와 종료 코드

입력값 오류 → 1

```text
$ python -m budget_app summary --month 2026-13
[오류] 월 형식이 올바르지 않습니다 (YYYY-MM): '2026-13'
[힌트] 예: 2026-11
```

종료 코드: `1`

옵션 사용법 오류 → 2

```text
$ python -m budget_app list --limit abc
[오류] 명령어 사용법이 올바르지 않습니다: argument --limit: 정수가 아닙니다: 'abc'
[힌트] python -m budget_app list --help로 사용법을 확인하세요.
```

종료 코드: `2`

```text
$ python -m budget_app update --id TX-000001
[오류] 바꿀 항목이 없습니다.
[힌트] --date, --type, --category, --amount, --memo, --tags 중 하나 이상을 함께 쓰세요.
```

종료 코드: `2`

파일 오류 → 4

```text
$ python -m budget_app import --from nothing.csv
[오류] 가져올 파일이 없습니다: nothing.csv
[힌트] --from 경로가 맞는지 확인하세요.
```

종료 코드: `4`

저장 파일이 깨진 경우 (복사본에 깨진 줄을 넣어 확인) → 4

```text
$ cp -r data broken && echo '{깨진 줄' >> broken/transactions.jsonl && python -m budget_app --data-dir broken list
[오류] transactions.jsonl 19번째 줄을 읽을 수 없습니다 (JSON 형식이 아닙니다).
[힌트] broken/transactions.jsonl 파일을 열어 19번째 줄을 고치거나 지운 뒤 다시 실행하세요.
```

종료 코드: `4`

입력 도중 끝남(EOF) → 2

```text
$ echo 2026-11-30 | python -m budget_app add
날짜(YYYY-MM-DD): 타입(income/expense): [오류] 입력이 끝나서 저장하지 못했습니다.
[힌트] 터미널에서 직접 실행해 값을 차례로 입력하세요.
```

종료 코드: `2`

## 13. 실행 로그 (log_execution 데코레이터)

명령마다 성공/실패와 걸린 시간이 data/app.log에 남습니다. 화면에는 보이지 않습니다.

```text
$ tail -n 6 data/app.log
2026-11-30 06:12:26,115 INFO cmd_export 성공 (3.9ms)
2026-11-30 06:12:26,340 WARNING cmd_export 실패 (0.0ms) UsageError: 내보낼 조건이 없습니다.
2026-11-30 06:12:26,455 WARNING cmd_summary 실패 (0.0ms) ValidationError: 월 형식이 올바르지 않습니다 (YYYY-MM): '2026-13'
2026-11-30 06:12:26,672 WARNING cmd_update 실패 (0.0ms) UsageError: 바꿀 항목이 없습니다.
2026-11-30 06:12:26,781 WARNING cmd_import 실패 (0.1ms) StorageError: 가져올 파일이 없습니다: nothing.csv
2026-11-30 06:12:26,999 WARNING cmd_add 실패 (0.1ms) UsageError: 입력이 끝나서 저장하지 못했습니다.
```

종료 코드: `0`

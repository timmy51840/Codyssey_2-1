# 나만의 용돈 기입장

[![CLI tests](https://github.com/timmy51840/Codyssey_2-1/actions/workflows/test.yml/badge.svg)](https://github.com/timmy51840/Codyssey_2-1/actions/workflows/test.yml)

Codyssey 2-1 · Python과 Git 심화

터미널에서 수입과 지출을 기록하고, 한 달 동안 어디에 얼마를 썼는지 확인하는 프로그램입니다. **Python 3.10 이상**의 표준 라이브러리만 사용합니다. 장부는 로컬 폴더에 저장되며 인터넷 연결이나 패키지 설치가 필요 없습니다.

## 시작하기

```sh
git clone https://github.com/timmy51840/Codyssey_2-1.git
cd Codyssey_2-1
python --version
python -m budget_app --help
```

저장소 최상위 폴더에서 실행하세요. 환경에 따라 `python` 대신 `python3` 또는 Windows의 `py -3`을 사용할 수 있습니다. 모든 명령과 하위 명령은 `--help`를 지원합니다.

### 예제 장부로 월별 보고서 확인하기

아래 명령은 [예제 거래 6건](examples/sample.csv)을 실사용 장부와 분리된 `./demo`에 넣습니다. 빈 폴더에서 **처음 한 번만** 가져오세요. 같은 파일을 다시 가져오면 새 ID로 다시 등록됩니다.

```sh
python -m budget_app --data-dir demo import --from examples/sample.csv
python -m budget_app --data-dir demo list --limit 3
python -m budget_app --data-dir demo budget set --month 2026-01 --amount 500000
python -m budget_app --data-dir demo summary --month 2026-01 --top 3
```

```text
[2026-01 월별 요약]
총수입        3,000,000원
총지출          215,000원
잔액          2,785,000원
예산            500,000원  (사용률 43.0%)
남은 예산 285,000원

카테고리별 지출 TOP 3
1) rent                150,000원
2) food                 45,000원
3) transport            20,000원
```

1월 거래 5건만 합산합니다. 나머지 한 건은 2월 지출입니다. **잔액**은 수입에서 지출을 뺀 금액이고, **남은 예산**은 설정한 예산에서 지출을 뺀 금액입니다. 예산을 200000원으로 낮추고 같은 월을 다시 조회하면 사용률 107.5%와 초과액 15,000원이 나옵니다.

## 내 장부 사용하기

아래부터는 기본 장부 `./data`를 사용합니다. 예제 장부에서 계속 연습할 때는 각 명령에 `--data-dir demo`를 붙이세요. 첫 실행 시 폴더와 파일이 생깁니다.

### 거래 추가

`add`는 대화형입니다. 빈 장부에서 처음 등록하는 예입니다.

```text
$ python -m budget_app add
날짜 (YYYY-MM-DD): 2026-01-15
유형 (income/expense): expense
등록된 카테고리  food, transport, rent, salary, etc
카테고리: food
금액 (원): 15000
메모 (선택): 점심
태그 (쉼표로 구분, 선택): 식사,친구
[저장 완료] id=TX-000001
```

날짜는 실제 달력에 있는 날짜로, 금액은 쉼표 없이 원 단위 양의 정수로 입력합니다. 수입은 `income`, 지출은 `expense`입니다. 메모와 태그는 Enter로 건너뛸 수 있습니다. 잘못 입력하면 원인과 힌트를 출력하고 저장하지 않습니다.

### 조회와 검색

```sh
python -m budget_app list --limit 10
python -m budget_app search --from 2026-01-01 --to 2026-01-31 --type expense
python -m budget_app search --category food --q 점심 --tag 친구
```

- 거래일이 최신인 순서로 표시합니다. 날짜가 같으면 ID 번호가 큰 거래부터 표시합니다. `list`의 기본 건수는 10건입니다.
- `search`는 지정한 조건을 모두 만족하는 거래를 표시합니다. 시작일과 종료일을 포함하며 한쪽만 지정할 수도 있습니다. `--q`는 대소문자를 구분하지 않는 메모 부분 검색, `--tag`는 태그 하나의 정확한 일치입니다.
- 긴 메모나 태그는 표 바로 아래에 전체 내용을 표시합니다. 한글과 영문이 섞인 표는 고정폭 글꼴과 80칸 이상 너비에서 읽기 좋습니다.

### 수정과 삭제

`update`는 **옵션 방식**입니다. `list`로 ID를 확인하고 바꿀 값만 지정합니다. 거래일을 바꾸면 새 날짜에 맞춰 위치가 바뀝니다. 삭제는 즉시 반영되므로 필요한 경우 먼저 백업하세요.

```sh
python -m budget_app update --id TX-000001 --amount 12000 --memo "점심 할인" --tags 식사,친구
python -m budget_app update --id TX-000001 --date 2026-01-16 --type expense --category food
python -m budget_app backup
python -m budget_app delete --id TX-000001
```

### 월 예산과 카테고리

```sh
python -m budget_app budget set --month 2026-01 --amount 500000
python -m budget_app budget show --month 2026-01
python -m budget_app summary --month 2026-01 --top 3
python -m budget_app category list
python -m budget_app category add --name 교재비
python -m budget_app category remove --name 교재비
```

같은 달의 예산을 다시 설정하면 새 금액으로 바뀝니다. 사용률은 지출 ÷ 예산 × 100이며, 초과 여부는 반올림 전 원 단위로 판단합니다. 거래가 없는 달에는 ‘데이터 없음’을 표시합니다. 카테고리별 지출은 합계가 큰 순서로 기본 3개를 보여 주며, 동률이면 이름순입니다.

카테고리 이름을 생략하면 직접 묻습니다. 빈 카테고리 파일에는 기본 5개를 채웁니다. 거래나 반복 규칙에서 사용 중인 카테고리와 마지막 카테고리는 삭제할 수 없습니다.

### CSV 가져오기와 내보내기

```sh
python -m budget_app import --from examples/sample.csv
python -m budget_app export --out january.csv --month 2026-01
python -m budget_app export --out week.csv --from 2026-01-12 --to 2026-01-18
```

**UTF-8, 헤더 포함** 형식입니다. 가져올 때는 UTF-8 BOM도 허용합니다. 내보내려면 월 하나 또는 시작일·종료일 한 쌍을 지정하세요. 기존 출력 파일은 성공 시 교체되며, 결과가 없으면 헤더만 저장합니다.

| 열 | 필수 | 형식 |
|---|---|---|
| `date` | 예 | `YYYY-MM-DD` |
| `type` | 예 | `income` 또는 `expense` |
| `category` | 예 | 장부에 등록된 이름 |
| `amount` | 예 | 1~15자리 양의 정수, 원 단위 |
| `memo` | 아니요 | 문자열 |
| `tags` | 아니요 | 쉼표로 구분한 태그 |

```csv
date,type,category,amount,memo,tags
2026-01-15,expense,food,15000,"점심, 커피","식사,친구"
```

가져올 때 선택 열은 생략할 수 있습니다. 모르는 열, 중복 헤더, 잘못된 값이 있으면 전체 등록을 취소합니다. 내보낸 CSV는 거래 교환용입니다. ID와 반복 생성 기록, 카테고리 설정, 예산까지 복원하려면 ZIP 백업을 사용하세요.

### 반복 거래

```sh
python -m budget_app recurring add --day 31 --type expense --category rent --amount 150000 --memo 월세
python -m budget_app recurring list
python -m budget_app recurring run --month 2026-02
```

`run`을 실행하면 지정한 월의 거래를 규칙별로 생성합니다. 짧은 달에는 마지막 날을 사용합니다. 같은 규칙과 월로 만든 거래가 남아 있으면 중복 생성하지 않습니다. 날짜를 수정해도 생성 기록은 유지됩니다. 생성한 거래를 삭제하고 그 달을 다시 실행하면 새로 생성됩니다.

규칙 삭제는 `python -m budget_app recurring remove --id R-0123456789ab`처럼 실행합니다. 예시 ID를 `recurring list`에 나타난 실제 ID로 바꾸세요. 과거 거래는 유지됩니다.

## 파일 저장과 복원

저장 위치는 현재 작업 폴더 기준 `./data`입니다. `--data-dir "내 장부"`처럼 다른 폴더를 지정할 수 있습니다. 각 JSONL 파일에는 한 줄에 JSON 객체 한 개를 UTF-8로 기록합니다.

| 파일 | 저장 정보 |
|---|---|
| `transactions.jsonl` | 거래 ID, 날짜, 유형, 카테고리, 금액, 메모, 태그 배열, 반복 생성 표시 |
| `categories.jsonl` | 카테고리 이름 |
| `budgets.jsonl` | 연월과 예산 금액 |
| `recurring.jsonl` | 반복 규칙 ID, 매월 적용할 일자와 거래 내용 |
| `sequence.jsonl` | 삭제한 번호의 재사용을 막기 위한 마지막 발급 번호 |

`python -m budget_app backup`을 실행하면 장부 폴더 안에 `backups/budget-YYYYMMDD-HHMMSS-ffffff.zip`이 생깁니다. 복원할 때는 다음 순서로 진행하세요.

1. ZIP 안의 JSONL 파일 5개를 모두 새 폴더 `restored`에 풉니다.
2. `python -m budget_app --data-dir restored list`로 거래를 확인하고 `summary`로 월 합계를 비교합니다.
3. 확인한 폴더를 `--data-dir restored`로 계속 사용합니다. 여러 시점의 파일을 섞거나 JSONL을 직접 편집하면 정렬과 거래 번호가 어긋날 수 있습니다.

기본 장부, JSONL, ZIP, 내보낸 CSV는 Git 추적에서 제외합니다. 장부와 백업은 평문이므로 개인 저장 공간에 두세요.

## 코드로 살펴보는 과제 목표

| 역할 | 담당 코드 | 예시 |
|---|---|---|
| 모델 | [models.py](budget_app/models.py) | `Transaction`이 날짜, 유형, 금액, 태그 형식을 검증합니다. |
| 저장소 | [storage.py](budget_app/storage.py) | JSONL을 읽고 임시 파일을 사용해 원본을 교체합니다. |
| 서비스 | [service.py](budget_app/service.py) | 거래를 검색하고 카테고리별 지출을 집계합니다. |
| 명령과 출력 | [cli.py](budget_app/cli.py) · [display.py](budget_app/display.py) | 사용자 입력과 인자를 받아 표나 안내 문구로 출력합니다. |
| 파일 교환 | [csv_io.py](budget_app/csv_io.py) · [ordering.py](budget_app/ordering.py) | CSV를 검사하고 새 거래를 정렬해 기존 장부에 합칩니다. |

**제너레이터를 쓰는 이유**

`list --limit 3`을 실행하면 `Repository.transactions()`가 거래를 한 건씩 내보내고 `islice`가 3건에서 요청을 멈춥니다. 정렬된 상태로 저장하므로 조회할 때 전체 거래를 메모리에 담지 않습니다. 검색도 `yield`로 일치한 건을 바로 전달합니다. 월 요약은 카테고리별 합계만 누적합니다.

**저장 중 문제가 생기면**

쓰기 작업은 기존 거래를 순회해 같은 폴더의 임시 파일에 새 장부를 만들고, 쓰기와 동기화에 성공하면 `os.replace`로 교체합니다. 큰 CSV는 1,024건씩 나눠 정렬한 뒤 임시 파일끼리 병합합니다. 장부 폴더의 `.budget.lock`은 명령 실행 중 동시 변경을 막습니다. 원자적 교체의 단위는 파일 하나입니다. 번호를 먼저 기록한 직후 저장이 중단되면 번호 사이에 빈칸이 생길 수 있습니다.

**데코레이터와 타입 힌트**

[`@handle_errors`](budget_app/__main__.py)가 명령 실행을 감싸 공통 오류를 원인과 힌트로 출력합니다. 정상 종료 코드는 0, 오류는 1입니다. `search(...) -> Iterator[Transaction]`은 거래를 한 건씩 반환하고 `summary(month: str) -> Summary`는 월 문자열을 받아 하나의 집계 객체를 반환합니다. 타입 힌트는 입출력 형태를 설명하고, 잘못된 날짜나 음수 금액은 실행 중 검증 함수가 거릅니다.

## 검사

```sh
python -m unittest discover -v
```

[테스트](tests)는 임시 폴더에서 실제 명령을 실행해 저장과 재실행, 조회 순서, CSV 왕복, 월별 계산, 파일 교체 실패, 동시 실행, 백업 복원, 반복 거래 등을 확인합니다. GitHub Actions에서도 Windows와 Linux에 각각 Python 3.10과 3.14를 사용해 같은 검사를 실행합니다.

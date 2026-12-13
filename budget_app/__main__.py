"""공통 예외 처리와 프로세스 종료 코드."""

import csv
import sys
from collections.abc import Callable
from functools import wraps

from .cli import run
from .models import BudgetError


def handle_errors(command: Callable[[], None]) -> Callable[[], int]:
    @wraps(command)
    def wrapped() -> int:
        try:
            command()
            return 0
        except BudgetError as exc:
            reason, hint = str(exc), exc.hint
        except (KeyboardInterrupt, EOFError):
            reason, hint = "입력이 중단되었습니다.", "명령을 다시 실행해 필요한 값을 끝까지 입력하세요."
        except UnicodeError:
            reason, hint = "문자 인코딩 오류입니다.", "파일과 터미널의 UTF-8 설정을 확인하세요."
        except csv.Error as exc:
            reason, hint = f"CSV 형식 오류입니다. {exc}", "쉼표, 따옴표와 필드 길이를 확인하세요."
        except OSError as exc:
            reason, hint = str(exc), "파일 경로, 쓰기 권한과 남은 공간을 확인하세요."
        except Exception as exc:
            reason, hint = f"{type(exc).__name__} 오류가 발생했습니다.", "입력값과 장부 파일 형식을 확인하세요."
        print(f"[오류] {reason}\n[힌트] {hint}", file=sys.stderr)
        return 1

    return wrapped


@handle_errors
def main() -> None:
    run()


if __name__ == "__main__":
    sys.exit(main())

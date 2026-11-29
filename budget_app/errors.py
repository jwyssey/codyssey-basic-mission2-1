"""사용자에게 보여 줄 오류 종류와 종료 코드.

프로그램이 예상할 수 있는 오류는 모두 AppError로 올리고,
원인(message)과 해결 힌트(hint)를 함께 담는다.
CLI의 handle_errors 데코레이터가 이 두 줄만 출력하고 exit_code로 종료한다.
"""

from __future__ import annotations


class AppError(Exception):
    """예상 가능한 오류의 공통 부모. 종료 코드는 하위 클래스마다 다르다."""

    exit_code: int = 1

    def __init__(self, message: str, hint: str = "") -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint


class ValidationError(AppError):
    """입력값이 형식이나 규칙에 맞지 않음 (날짜, 금액, 타입, 카테고리 등)."""

    exit_code = 1


class UsageError(AppError):
    """명령이나 옵션을 잘못 씀 (필수 옵션 누락, 모르는 옵션 등)."""

    exit_code = 2


class NotFoundError(AppError):
    """없는 id나 없는 카테고리를 가리킴."""

    exit_code = 3


class StorageError(AppError):
    """파일을 읽거나 쓰지 못함, 또는 저장 파일 내용이 깨짐."""

    exit_code = 4

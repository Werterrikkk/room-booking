import logging
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.errors import (
    Conflict,
    DomainError,
    Forbidden,
    InvalidRequest,
    NotFound,
    RuleViolation,
    Unauthorized,
)

logger = logging.getLogger(__name__)
ERROR_CODES = {
    InvalidRequest: 400,
    Unauthorized: 401,
    Forbidden: 403,
    NotFound: 404,
    Conflict: 409,
    RuleViolation: 422,
}

ISSUES = {
    "missing": ("required", "Обязательное поле"),
    "greater_than_equal": ("minimum", "Значение меньше допустимого"),
    "less_than_equal": ("maximum", "Значение больше допустимого"),
    "string_too_long": ("maximum", "Слишком длинная строка"),
    "string_too_short": ("minimum", "Слишком короткая строка"),
    "literal_error": ("enum", "Недопустимый вариант"),
    "timezone_aware": ("format", "Укажите часовой пояс"),
}


def error_response(
    status: int, code: str, message: str, details: list | None = None
) -> JSONResponse:
    error = {
        "code": code,
        "message": message,
        "details": details or [],
        "request_id": uuid4().hex,
    }
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
    return JSONResponse({"error": error}, status_code=status, headers=headers)


def install_handlers(app: FastAPI) -> None:
    @app.exception_handler(DomainError)
    async def domain_error(request: Request, exc: DomainError):
        return error_response(ERROR_CODES[type(exc)], exc.code, str(exc), exc.details)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        details = []
        for err in exc.errors():
            if err["type"] == "json_invalid":
                return error_response(400, "INVALID_REQUEST", "Не удалось разобрать JSON")
            field = ""
            for part in err["loc"][1:]:
                field += f"[{part}]" if isinstance(part, int) else ("." if field else "") + part
            issue, message = ISSUES.get(err["type"], ("format", "Неверный формат значения"))
            details.append({"field": field, "issue": issue, "message": message})
        return error_response(422, "VALIDATION_ERROR", "Некорректные данные запроса", details)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        if exc.status_code == 404:
            return error_response(404, "NOT_FOUND", "Адрес не найден")
        return error_response(exc.status_code, "INVALID_REQUEST", "Недопустимый запрос")

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception):
        response = error_response(500, "INTERNAL_ERROR", "Внутренняя ошибка сервиса")
        logger.exception("Ошибка при обработке запроса %s", request.url.path)
        return response

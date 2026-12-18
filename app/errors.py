class DomainError(Exception):
    def __init__(self, code: str, message: str, details: list[dict[str, str]] | None = None):
        super().__init__(message)
        self.code = code
        self.details = details or []


class NotFound(DomainError):
    def __init__(self, message: str):
        super().__init__("NOT_FOUND", message)


class Forbidden(DomainError):
    def __init__(self, message: str):
        super().__init__("FORBIDDEN", message)


class Unauthorized(DomainError):
    def __init__(self):
        super().__init__("UNAUTHORIZED", "Проверьте данные для входа или токен доступа")


class InvalidRequest(DomainError):
    def __init__(self, message: str):
        super().__init__("INVALID_REQUEST", message)


class RuleViolation(DomainError):
    def __init__(self, field: str, message: str, code: str = "VALIDATION_ERROR"):
        super().__init__(
            code, message, [{"field": field, "issue": "business_rule", "message": message}]
        )


class Conflict(DomainError):
    pass

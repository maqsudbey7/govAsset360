class AppError(Exception):
    """Business error. `code` is a stable identifier the frontend translates."""

    def __init__(self, status: int, code: str, message: str, headers: dict[str, str] | None = None):
        super().__init__(message)
        self.status, self.code, self.message, self.headers = status, code, message, headers


def not_found() -> AppError:
    return AppError(404, "not_found", "Resource not found")


def forbidden(code: str = "forbidden", message: str = "You do not have permission") -> AppError:
    return AppError(403, code, message)


def unauthorized(code: str = "not_authenticated", message: str = "Authentication required") -> AppError:
    return AppError(401, code, message, {"WWW-Authenticate": "Bearer"})


def conflict(code: str, message: str) -> AppError:
    return AppError(409, code, message)

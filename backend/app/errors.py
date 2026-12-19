from fastapi import FastAPI, Request
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse



class ApiError(Exception):
    def __init__(
        self,
        message: str,
        status_code: int,
        code: str,
        *,
        details: dict | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details or {}
        self.headers = headers or {}


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, error: RequestValidationError):
        request.state.call_error_code = "invalid_request_parameter"
        path = request.scope["path"]
        is_model = path.startswith(("/v1/", "/api/customer/studio/v1/"))
        if not is_model and path.startswith(("/api/internal/", "/api/customer/")):
            # Validation errors must never echo SMTP/admin passwords or TOTP codes.
            return JSONResponse(status_code=422, content={"detail": [
                {"loc": item["loc"], "msg": item["msg"], "type": item["type"]}
                for item in error.errors()
            ]})
        if not is_model:
            return await request_validation_exception_handler(request, error)
        first = error.errors()[0] if error.errors() else {}
        location = first.get("loc") if isinstance(first, dict) else None
        param = ".".join(str(item) for item in location[1:]) if isinstance(location, tuple) else None
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "message": str(first.get("msg") or "请求参数无效"),
                    "type": "invalid_request_error",
                    "param": param,
                    "code": "invalid_request_parameter",
                },
                "request_id": getattr(request.state, "request_id", None),
            },
        )

    @app.exception_handler(ApiError)
    async def handle_api_error(request: Request, error: ApiError) -> JSONResponse:
        request.state.call_error_code = error.code
        if request.url.path.startswith(("/v1/", "/api/customer/studio/v1/")):
            from .platform_errors import public_model_error
            request_id = getattr(request.state, "request_id", None)
            status, content, headers = public_model_error(error, request_id)
            request.state.call_error_code = content["error"]["code"]
            return JSONResponse(
                status_code=status,
                content=content,
                headers=headers,
            )
        return JSONResponse(
            status_code=error.status_code,
            content={"error": {"code": error.code, "message": error.message, **error.details}},
            headers=error.headers,
        )

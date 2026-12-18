from fastapi import FastAPI
from openapi_spec_validator import validate

from app.main import app


def operations(schema, prefix=""):
    return {
        (path.removeprefix(prefix), method): data["operationId"]
        for path, methods in schema["paths"].items()
        for method, data in methods.items()
        if method in {"get", "post", "put", "patch", "delete"}
    }


def test_published_contract_matches_registered_routes():
    contract = app.openapi()
    validate(contract)
    generated = FastAPI.openapi(app)
    assert operations(contract) == operations(generated, "/api/v1")

"""The global exception handler (app/main.py): keeps CORS headers on an unhandled error
-- Starlette drops them otherwise, so the browser only ever sees an opaque "Failed to
fetch" -- and hints at the ADR-0025 schema-repair step when the cause looks like a
column the running code expects but the live database doesn't have yet.
"""
from sqlalchemy.exc import OperationalError
from starlette.requests import Request

from app.main import _unhandled_exception_response


def _request(path: str = "/screen-time/rules") -> Request:
    return Request({"type": "http", "method": "GET", "path": path, "headers": []})


async def test_a_generic_exception_gets_a_plain_message():
    response = await _unhandled_exception_response(_request(), RuntimeError("boom"))

    assert response.status_code == 500
    assert response.body == b'{"detail":"Internal server error.","error":"RuntimeError"}'


async def test_a_missing_column_error_hints_at_the_schema_repair(monkeypatch):
    import app.services.schema as schema_module

    monkeypatch.setattr(
        schema_module, "inspect_schema",
        lambda: ([schema_module.PendingColumn(table="t", column="c", definition="...")], []),
    )
    exc = OperationalError("SELECT ...", {}, Exception("no such column: screen_time_rewards.extra_task_lists"))

    response = await _unhandled_exception_response(_request(), exc)

    assert response.status_code == 500
    assert b"schema" in response.body.lower()


async def test_a_missing_column_error_with_nothing_pending_stays_generic(monkeypatch):
    import app.services.schema as schema_module

    monkeypatch.setattr(schema_module, "inspect_schema", lambda: ([], []))
    exc = OperationalError("SELECT ...", {}, Exception("no such column: x"))

    response = await _unhandled_exception_response(_request(), exc)

    assert response.body == b'{"detail":"Internal server error.","error":"OperationalError"}'


async def test_a_missing_column_error_when_inspecting_the_schema_itself_fails(monkeypatch):
    """Never let the hint-generation itself crash the error handler."""
    import app.services.schema as schema_module

    def _boom():
        raise RuntimeError("db unreachable")

    monkeypatch.setattr(schema_module, "inspect_schema", _boom)
    exc = OperationalError("SELECT ...", {}, Exception("no such column: x"))

    response = await _unhandled_exception_response(_request(), exc)

    assert response.status_code == 500
    assert response.body == b'{"detail":"Internal server error.","error":"OperationalError"}'


def test_an_unhandled_exception_through_the_real_app_still_carries_cors_headers():
    """The actual bug this exists to prevent: `@app.exception_handler(Exception)` returns
    a correct body, but Starlette strips CORS headers from it (it runs in
    ServerErrorMiddleware, outside CORSMiddleware) -- the browser then reports a bare
    "Failed to fetch" and the frontend never even sees `detail`. Registering as
    `@app.middleware("http")` *before* `CORSMiddleware` is what actually fixes this; this
    test exercises the real app end to end, not just the handler function in isolation, so
    it would have caught that first attempt not working."""
    from fastapi.testclient import TestClient

    from app.main import app

    @app.get("/__test_boom__")
    def _boom_route():
        raise RuntimeError("deliberate failure for this test")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/__test_boom__", headers={"Origin": "http://localhost:9999"})

    assert response.status_code == 500
    assert response.headers.get("access-control-allow-origin") == "http://localhost:9999"
    assert response.json()["detail"] == "Internal server error."

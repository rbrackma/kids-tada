"""The way from Admin to a module's own pages and settings: `/modules/<name>/admin/…` (ADR-0084, step 1).

The modules publish no port of their own, so this is the only way in from the home network, and it asks
for the code of Admin like every other address (app/main.py). Only what a parent uses passes: a module's
`/grant` or `/people/…`, which give time, stay between the backend and the module.
"""
from __future__ import annotations

from urllib.parse import quote

import httpx
from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool

from app.core.config import settings
from app.core.error_codes import HEADER, coded

router = APIRouter(tags=["modules"])

# Name in the address -> the setting with the module's address, and where compose.yml puts it. The second is
# for a module that runs without the kiosk using it.
MODULES = {
    "school": ("homework_provider_url", "http://kids-tada-school-pronote:8001"),
    "scans": ("documents_provider_url", "http://kids-tada-scanner-classifier:8002"),
    "files": ("storage_provider_url", "http://kids-tada-storage:8003"),
    "familylink": ("familylink_provider_url", "http://kids-tada-familylink:8004"),
    "steam": ("steam_provider_url", "http://kids-tada-steam:8005"),
    "familysafety": ("familysafety_provider_url", "http://kids-tada-familysafety:8008"),
}
# Exact addresses, beside everything under admin/.
_ALSO = {("GET", "health"), ("POST", "sync")}
# A school sign-in or synchronisation goes through several pages of the school's site.
TIMEOUT = httpx.Timeout(120.0, connect=5.0)
_ASKED = ("accept", "accept-language", "content-type")
_ANSWERED = ("content-type", "cache-control", "x-total-count", HEADER.lower())


def _allowed(method: str, path: str) -> bool:
    parts = path.split("/")
    if "\\" in path or any(part in ("", ".", "..") for part in parts):
        return False
    return (method, path) in _ALSO or (parts[0] == "admin" and len(parts) > 1)


async def pass_on(name: str, path: str, request: Request) -> Response:
    if name not in MODULES or not _allowed(request.method, path):
        raise HTTPException(status_code=404, detail="Not Found")
    setting, usual = MODULES[name]
    address = (getattr(settings, setting) or usual).rstrip("/")
    body = await request.body()
    try:
        answer = await run_in_threadpool(
            httpx.request, request.method, f"{address}/{quote(path, safe='/')}",
            params=request.query_params.multi_items(), content=body or None, timeout=TIMEOUT,
            headers={k: request.headers[k] for k in _ASKED if k in request.headers},
        )
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502, detail="Could not reach the module", headers=coded("module_silent"),
        ) from exc
    return Response(
        content=answer.content, status_code=answer.status_code,
        headers={k: answer.headers[k] for k in _ANSWERED if k in answer.headers},
    )


for _method in ("GET", "POST", "PUT", "PATCH", "DELETE"):
    router.add_api_route(
        "/modules/{name}/{path:path}", pass_on, methods=[_method], operation_id=f"module_{_method.lower()}",
        summary="Pass a request of Admin on to a module",
    )

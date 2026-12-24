"""What went wrong, as a short code beside the English sentence (ADR-0051).

A failed request keeps its `detail`; the code travels in a header, which Admin turns into a sentence
in the household's language (frontend/apps/admin/src/request.ts). The modules send the same header.
"""
from __future__ import annotations

import httpx

HEADER = "X-Error-Code"


def coded(code: str) -> dict[str, str]:
    """`raise HTTPException(..., headers=coded("module_off"))`"""
    return {HEADER: code}


def passed_on(response: httpx.Response) -> dict[str, str] | None:
    """The code a module gave with its refusal, for the answer Admin gets."""
    code = response.headers.get(HEADER)
    return coded(code) if code else None

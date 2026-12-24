"""Which children a request may see (ADR-0079, part 2).

A child's own screen asks for its data under its own name: `/for/emma/children/child1/tasks`. The web
servers of the two pages say which one they are (`X-Kids-TaDa-Page`), so what comes in through the kiosk's
address gets what a kiosk needs and nothing of Admin. This separates the screens. It doesn't prove whose
tablet it is: whoever opens another address still gets that one (part 3, pairing).
"""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import quote

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session
from starlette.responses import JSONResponse

from app.core.config import settings
from app.services.household import addresses, hidden_from_main_screen

PAGE = b"x-kids-tada-page"
_KEY = "kids_tada_screen"
_FOR = "/for/"
# FastAPI's own pages: a list of every address, of no use on a kiosk.
_API_PAGES = ("/docs", "/redoc", "/openapi.json")

# What a child's own screen may ask besides the addresses of its children. The ⚙️ and the database are for
# parents, on the main screen.
OWN_SCREEN = {
    ("GET", "/health"), ("GET", "/version"), ("GET", "/config"), ("GET", "/setup/status"), ("GET", "/kiosk/modules"),
    ("GET", "/super-stop-options"), ("GET", "/rewards/common"), ("POST", "/countdowns"),
}


@dataclass(frozen=True)
class Seen:
    """`ids`: the children of the screen that asks. None: all of them (Admin, development)."""

    ids: frozenset[str] | None = None
    own: bool = False  # a child's own screen, not the one everybody shares

    def __contains__(self, child_id: object) -> bool:
        return self.ids is None or child_id in self.ids


class ScreenAddress:
    """Takes `/for/<screen>` off the address and remembers it, before a route is looked for."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "http":
            path: str = scope["path"]
            if path.startswith(_FOR):
                name, _, rest = path[len(_FOR):].partition("/")
                path = f"/{rest}"
                scope = {**scope, "path": path, "raw_path": quote(path).encode(), _KEY: name}
            if path.startswith(_API_PAGES) and (_KEY in scope or _page(scope) == b"kiosk"):
                await JSONResponse({"detail": "Not Found"}, status_code=404)(scope, receive, send)
                return
        await self.app(scope, receive, send)


def _page(scope) -> bytes:
    return dict(scope["headers"]).get(PAGE, b"")


def children_at(screen: str) -> frozenset[str]:
    """`emma-leo`: both. Nobody as soon as one name is wrong, like the kiosk itself (ownScreen.ts)."""
    by_address = {address: child_id for child_id, address in addresses((c.id, c.name) for c in settings.children).items()}
    names = screen.lower().split("-")
    return frozenset(by_address[n] for n in names) if all(n in by_address for n in names) else frozenset()


def check(request: Request, db: Session, for_the_kiosk: set[tuple[str, str]]) -> None:
    """On every route: refuses what this screen has no business with, and leaves `Seen` for the route."""
    screen = request.scope.get(_KEY)
    if screen is None and _page(request.scope) != b"kiosk":
        request.state.seen = Seen()
        return
    if screen is None:
        seen = Seen(frozenset(c.id for c in settings.children) - hidden_from_main_screen(db))
    else:
        seen = Seen(children_at(screen), own=True)
    request.state.seen = seen
    route = (request.method, request.scope["route"].path)
    child_id = request.path_params.get("child_id")
    if route not in for_the_kiosk:
        allowed = False
    elif child_id is not None:
        allowed = child_id in seen
    else:
        allowed = not seen.own or route in OWN_SCREEN
    if not allowed:
        raise HTTPException(status_code=403, detail="Not on this screen.")


def seen(request: Request) -> Seen:
    return getattr(request.state, "seen", Seen())

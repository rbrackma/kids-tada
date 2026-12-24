"""Which of the containers are running and answering, for the Admin app (ADR-0043).

The Admin shows one card per container. The browser cannot ask Docker anything, but this
container can *ask each of the others* over the Docker network, and that is all this does: it
sends a `GET` and reads the answer. It never starts, stops or changes a container — that would
need the Docker socket, which is a decision of its own (see the ADR).

What can be known depends on the container:

- The backend answers for itself.
- The two web UIs serve a `version.json`, which is both proof they are up and their version.
- The homework, classifier, storage and scanner modules answer `/health`. The scanner's is a
  tiny read-only page of its own (port 8007, compose network only): whether the ScanSnap is
  on, whether it is scanning, and how the last scan went.
- Watchtower and the OneDrive sync engines have **no network interface**, so nothing can be
  asked of them. They are reported as `unknown` with the reason, never as `up`: a green light
  that cannot be checked is worse than a grey one.

Whether an optional module is *switched on* comes from `COMPOSE_PROFILES`, which the
household's `.env` sets and compose passes into this container. A module that is switched off
is `off`, not `down`; one that is switched on and silent is `down`. Without that variable
(local development) an unreachable optional module is `off`, because nothing says otherwise.
"""

import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

import httpx

from app.core.config import settings
from app.core.version import GIT_SHA, STARTED_AT, VERSION
from app.services import household
from app.services.pause import pause

logger = logging.getLogger("uvicorn.error")

# Long enough for a busy container, short enough that one dead module does not make the
# Admin page wait. The probes run in parallel, so the slowest one bounds the whole answer.
_TIMEOUT_SECONDS = 2.0
# Admin starts warning this many days before the Steam sign-in expires (ADR-0048).
STEAM_TOKEN_WARN_DAYS = 14

UP = "up"  # switched on and answering
DOWN = "down"  # switched on and not answering
OFF = "off"  # not switched on (an optional module the household does not use)
UNKNOWN = "unknown"  # nothing can be asked of it over the network


def _profile_on(profile: str) -> Callable[[], bool | None]:
    def enabled() -> bool | None:
        on = household.profiles()
        return None if on is None else profile in on

    return enabled


@dataclass(frozen=True)
class Note:
    """One sentence about a module, as a code and its values: Admin writes it in the household's
    language (ADR-0051). `text` is the French sentence, for an Admin older than these codes."""

    code: str
    text: str
    params: dict[str, str | int] = field(default_factory=dict)

    def out(self) -> dict:
        return {"code": self.code, "params": self.params}


@dataclass(frozen=True)
class ModuleSpec:
    container: str
    title: str
    description: str
    optional: bool
    # Compose profile that starts it (`COMPOSE_PROFILES=...`), for the "how to switch it on" hint.
    profile: str | None
    # True / False when the configuration says, None when it is not known from in here.
    enabled: Callable[[], bool | None]
    # URL to GET, or None when the container has no network interface to ask.
    probe: str | None
    # Why nothing can be asked, shown in place of a status.
    unverifiable: Note | None = None
    docs: str | None = None
    # Version fields come from this JSON key set when the probe returns them (`version.json`).
    reports_version: bool = False


# One entry per container in the README's cost table. `test_modules.py` checks this list against
# compose.yml, so a container added there cannot be left out of the Admin's status panel.
REGISTRY: tuple[ModuleSpec, ...] = (
    ModuleSpec(
        container="kids-tada-backend",
        title="Module principal",
        description="Tâches, pièces, récompenses, GIFs — le cœur, jamais optionnel",
        optional=False, profile=None, enabled=lambda: True, probe=None,
    ),
    ModuleSpec(
        container="kids-tada-kiosk-ui",
        title="Écran kiosque",
        description="L'écran mural que voient les enfants",
        optional=False, profile=None, enabled=lambda: True,
        probe="http://kids-tada-kiosk-ui/version.json", reports_version=True,
    ),
    ModuleSpec(
        container="kids-tada-admin-ui",
        title="Administration",
        description="Cette interface",
        optional=False, profile=None, enabled=lambda: True,
        probe="http://kids-tada-admin-ui/version.json", reports_version=True,
    ),
    ModuleSpec(
        container="kids-tada-watchtower",
        title="Mises à jour automatiques",
        description="Met les conteneurs à jour dès qu'une nouvelle version est publiée",
        optional=False, profile=None, enabled=lambda: True, probe=None,
        unverifiable=Note("no_network", "Pas d'interface réseau : son état se voit avec « docker ps »."),
        docs="docs/how-to/deploy-on-synology-nas.md",
    ),
    ModuleSpec(
        container="kids-tada-school-pronote",
        title="Devoirs (Pronote)",
        description="Devoirs, emploi du temps et notes de l'école",
        optional=True, profile=None,
        enabled=lambda: "kids-tada-school-pronote" in settings.homework_provider_url,
        probe="http://kids-tada-school-pronote:8001/health",
        docs="docs/how-to/enable-homework.md",
    ),
    ModuleSpec(
        container="kids-tada-school-schulmanager",
        title="Devoirs (Schulmanager)",
        description="Devoirs, emploi du temps et notes d'une école allemande (Schulmanager Online)",
        optional=True, profile="schulmanager", enabled=_profile_on("schulmanager"),
        probe="http://kids-tada-school-schulmanager:8006/health",
        docs="docs/how-to/enable-schulmanager.md",
    ),
    ModuleSpec(
        container="kids-tada-scanner-scansnap",
        title="Scanner",
        description="Un appui sur le bouton du ScanSnap = un PDF dans le dossier partagé",
        optional=True, profile="scan", enabled=_profile_on("scan"),
        probe="http://kids-tada-scanner-scansnap:8007/health", reports_version=True,
        docs="docs/how-to/enable-scanning.md",
    ),
    ModuleSpec(
        container="kids-tada-scanner-classifier",
        title="Classement des scans",
        description="Propose l'enfant et la matière de chaque scan",
        optional=True, profile="classify", enabled=_profile_on("classify"),
        probe="http://kids-tada-scanner-classifier:8002/health",
        docs="docs/how-to/enable-scanning.md#sorting-the-scans-optional",
    ),
    ModuleSpec(
        container="kids-tada-storage",
        title="Stockage (observateur)",
        description="Montre les fichiers récemment changés dans le dossier de chaque enfant",
        optional=True, profile="storage", enabled=_profile_on("storage"),
        probe="http://kids-tada-storage:8003/health",
        docs="docs/how-to/enable-storage.md",
    ),
    ModuleSpec(
        container="kids-tada-storage-onedrive-<id>",
        title="Synchronisation OneDrive",
        description="Un moteur par enfant : garde son dossier en phase avec son OneDrive",
        optional=True, profile="storage", enabled=_profile_on("storage"), probe=None,
        unverifiable=Note(
            "third_party", "Image tierce sans interface réseau : voir « docker ps » et « docker logs »."
        ),
        docs="docs/how-to/enable-storage.md",
    ),
    ModuleSpec(
        container="kids-tada-familylink",
        title="Temps d'écran (Family Link)",
        description="Accorde automatiquement les récompenses de temps d'écran dans Google Family Link",
        optional=True, profile="familylink", enabled=_profile_on("familylink"),
        probe="http://kids-tada-familylink:8004/health",
        docs="docs/how-to/enable-familylink.md",
    ),
    ModuleSpec(
        container="kids-tada-steam",
        title="Temps de jeu (Steam)",
        description="Accorde automatiquement les récompenses de temps de jeu dans Steam Famille",
        optional=True, profile="steam", enabled=_profile_on("steam"),
        probe="http://kids-tada-steam:8005/health",
        docs="docs/how-to/enable-steam.md",
    ),
    ModuleSpec(
        container="kids-tada-familysafety",
        title="Temps d'ordinateur (Family Safety)",
        description="Accorde automatiquement les récompenses de temps sur Windows dans Microsoft Family Safety",
        optional=True, profile="familysafety", enabled=_profile_on("familysafety"),
        probe="http://kids-tada-familysafety:8008/health",
        docs="docs/how-to/enable-familysafety.md",
    ),
)


@dataclass
class Probe:
    ok: bool
    payload: dict = field(default_factory=dict)
    error: str = ""


def _get(url: str) -> Probe:
    try:
        response = httpx.get(url, timeout=_TIMEOUT_SECONDS)
        response.raise_for_status()
        try:
            payload = response.json()
        except ValueError:
            payload = {}
        return Probe(ok=True, payload=payload if isinstance(payload, dict) else {})
    except httpx.HTTPError as exc:
        return Probe(ok=False, error=type(exc).__name__)


@dataclass
class ModuleStatus:
    container: str
    title: str
    description: str
    optional: bool
    profile: str | None
    state: str
    detail: str = ""
    warning: str = ""
    # The same two as codes (`Note.out`), which Admin translates; `detail` can be several sentences.
    detail_notes: list[dict] = field(default_factory=list)
    warning_note: dict | None = None
    docs: str | None = None
    version: str | None = None
    git_sha: str | None = None
    started_at: str | None = None
    # Runs, but nobody uses it: Pronote's container always does, school or not.
    unused: bool = False


# The scan module looks at its button twice a second, and for a closed scanner every 2 s: a
# minute without a look (outside a scan, which can take minutes with OCR) means its loop is stuck.
SCANNER_STUCK_SECONDS = 120
_SCAN_RESULTS = {
    "saved": "enregistré",
    "incomplete": "arrêté avant la fin, les pages scannées sont gardées",
    "empty": "rien dans le chargeur",
    "failed": "échec",
}


def _local_time(iso: str | None) -> str:
    """'14:05' today, '19/12 14:05' another day, in the household's time zone."""
    try:
        moment = datetime.fromisoformat(iso).astimezone(ZoneInfo(settings.timezone))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return "?"
    today = datetime.now(ZoneInfo(settings.timezone)).date()
    return moment.strftime("%H:%M") if moment.date() == today else moment.strftime("%d/%m %H:%M")


def _seconds_since(iso: str | None) -> float | None:
    try:
        return (datetime.now(UTC) - datetime.fromisoformat(iso)).total_seconds()  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def _info(spec: ModuleSpec, payload: dict) -> list[Note]:
    """What a running module is doing, shown under its green light."""
    if spec.container != "kids-tada-scanner-scansnap":
        return []
    if payload.get("scanning_since"):
        since = _local_time(payload["scanning_since"])
        now = Note("scanner_scanning", f"Scan en cours depuis {since}.", {"time": since})
    elif payload.get("scanner_connected"):
        now = Note("scanner_ready", "Scanner allumé, prêt : un appui sur son bouton lance le scan.")
    else:
        now = Note(
            "scanner_off",
            "Scanner éteint ou débranché (le ScanSnap s'éteint quand son capot est fermé : c'est normal).",
        )
    last = payload.get("last_scan")
    if not isinstance(last, dict):
        return [now, Note("scanner_no_scan", "Aucun scan depuis le démarrage du module.")]
    result = _SCAN_RESULTS.get(last.get("result"), last.get("result") or "?")
    pages = last.get("pages") or 0
    detail = f", {pages} page{'s' if pages != 1 else ''}" if last.get("result") in ("saved", "incomplete") else ""
    at = _local_time(last.get("at"))
    return [now, Note(
        "scanner_last_scan", f"Dernier scan : {at}, {result}{detail}.",
        {"time": at, "result": str(last.get("result") or "?"), "pages": pages},
    )]


_SCHOOLS = ("kids-tada-school-pronote", "kids-tada-school-schulmanager")
_NO_CHILD_LINKED = Note(
    "no_child_linked", "Connecté, mais aucun enfant n'est relié à son compte : rien ne peut être accordé."
)


def _warning(spec: ModuleSpec, payload: dict) -> Note | None:
    """Something that is running but not doing its job — the failures a green light would hide."""
    if spec.container == "kids-tada-scanner-scansnap":
        idle = _seconds_since(payload.get("last_poll"))
        if not payload.get("scanning_since") and idle is not None and idle > SCANNER_STUCK_SECONDS:
            return Note(
                "scanner_stuck",
                f"Le module ne surveille plus le bouton du scanner depuis {int(idle // 60)} min : "
                "redémarre le conteneur kids-tada-scanner-scansnap.",
                {"minutes": int(idle // 60)},
            )
        last = payload.get("last_scan")
        if isinstance(last, dict) and last.get("result") == "failed":
            at, message = _local_time(last.get("at")), last.get("message") or ""
            return Note(
                "scan_failed",
                f"Le dernier scan ({at}) a échoué : {message or 'raison inconnue'}. "
                "Les journaux : docker logs kids-tada-scanner-scansnap.",
                {"time": at, "message": message},
            )
    if spec.container == "kids-tada-scanner-classifier" and payload.get("scan_dir_exists") is False:
        return Note("scan_dir_missing", "Le dossier des scans est introuvable depuis ce conteneur.")
    if spec.container == "kids-tada-storage" and payload.get("root_exists") is False:
        return Note("storage_root_missing", "Le dossier synchronisé est introuvable depuis ce conteneur.")
    if spec.container == "kids-tada-familylink":
        if payload.get("cookie_valid") is not True and "cookie_valid" in payload:
            return Note(
                "familylink_expired" if payload["cookie_valid"] is False else "familylink_not_connected",
                "Kids-TaDa n'est plus connecté à Family Link : les récompenses attendent dans « À accorder ».",
            )
        if payload.get("children") == 0:
            return _NO_CHILD_LINKED
    if spec.container == "kids-tada-steam":
        if payload.get("sign_in_valid") is not True and "sign_in_valid" in payload:
            return Note(
                "steam_expired" if payload["sign_in_valid"] is False else "steam_not_connected",
                "Kids-TaDa n'est pas connecté à Steam : les récompenses attendent dans « À accorder ».",
            )
        days_left = payload.get("sign_in_days_left")
        if isinstance(days_left, int) and days_left <= STEAM_TOKEN_WARN_DAYS:
            return Note(
                "steam_expiring",
                f"La connexion Steam expire dans {days_left} jour(s) : reconnecte-toi bientôt (QR code).",
                {"days": days_left},
            )
        if payload.get("children") == 0:
            return _NO_CHILD_LINKED
    if spec.container == "kids-tada-familysafety":
        if payload.get("sign_in_valid") is False or payload.get("signed_in") is False:
            return Note(
                "family_safety_signed_out",
                "Pas connecté à Microsoft : les récompenses Family Safety attendent dans « À accorder ».",
            )
        if payload.get("signed_in") and payload.get("sign_in_valid") is None:
            return Note(
                "family_safety_silent",
                "Microsoft ne répond pas pour l'instant : les récompenses attendent dans « À accorder ».",
            )
        if payload.get("children") == 0:
            return _NO_CHILD_LINKED
    if (
        spec.container == "kids-tada-school-schulmanager"
        and spec.container not in settings.homework_provider_url
    ):
        return Note(
            "kiosk_reads_pronote",
            "Le conteneur tourne, mais le kiosque lit encore Pronote : choisis Schulmanager dans Admin → École.",
        )
    if spec.container in _SCHOOLS and payload.get("broken_logins"):
        return Note("school_login_broken", "Une connexion à l'école ne marche plus : saisis-la à nouveau.")
    # Pronote's container always runs, school or not: only the one switched on by choice is told.
    if spec.container == "kids-tada-school-schulmanager" and payload.get("children") == 0:
        return Note("school_no_login", "Aucun enfant n'est connecté à l'école.")
    return None


def _set_detail(status: ModuleStatus, notes: list[Note]) -> None:
    status.detail = " ".join(n.text for n in notes)
    status.detail_notes = [n.out() for n in notes]


def _status(spec: ModuleSpec, probe: Probe | None) -> ModuleStatus:
    status = ModuleStatus(
        container=spec.container, title=spec.title, description=spec.description,
        optional=spec.optional, profile=spec.profile, state=UNKNOWN, docs=spec.docs,
    )
    enabled = spec.enabled()

    if spec.container == "kids-tada-backend":
        status.state = UP
        status.version, status.git_sha, status.started_at = VERSION, GIT_SHA, STARTED_AT
        return status

    if enabled is False:
        status.state = OFF
        _set_detail(status, [Note("not_enabled", "Non activé.")])
        return status

    if spec.probe is None:
        _set_detail(status, [spec.unverifiable] if spec.unverifiable else [])
        return status

    if probe is None:  # cannot happen for a spec with a probe; stay honest if it ever does
        return status
    if probe.ok:
        status.state = UP
        status.unused = spec.container == "kids-tada-school-pronote" and probe.payload.get("children") == 0
        if spec.reports_version:
            status.version = probe.payload.get("version")
            status.git_sha = probe.payload.get("git_sha")
            status.started_at = probe.payload.get("started_at")
        _set_detail(status, _info(spec, probe.payload))
        warning = _warning(spec, probe.payload)
        if warning:
            status.warning, status.warning_note = warning.text, warning.out()
    elif enabled:
        status.state = DOWN
        _set_detail(status, [Note(
            "no_answer", f"Activé mais ne répond pas ({probe.error}).", {"error": probe.error},
        )])
    else:
        # Not known to be switched on (no COMPOSE_PROFILES here), and not answering.
        status.state = OFF
        _set_detail(status, [Note("maybe_off", "Ne répond pas : non activé, ou arrêté.")])
    return status


def module_statuses() -> list[ModuleStatus]:
    """One status per container, probing the reachable ones in parallel."""
    urls = {
        spec.container: spec.probe
        for spec in REGISTRY
        if spec.probe and spec.enabled() is not False
    }
    with ThreadPoolExecutor(max_workers=max(len(urls), 1)) as pool:
        futures = {name: pool.submit(_get, url) for name, url in urls.items()}
        probes = {name: future.result() for name, future in futures.items()}
    return [_status(spec, probes.get(spec.container)) for spec in REGISTRY]


def _kiosk_statuses() -> list[ModuleStatus]:
    """The optional modules, for a child's screen (ADR-0049). Asked once a minute, however many
    screens there are. The OneDrive engines are part of the storage module, not one more."""
    probed = {spec.container for spec in REGISTRY if spec.optional and spec.probe}
    statuses = pause.once("kiosk-modules", module_statuses)
    return [m for m in statuses if m.container in probed]


def _problem_code(m: ModuleStatus) -> str | None:
    if m.state == DOWN:
        return "no_answer"
    code = (m.warning_note or {}).get("code")
    # One scan that failed is no broken connection: the next one may work.
    return None if code == "scan_failed" else code


def kiosk_problems() -> list[dict]:
    """What needs a parent, for the kiosk's ⚙️ (ADR-0078): the container, what is wrong as a code,
    and the guide. No detail of an error: this is a child's screen."""
    return [
        {"container": m.container, "docs": m.docs, "code": code}
        for m in _kiosk_statuses()
        if (code := _problem_code(m))
    ]


def kiosk_overview() -> list[dict]:
    """Every module and its state in this house, for ❓ Help (ADR-0050): `active`, `attention` or
    `off`. No address, no account, no detail of an error."""
    return [
        {"container": m.container, "docs": m.docs,
         "state": "off" if m.state == OFF or m.unused else "attention" if _problem_code(m) else "active"}
        for m in _kiosk_statuses()
    ]

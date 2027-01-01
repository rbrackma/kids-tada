"""compose.yml's naming convention (ADR-0035, ADR-0042), enforced.

Names in a compose file refer to each other in ways that fail silently: Watchtower simply
stops updating a container whose name is missing from its list, a hostname that no longer
exists only shows up as a feature quietly disappearing, and a volume with a different name
is a brand-new empty one. None of that raises an error, so it is checked here.
"""

import re
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

COMPOSE = Path(__file__).resolve().parents[3] / "compose.yml"


@pytest.fixture(scope="module")
def compose() -> dict:
    return yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def services(compose) -> dict:
    return compose["services"]


def app_services(services: dict) -> dict:
    """The services we build and publish (Watchtower's own image is somebody else's)."""
    return {k: v for k, v in services.items() if v["image"].startswith("ghcr.io/")}


def test_each_module_gets_only_its_own_key_folder(services):
    """ADR-0071, ADR-0076. The folder must also exist after `git pull`: Docker on a Synology doesn't make it."""
    for service, folder in {
        "kids-tada-school-pronote": "pronote", "kids-tada-school-schulmanager": "schulmanager",
        "kids-tada-steam": "steam", "kids-tada-familysafety": "familysafety", "kids-tada-familylink": "familylink",
    }.items():
        mounts = [v for v in services[service]["volumes"] if "secrets" in v]
        assert mounts == [f"./secrets/{folder}:/app/secrets/{folder}"], service
        assert (COMPOSE.parent / "secrets" / folder / ".gitkeep").is_file(), folder


def test_watchtower_leaves_an_image_built_on_the_nas_alone(services):
    """Else it puts the last published release back over a newer local build."""
    for name, service in app_services(services).items():
        assert service["build"]["labels"] == {"com.centurylinklabs.watchtower.enable": "false"}, name


def test_every_container_is_named_kids_tada_something(services):
    for name, service in services.items():
        assert service["container_name"].startswith("kids-tada-"), name


def test_a_services_name_and_its_container_name_are_the_same_word(services):
    # So `docker compose logs X` and `docker logs X` never need translating.
    for name, service in services.items():
        assert service["container_name"] == name


def test_the_container_names_are_the_agreed_ones(services):
    assert set(services) == {
        "kids-tada-backend",
        "kids-tada-kiosk-ui",
        "kids-tada-admin-ui",
        "kids-tada-school-pronote",
        "kids-tada-school-schulmanager",
        "kids-tada-scanner-scansnap",
        "kids-tada-scanner-classifier",
        "kids-tada-storage",
        "kids-tada-familylink",
        "kids-tada-steam",
        "kids-tada-familysafety",
        "kids-tada-watchtower",
    }


def test_watchtower_works_on_a_fresh_server_and_a_recent_docker(services):
    """Mounting a login file nobody made gives Watchtower a folder, and its default API 1.25 is refused: both stop every update."""
    watchtower = services["kids-tada-watchtower"]
    assert watchtower["volumes"] == ["/var/run/docker.sock:/var/run/docker.sock"]
    assert watchtower["environment"] == {"DOCKER_API_VERSION": "1.40"}


def test_watchtower_watches_exactly_the_app_containers(services):
    # Watchtower matches by container name. A name missing here means that container is
    # silently never updated again; an extra one is a typo that watches nothing.
    command = services["kids-tada-watchtower"]["command"]
    watched = {arg for arg in command if not arg.startswith("-") and not arg.isdigit()}

    assert watched == {s["container_name"] for s in app_services(services).values()}


def test_depends_on_points_at_real_services(services):
    for name, service in services.items():
        for dependency in service.get("depends_on", []):
            assert dependency in services, f"{name} depends on {dependency}"


def _listens_on(service: dict, port: int) -> bool:
    published = [str(p).split(":")[-1] for p in service.get("ports", [])]
    healthcheck = " ".join(service.get("healthcheck", {}).get("test", []))
    return str(port) in published or f"localhost:{port}" in healthcheck


def test_every_hostname_used_between_containers_exists_and_listens_on_that_port(services):
    checked = 0
    for name, service in services.items():
        for key, value in service.get("environment", {}).items():
            for host, port in re.findall(r"http://([a-z0-9-]+):(\d+)", str(value)):
                assert host in services, f"{name}.{key} points at unknown host {host!r}"
                assert _listens_on(services[host], int(port)), f"{host} does not listen on {port}"
                checked += 1
    assert checked >= 2, "expected the backend->pronote and classify->backend links"


def test_no_module_is_reachable_from_the_home_network(services):
    # Admin reaches them through the backend, which asks for its code (ADR-0084).
    published = {name for name, service in services.items() if service.get("ports")}
    assert published == {"kids-tada-backend", "kids-tada-kiosk-ui", "kids-tada-admin-ui"}
    # The backend's own port answers on the NAS only: from the network it would give every child's data (ADR-0079).
    assert [str(p) for p in services["kids-tada-backend"]["ports"]] == ["127.0.0.1:8000:8000"]


def test_each_web_server_says_which_page_it_is():
    front = COMPOSE.parent / "frontend"
    assert "proxy_set_header X-Kids-TaDa-Page $kids_tada_page;" in (front / "api.nginx.conf").read_text(encoding="utf-8")
    for app, page in (("screen", "kiosk"), ("admin", "admin")):
        conf = (front / "apps" / app / "nginx.conf").read_text(encoding="utf-8")
        assert conf.index(f"set $kids_tada_page {page};") < conf.index("include /etc/nginx/snippets/api.conf;")


def test_both_web_servers_pass_api_on_to_the_backend(services):
    front = COMPOSE.parent / "frontend"
    passing = (front / "api.nginx.conf").read_text(encoding="utf-8")
    host, port = re.search(r"http://([a-z-]+):(\d+);", passing).groups()
    assert _listens_on(services[host], int(port))
    # Without ^~ the rule for images takes /api/gif-files/….gif.
    assert "location ^~ /api/ {" in passing
    # $1 would encode « café%20au%20lait » a second time; a named group does not (tried in nginx 1.31).
    assert "(?<api_path>" in passing and "$1;" not in passing
    for app in ("admin", "screen"):
        assert "COPY frontend/api.nginx.conf /etc/nginx/snippets/api.conf" in (front / f"apps/{app}/Dockerfile").read_text(encoding="utf-8")
        assert "include /etc/nginx/snippets/api.conf;" in (front / f"apps/{app}/nginx.conf").read_text(encoding="utf-8")


def test_the_backend_knows_each_modules_profile_and_address(services):
    # Starting a module is what connects it (ADR-0078): these two must say the same as compose.yml.
    from app.services import household

    addresses = [*household._ADDRESSES.values(), ("schulmanager", household.SCHOOLS["schulmanager"])]
    for profile, address in addresses:
        host, port = address.removeprefix("http://").split(":")
        assert services[host]["profiles"] == [profile]
        assert _listens_on(services[host], int(port))


def test_volumes_are_pinned_and_named_after_the_container_that_owns_them(compose, services):
    declared = compose["volumes"]
    mounted = {}
    for name, service in services.items():
        for mount in service.get("volumes", []):
            source = str(mount).split(":")[0]
            if not source.startswith((".", "/", "$")):
                mounted[source] = name

    assert set(mounted) == set(declared), "every declared volume is used, every used one declared"
    for volume, owner in mounted.items():
        # `name:` makes the real volume name exactly this, not "<directory>_<this>".
        assert declared[volume] == {"name": volume}
        assert volume == f"{owner}-data"


def test_every_image_is_named_exactly_like_the_container_that_runs_it(services):
    # ADR-0042: the GHCR package, the container, Watchtower's list and the release notes all
    # show one word. An image under a different name is a package nobody would recognise.
    for name, service in app_services(services).items():
        assert service["image"] == f"ghcr.io/rbrackma/kids-tada/{name}:latest"
        assert service["container_name"] == name


def test_feature_profiles_kept_their_names_so_an_existing_env_still_works(services):
    # COMPOSE_PROFILES=scan,classify in a household's .env must not need editing.
    assert services["kids-tada-scanner-scansnap"]["profiles"] == ["scan"]
    assert services["kids-tada-scanner-classifier"]["profiles"] == ["classify"]
    assert services["kids-tada-storage"]["profiles"] == ["storage"]

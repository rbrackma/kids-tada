"""Every image is built, published and released under the name of its container (ADR-0042).

The CI workflow names the images in two places that nothing forces to agree: the build matrix
and the list that becomes the release notes. A service added to one and not the other is an
image that is published but never announced (or announced but never built), and it fails
silently — the release simply lacks a row. compose.yml names them a third time, and the
Dockerfiles on disk are the truth about what exists. This checks all four against each other.
"""

import re
from pathlib import Path, PurePosixPath

import pytest

yaml = pytest.importorskip("yaml")

REPO = Path(__file__).resolve().parents[3]
WORKFLOW = REPO / ".github" / "workflows" / "wf-2-build-and-publish.yml"
COMPOSE = REPO / "compose.yml"

# Images somebody else builds: nothing here publishes them, so they are not in the release.
THIRD_PARTY = ("containrrr/watchtower", "driveone/onedrive")


@pytest.fixture(scope="module")
def workflow() -> dict:
    return yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def matrix(workflow) -> dict[str, dict]:
    include = workflow["jobs"]["wf-2-job-2-build-and-push"]["strategy"]["matrix"]["include"]
    return {leg["service"]: leg for leg in include}


@pytest.fixture(scope="module")
def compose_services() -> dict:
    services = yaml.safe_load(COMPOSE.read_text(encoding="utf-8"))["services"]
    return {k: v for k, v in services.items() if not v["image"].startswith(THIRD_PARTY)}


@pytest.fixture(scope="module")
def release_list(workflow) -> list[str]:
    steps = workflow["jobs"]["wf-2-job-3-release"]["steps"]
    script = next(s["run"] for s in steps if "gh release create" in s.get("run", ""))
    found = re.search(r"for service in ([^;]+); do", script)
    assert found, "the release notes no longer loop over a list of images"
    return found.group(1).split()


def _normal(path: str) -> str:
    return PurePosixPath(path).as_posix().removeprefix("./")


def test_the_matrix_builds_an_image_for_every_container_compose_runs(matrix, compose_services):
    assert set(matrix) == set(compose_services)


def test_the_release_notes_list_exactly_the_images_that_are_built(matrix, release_list):
    assert sorted(release_list) == sorted(matrix)
    assert len(release_list) == len(set(release_list)), "an image listed twice"


def test_every_dockerfile_in_the_repository_is_built_and_released(matrix):
    on_disk = {
        p.relative_to(REPO).as_posix()
        for p in REPO.rglob("Dockerfile")
        if "node_modules" not in p.parts and ".venv" not in p.parts
    }
    built = {_normal(leg["dockerfile"]) for leg in matrix.values()}

    assert on_disk == built, f"not built: {sorted(on_disk - built)}; built but missing: {sorted(built - on_disk)}"


def test_ci_and_compose_build_each_image_from_the_same_dockerfile(matrix, compose_services):
    for name, service in compose_services.items():
        build = service.get("build")
        if not build:
            continue
        in_compose = _normal(str(PurePosixPath(build["context"]) / build.get("dockerfile", "Dockerfile")))
        assert in_compose == _normal(matrix[name]["dockerfile"]), name


def test_the_build_context_of_every_image_exists(matrix):
    for name, leg in matrix.items():
        assert (REPO / leg["context"]).is_dir(), name
        assert (REPO / leg["dockerfile"]).is_file(), name


def test_every_image_is_pushed_under_the_container_name_with_all_three_tags(workflow):
    build = next(
        s for s in workflow["jobs"]["wf-2-job-2-build-and-push"]["steps"] if s.get("uses", "").startswith("docker/build-push-action")
    )
    tags = [t.strip() for t in build["with"]["tags"].splitlines() if t.strip()]

    assert len(tags) == 3
    assert all(t.startswith("ghcr.io/${{ github.repository }}/${{ matrix.service }}:") for t in tags)
    assert {t.rsplit(":", 1)[1] for t in tags} == {
        "latest", "${{ github.sha }}", "${{ needs.wf-2-job-1-version.outputs.version }}",
    }


def test_the_release_waits_for_every_image_to_be_published(workflow):
    assert set(workflow["jobs"]["wf-2-job-3-release"]["needs"]) == {"wf-2-job-1-version", "wf-2-job-2-build-and-push"}


def test_every_image_name_is_a_kids_tada_container_name(matrix):
    assert all(name.startswith("kids-tada-") for name in matrix)
    assert len(matrix) == 11

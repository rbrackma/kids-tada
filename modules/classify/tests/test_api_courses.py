"""Course folders (ADR-0039) over HTTP: the kiosk's calls and Admin's mapping screen."""

import pytest

from app.settings import Settings, SettingsError

from .conftest import MATHS_FOR_LINA, make_settings, scan


@pytest.fixture
def settings(tmp_path):
    return make_settings(tmp_path, CLASSIFY_COURSE_FOLDERS="true")


@pytest.fixture
def lina_dir(settings):
    folder = settings.scan_dir / "Lina Martin"
    folder.mkdir()
    for name in ("maths", "francais", "hist-geo", "templates"):
        (folder / name).mkdir()
    return folder


def subject(view: dict, child: str, name: str) -> dict:
    (kid,) = [c for c in view["children"] if c["id"] == child]
    (item,) = [s for s in kid["subjects"] if s["name"] == name]
    return item


class TestSubjects:
    def test_a_childs_subjects_are_their_folders_then_autre(self, client, lina_dir):
        body = client.get("/subjects", params={"child_id": "lina"}).json()
        assert body == {"subjects": ["francais", "hist-geo", "maths", "Autre"]}

    def test_without_a_child_it_is_the_fixed_list(self, client, lina_dir):
        subjects = client.get("/subjects").json()["subjects"]
        assert "Mathématiques" in subjects and "maths" not in subjects

    def test_a_child_with_no_folder_only_gets_autre(self, client, lina_dir):
        assert client.get("/subjects", params={"child_id": "jade"}).json() == {
            "subjects": ["Autre"]
        }


class TestFilingOverHttp:
    def test_accepting_the_proposed_folder_files_it(self, client, settings, lina_dir):
        scan(settings, "a.pdf", MATHS_FOR_LINA)
        client.post("/documents/rescan")
        (doc,) = client.get("/documents", params={"child_id": "lina"}).json()
        assert doc["proposal"]["subject"] == "maths"

        response = client.post(
            f"/documents/{doc['id']}/file", json={"child_id": "lina", "subject": "maths"}
        )
        assert response.status_code == 200
        body = response.json()
        assert body["filed_path"] == "Lina Martin/maths/a.pdf"
        assert body["accepted_proposal"] is True

    @pytest.mark.parametrize("subject_name", ["Mathématiques", "../maths", "templates"])
    def test_a_name_that_is_not_one_of_their_folders_is_a_422(
        self, client, settings, lina_dir, subject_name
    ):
        scan(settings, "a.pdf", MATHS_FOR_LINA)
        client.post("/documents/rescan")
        (doc,) = client.get("/documents", params={"child_id": "lina"}).json()
        response = client.post(
            f"/documents/{doc['id']}/file", json={"child_id": "lina", "subject": subject_name}
        )
        assert response.status_code == 422
        assert (settings.scan_dir / "a.pdf").is_file()


class TestAdminCourses:
    def test_it_shows_the_folders_the_suggestion_and_what_is_in_force(self, client, lina_dir):
        view = client.get("/admin/courses").json()
        assert view["enabled"] is True
        assert view["ignore"] == ["templates"]
        (kid,) = [c for c in view["children"] if c["id"] == "lina"]
        assert kid["folders"] == ["francais", "hist-geo", "maths"]
        maths = subject(view, "lina", "Mathématiques")
        assert maths == {
            "name": "Mathématiques",
            "suggested": ["maths"],
            "override": None,
            "effective": ["maths"],
        }
        assert subject(view, "lina", "Histoire-Géographie")["effective"] == ["hist-geo"]

    def test_it_says_when_the_feature_is_off(self, tmp_path):
        from fastapi.testclient import TestClient

        from app.main import create_app

        from .conftest import make_children

        with TestClient(create_app(make_settings(tmp_path), make_children())) as off:
            assert off.get("/admin/courses").json()["enabled"] is False

    def test_saving_an_edit_applies_it_to_waiting_documents(self, client, settings, lina_dir):
        (lina_dir / "calcul").mkdir()
        scan(settings, "a.pdf", MATHS_FOR_LINA)
        client.post("/documents/rescan")

        response = client.put(
            "/admin/courses", json={"children": {"lina": {"Mathématiques": ["calcul"]}}}
        )
        assert response.status_code == 200
        body = response.json()
        assert body["reclassified"] == {"checked": 1, "changed": 1}
        item = subject(body["courses"], "lina", "Mathématiques")
        assert item["override"] == ["calcul"] and item["effective"] == ["calcul"]
        (doc,) = client.get("/documents", params={"child_id": "lina"}).json()
        assert doc["proposal"]["subject"] == "calcul"

    @pytest.mark.parametrize(
        "children",
        [
            {"nobody": {"Mathématiques": ["maths"]}},
            {"lina": {"Astrologie": ["maths"]}},
            {"lina": {"Mathématiques": ["../maths"]}},
        ],
    )
    def test_a_bad_edit_is_a_422_and_changes_nothing(self, client, lina_dir, children):
        response = client.put("/admin/courses", json={"children": children})
        assert response.status_code == 422
        view = client.get("/admin/courses").json()
        assert subject(view, "lina", "Mathématiques")["override"] is None

    def test_an_unknown_field_is_refused(self, client, lina_dir):
        assert client.put("/admin/courses", json={"surprise": 1}).status_code == 422

    def test_delete_returns_to_the_suggestions(self, client, lina_dir):
        (lina_dir / "calcul").mkdir()
        client.put("/admin/courses", json={"children": {"lina": {"Mathématiques": ["calcul"]}}})
        body = client.delete("/admin/courses").json()
        item = subject(body["courses"], "lina", "Mathématiques")
        assert item["override"] is None and item["effective"] == ["maths"]


class TestSettings:
    def test_it_is_off_by_default_and_templates_is_ignored(self):
        settings = Settings.from_env({})
        assert settings.course_folders is False
        assert settings.course_ignore == ("templates",)

    @pytest.mark.parametrize("raw", ["true", "1", "YES", "on"])
    def test_truthy_values(self, raw):
        assert Settings.from_env({"CLASSIFY_COURSE_FOLDERS": raw}).course_folders is True

    @pytest.mark.parametrize("raw", ["", "false", "0", "no", "off"])
    def test_falsy_values(self, raw):
        assert Settings.from_env({"CLASSIFY_COURSE_FOLDERS": raw}).course_folders is False

    def test_a_value_that_is_neither_is_an_error_not_silently_off(self):
        with pytest.raises(SettingsError):
            Settings.from_env({"CLASSIFY_COURSE_FOLDERS": "maybe"})

    def test_the_ignore_list_is_comma_separated_and_an_empty_value_keeps_the_default(self):
        got = Settings.from_env({"CLASSIFY_COURSE_IGNORE": "templates, Modèles ,"}).course_ignore
        assert got == ("templates", "Modèles")
        assert Settings.from_env({"CLASSIFY_COURSE_IGNORE": "  "}).course_ignore == ("templates",)

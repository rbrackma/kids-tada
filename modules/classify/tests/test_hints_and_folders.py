"""What a child is told about a waiting document, and what a folder is (ADR-0041).

Two facts this module publishes and leaves the reader to use as it likes: a few *topic
words* per waiting document, and for every place a document can go, whether it is a school
course. Neither has anything to do with coins or colours.
"""

import pytest

from app.classifier import TOPIC_HINTS, classify
from app.rules import default_rules, rules_from_data
from app.service import document_id

from .conftest import (
    JADE,
    MATHS_FOR_LINA,
    LINA,
    make_children,
    make_settings,
    scan,
)

RULES = default_rules([LINA, JADE])

# Paperwork whose vocabulary would be embarrassing on a wall screen.
MEDICAL_LETTER = (
    "Nom : MARTIN Lina\nInscription à la restauration scolaire.\n"
    "Joindre un certificat médical, l'attestation de vaccination et l'autorisation "
    "de sortie scolaire."
)


class TestTopicWords:
    def test_a_course_gives_its_own_vocabulary_best_first(self):
        result = classify(MATHS_FOR_LINA, RULES)

        assert result.subject.name == "Mathématiques"
        # Same weight each, so the order the rules list them in.
        assert result.topics == ("équation", "triangle", "aire")

    def test_never_more_than_a_handful(self):
        many = MATHS_FOR_LINA + "\nfraction géométrie théorème pythagore périmètre angle"

        assert len(classify(many, RULES).topics) == TOPIC_HINTS

    def test_a_word_that_appears_more_often_comes_first(self):
        text = "Nom : MARTIN Lina\nMathématiques. Un triangle. Un triangle. Un triangle. Une équation."

        assert classify(text, RULES).topics[0] == "triangle"

    def test_a_subjects_own_name_is_not_a_topic(self):
        """'mathématiques' is what the subject already says; it must not be repeated as a hint."""
        text = "Nom : MARTIN Lina\nContrôle de mathématiques. Les maths, c'est bien."

        result = classify(text, RULES)

        assert result.subject.name == "Mathématiques"
        assert result.topics == ()

    def test_no_subject_no_topics(self):
        assert classify("Nom : MARTIN Lina\nUne page sans rien de reconnaissable dedans.", RULES).topics == ()

    def test_no_text_no_topics(self):
        assert classify("", RULES).topics == ()

    def test_paperwork_never_gets_topics_even_when_its_words_matched(self):
        """This is what keeps a medical certificate off a wall screen."""
        result = classify(MEDICAL_LETTER, RULES)

        assert result.subject.name == "Administratif"
        assert "certificat médical" in result.subject.topics  # the words *were* found...
        assert result.topics == ()  # ...and are not passed on

    def test_a_household_that_replaces_a_builtin_keeps_it_paperwork(self):
        """`replace` rebuilds a category; it must not quietly turn paperwork into a course."""
        rules = rules_from_data(
            {"subjects": {"Administratif": {"replace": True, "strong": ["cantine"], "keywords": ["autorisation"]}}},
            [LINA],
        )
        (administratif,) = [c for c in rules.subjects if c.name == "Administratif"]

        assert administratif.course is False

    def test_a_subject_a_household_adds_is_a_course(self):
        rules = rules_from_data({"subjects": {"Latin poétique": {"strong": ["carmen"], "keywords": ["ode"]}}}, [LINA])

        (added,) = [c for c in rules.subjects if c.name == "Latin poétique"]
        assert added.course is True


@pytest.fixture
def lina_dir(settings):
    folder = settings.scan_dir / "Lina Martin"
    folder.mkdir()
    return folder


class TestHintsOnTheApi:
    def test_a_waiting_document_carries_its_hints(self, client, settings):
        scan(settings, "a.pdf", MATHS_FOR_LINA)
        client.post("/documents/rescan")

        (doc,) = client.get("/documents", params={"child_id": "lina"}).json()

        assert doc["hints"] == ["équation", "triangle", "aire"]
        assert doc["doc_type"] == "Contrôle"

    def test_paperwork_has_none(self, client, settings):
        scan(settings, "a.pdf", MEDICAL_LETTER)
        client.post("/documents/rescan")

        (doc,) = client.get("/documents", params={"child_id": "lina"}).json()

        assert doc["hints"] == []

    def test_a_document_that_predates_hints_just_has_none(self, client, settings):
        """A deployment upgraded with scans already waiting: nothing to show, nothing breaks."""
        from app.db import DocumentHint, Store

        scan(settings, "a.pdf", MATHS_FOR_LINA)
        client.post("/documents/rescan")
        store = Store(settings.database_url)
        with store.session() as db:
            db.query(DocumentHint).delete()  # what an upgraded database looks like
            db.commit()
        store.dispose()

        (doc,) = client.get("/documents", params={"child_id": "lina"}).json()

        assert doc["hints"] == []
        assert doc["proposal"]["subject"] == "Mathématiques"  # everything else is as before

    def test_a_rule_change_replaces_the_hints_rather_than_keeping_the_old(self, client, settings, service):
        scan(settings, "a.pdf", MATHS_FOR_LINA)
        service.scan_once()
        before = service.hints([document_id("a.pdf")])[document_id("a.pdf")]
        assert "équation" in before

        service.save_overrides({"subjects": {"Mathématiques": {"remove": ["équation"]}}})

        after = service.hints([document_id("a.pdf")])[document_id("a.pdf")]
        assert "équation" not in after
        assert after  # something else took its place

    def test_hints_are_only_words_from_the_rules_never_a_line_of_the_page(self, client, settings):
        secret = "Numéro de sécurité sociale 1 85 05 78 006 084 36"
        scan(settings, "a.pdf", MATHS_FOR_LINA + "\n" + secret)
        client.post("/documents/rescan")

        (doc,) = client.get("/documents", params={"child_id": "lina"}).json()

        assert not any(word in " ".join(doc["hints"]) for word in ("sécurité", "1 85", "006"))


class TestWhatAFolderIs:
    """`filing_folders`: for each place a document can go, its subject and whether it is a course."""

    def facts(self, service, child="lina"):
        return {f.name: (f.subject, f.course) for f in service.filing_folders(child)}

    def test_with_the_fixed_list_courses_are_courses_and_paperwork_is_not(self, service):
        facts = self.facts(service, None)

        assert facts["Mathématiques"] == ("Mathématiques", True)
        assert facts["Histoire-Géographie"] == ("Histoire-Géographie", True)
        assert facts["Administratif"] == ("Administratif", False)
        assert facts["Bulletins"] == ("Bulletins", False)
        assert facts["Autre"] == (None, False)

    def test_the_names_and_their_order_are_exactly_the_filing_targets(self, service):
        assert [f.name for f in service.filing_folders("lina")] == service.filing_targets("lina")


class TestWhatAFolderIsWithCourseFolders:
    @pytest.fixture
    def settings(self, tmp_path):
        return make_settings(tmp_path, CLASSIFY_COURSE_FOLDERS="true")

    @pytest.fixture
    def service(self, settings):
        from app.db import Store
        from app.service import DocumentService

        store = Store(settings.database_url)
        store.init()
        yield DocumentService(settings, store, make_children())
        store.dispose()

    @pytest.fixture
    def folders(self, lina_dir):
        for name in ("maths", "deutsch-plank", "english", "Administratif", "Divers", "templates"):
            (lina_dir / name).mkdir()

    def facts(self, service):
        return {f.name: (f.subject, f.course) for f in service.filing_folders("lina")}

    def test_a_household_folder_is_the_subject_it_is_matched_to(self, service, folders):
        facts = self.facts(service)

        assert facts["maths"] == ("Mathématiques", True)
        assert facts["deutsch-plank"] == ("Allemand", True)
        assert facts["english"] == ("Anglais", True)

    def test_paperwork_and_unmatched_folders_and_autre_are_not_courses(self, service, folders):
        facts = self.facts(service)

        assert facts["Administratif"] == ("Administratif", False)
        assert facts["Divers"] == (None, False)  # nothing maps to it
        assert facts["Autre"] == (None, False)

    def test_a_parent_can_make_a_folder_a_course_by_mapping_it(self, service, folders):
        service.save_course_overrides({"lina": {"Mathématiques": ["maths", "Divers"]}})

        assert self.facts(service)["Divers"] == ("Mathématiques", True)

    def test_a_parent_can_map_a_folder_to_paperwork_so_it_pays_nothing(self, service, folders):
        service.save_course_overrides({"lina": {"Administratif": ["Administratif", "Divers"]}})

        assert self.facts(service)["Divers"] == ("Administratif", False)

    def test_a_folder_that_is_both_a_course_and_paperwork_counts_as_a_course(self, service, folders):
        """One folder held by two subjects: it is a course if any of them is."""
        service.save_course_overrides(
            {"lina": {"Administratif": ["Divers"], "Mathématiques": ["maths", "Divers"]}}
        )

        assert self.facts(service)["Divers"] == ("Mathématiques", True)

    def test_a_hidden_or_ignored_folder_is_not_offered_at_all(self, service, folders, lina_dir):
        (lina_dir / ".sync-bookkeeping").mkdir()
        offered = self.facts(service)

        assert ".sync-bookkeeping" not in offered
        assert "templates" not in offered  # on the default ignore list


class TestFilingReportsWhetherItWasACourse:
    @pytest.fixture
    def settings(self, tmp_path):
        return make_settings(tmp_path, CLASSIFY_COURSE_FOLDERS="true")

    @pytest.fixture
    def folders(self, lina_dir):
        for name in ("maths", "Administratif", "Divers"):
            (lina_dir / name).mkdir()

    def file(self, client, settings, subject):
        scan(settings, "a.pdf", MATHS_FOR_LINA)
        client.post("/documents/rescan")
        return client.post(
            f"/documents/{document_id('a.pdf')}/file", json={"child_id": "lina", "subject": subject}
        )

    def test_a_course_folder(self, client, settings, folders):
        response = self.file(client, settings, "maths")

        assert response.status_code == 200
        assert response.json()["course"] is True

    @pytest.mark.parametrize("folder", ["Administratif", "Divers", "Autre"])
    def test_anything_else(self, client, settings, folders, folder):
        response = self.file(client, settings, folder)

        assert response.status_code == 200
        assert response.json()["course"] is False

    def test_the_subjects_endpoint_carries_the_same_facts_in_the_same_order(self, client, settings, folders):
        body = client.get("/subjects", params={"child_id": "lina"}).json()

        assert [f["name"] for f in body["folders"]] == body["subjects"]
        by_name = {f["name"]: f for f in body["folders"]}
        assert by_name["maths"] == {"name": "maths", "subject": "Mathématiques", "course": True}
        assert by_name["Administratif"]["course"] is False
        assert by_name["Autre"] == {"name": "Autre", "subject": None, "course": False}

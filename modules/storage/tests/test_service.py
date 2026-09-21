"""What the watcher reports, and — as important — what it refuses to report."""

import time
from datetime import UTC, datetime, timedelta

import pytest

from app.db import Store
from app.service import WatchService

from .conftest import (
    LINA,
    baseline,
    make_children,
    make_settings,
    put,
    settle,
    tree,
)


def kinds(service, **kw):
    """[(kind, path)] of the recorded changes, oldest first."""
    return [(e.kind, e.rel_path) for e in reversed(service.events(**kw))]


class TestBaseline:
    def test_what_is_already_there_is_never_announced(self, service, lina):
        put(lina, "maths/a.docx")
        put(lina, "francais/b.odt")

        baseline(service)
        settle(service)

        assert service.events() == []

    def test_a_folder_still_doing_its_first_sync_is_not_baselined_until_it_stops(
        self, service, lina
    ):
        put(lina, "maths/a.docx")
        service.scan_once()
        put(lina, "maths/b.docx")  # the initial sync is still bringing files in
        service.scan_once()
        put(lina, "maths/c.docx")
        service.scan_once()
        # It only counts as settled once two scans in a row see the same tree.
        service.scan_once()

        assert service.events() == []
        statuses = {s.id: s for s in service.statuses()}
        assert statuses["lina"].baselined is True
        assert statuses["lina"].files == 3

    def test_an_empty_folder_is_not_baselined_so_the_first_files_are_not_lost(
        self, service, lina
    ):
        baseline(service)
        assert {s.id: s for s in service.statuses()}["lina"].baselined is False

        put(lina, "maths/a.docx")
        baseline(service)  # arrives during the first sync: part of the baseline, not news

        assert service.events() == []

    def test_a_restart_remembers_the_baseline_and_announces_nothing(
        self, settings, service, lina
    ):
        put(lina, "maths/a.docx")
        baseline(service)

        again = WatchService(settings, service._store, make_children())
        settle(again)

        assert again.events() == []


class TestNewAndUpdated:
    def test_a_new_file_is_reported_once_it_has_held_still_for_two_scans(self, service, lina):
        put(lina, "maths/a.docx")
        baseline(service)

        put(lina, "maths/new.docx", "hello")
        service.scan_once()
        assert service.events() == []  # seen once: might still be arriving

        service.scan_once()
        assert kinds(service) == [("new", "maths/new.docx")]
        (event,) = service.events()
        assert event.child_id == "lina"
        assert event.size == 5

    def test_a_file_still_growing_is_not_announced_half_written(self, service, lina):
        put(lina, "a.docx")
        baseline(service)

        for chunk in ("1", "12", "123"):  # a download that keeps growing between scans
            put(lina, "big.docx", chunk)
            service.scan_once()
        assert service.events() == []

        service.scan_once()  # it stopped
        assert kinds(service) == [("new", "big.docx")]

    def test_a_file_rewritten_several_times_is_announced_once(self, service, lina):
        put(lina, "a.docx")
        baseline(service)
        put(lina, "n.docx", "1")
        service.scan_once()
        put(lina, "n.docx", "12")
        service.scan_once()
        service.scan_once()
        service.scan_once()

        assert kinds(service) == [("new", "n.docx")]

    def test_a_changed_file_is_reported_as_updated(self, service, lina):
        put(lina, "maths/a.docx", "one")
        baseline(service)

        put(lina, "maths/a.docx", "one and more")
        settle(service)

        assert kinds(service) == [("updated", "maths/a.docx")]
        assert service.events()[0].size == 12

    def test_a_file_only_touched_with_the_same_content_is_still_an_update(self, service, lina):
        # Cannot tell from size and mtime alone, and a parent would rather know.
        path = put(lina, "a.docx", "same", age=3600)
        baseline(service)

        then = time.time() - 60
        import os

        os.utime(path, (then, then))
        settle(service)

        assert kinds(service) == [("updated", "a.docx")]

    def test_an_unchanged_tree_reports_nothing_however_often_it_is_scanned(self, service, lina):
        put(lina, "maths/a.docx")
        baseline(service)

        for _ in range(5):
            service.scan_once()

        assert service.events() == []


class TestRemoved:
    def test_a_removal_needs_two_scans_to_be_believed(self, service, lina):
        gone = put(lina, "maths/a.docx")
        put(lina, "maths/keep.docx")
        baseline(service)

        gone.unlink()
        service.scan_once()
        assert service.events() == []  # could be a delete-and-rename in progress

        service.scan_once()
        assert kinds(service) == [("removed", "maths/a.docx")]
        assert service.events()[0].size is None

    def test_a_file_that_comes_straight_back_never_shows_as_removed(self, service, lina):
        path = put(lina, "a.docx", "v1")
        put(lina, "keep.docx")
        baseline(service)

        path.unlink()
        service.scan_once()
        put(lina, "a.docx", "v1")  # replaced by rename; same content, same time
        service.scan_once()
        service.scan_once()

        assert [k for k, _ in kinds(service) if k == "removed"] == []

    def test_a_file_put_back_after_being_removed_is_new_again(self, service, lina):
        path = put(lina, "a.docx")
        put(lina, "keep.docx")
        baseline(service)
        path.unlink()
        settle(service)

        put(lina, "a.docx", "back")
        settle(service)

        assert kinds(service) == [("removed", "a.docx"), ("new", "a.docx")]

    def test_a_folder_that_suddenly_looks_empty_is_held_for_three_scans(self, service, lina):
        for n in range(4):
            put(lina, f"maths/f{n}.docx")
        baseline(service)

        # The share dropped out for a moment: the folder is there, nothing in it is listed.
        moved = lina.parent / "away"
        lina.rename(moved)
        lina.mkdir()
        service.scan_once()
        service.scan_once()
        assert service.events() == []  # not believed yet

        # ...and it comes back before the third scan: nothing was ever reported.
        lina.rmdir()
        moved.rename(lina)
        for _ in range(3):
            service.scan_once()
        assert service.events() == []

    def test_but_a_folder_really_emptied_is_reported_in_the_end(self, service, lina):
        for n in range(3):
            put(lina, f"f{n}.docx")
        baseline(service)
        for f in lina.iterdir():
            f.unlink()

        for _ in range(6):
            service.scan_once()

        assert sorted(kinds(service)) == [
            ("removed", "f0.docx"),
            ("removed", "f1.docx"),
            ("removed", "f2.docx"),
        ]

    def test_a_missing_child_folder_removes_nothing_and_forgets_nothing(
        self, service, share, lina
    ):
        put(lina, "a.docx")
        baseline(service)

        moved = share / "away"
        lina.rename(moved)
        for _ in range(4):
            service.scan_once()
        assert service.events() == []
        assert {s.id: s for s in service.statuses()}["lina"].exists is False

        moved.rename(lina)  # the share is back, exactly as it was
        for _ in range(3):
            service.scan_once()
        assert service.events() == []


class TestWhatIsWatched:
    def test_the_nested_course_folders_are_reported_with_their_path(self, service, lina):
        put(lina, "a.docx")
        baseline(service)

        put(lina, "hist-geo/cahier-hist-geo.odt")
        put(lina, "templates/maths-template.docx")
        settle(service)

        assert sorted(kinds(service)) == [
            ("new", "hist-geo/cahier-hist-geo.odt"),
            ("new", "templates/maths-template.docx"),  # templates is classify's ignore, not ours
        ]

    def test_lock_temp_and_nas_files_are_never_reported(self, service, lina):
        put(lina, "a.docx")
        baseline(service)

        put(lina, "~$a.docx")
        put(lina, ".~lock.a.odt#")
        put(lina, "@eaDir/a.docx@SynoEAStream")
        put(lina, "draft.tmp")
        put(lina, "real.docx")
        settle(service)

        assert kinds(service) == [("new", "real.docx")]

    def test_files_at_the_top_of_the_share_and_other_folders_are_not_a_childs(
        self, service, share, lina
    ):
        put(lina, "a.docx")
        baseline(service)

        put(share, "unfiled-scan.pdf")  # classify's inbox: no child yet
        put(share, "Someone Else/x.docx")
        settle(service)

        assert service.events() == []

    def test_each_child_has_their_own_folder(self, service, share, lina):
        (share / "Jade Martin").mkdir()
        put(lina, "a.docx")
        put(share, "Jade Martin/j.docx")
        baseline(service)

        put(share, "Jade Martin/new.docx")
        settle(service)

        assert kinds(service, child_id="jade") == [("new", "new.docx")]
        assert kinds(service, child_id="lina") == []

    def test_a_childs_name_cannot_point_outside_the_share(self, tmp_path):
        rows = [{"id": "x", "name": "../evil"}]
        settings = make_settings(tmp_path)
        store = Store(settings.database_url)
        store.init()
        watch = WatchService(settings, store, make_children(rows))
        (tmp_path / "evil").mkdir()
        put(tmp_path / "evil", "outside.docx")

        (child,) = make_children(rows).get()

        assert watch.child_dir(child).parent == settings.root
        assert child.folder_name == "evil"  # slashes stripped: one harmless component
        store.dispose()


class TestLimits:
    def test_a_capped_folder_is_flagged_and_removals_are_not_guessed(self, tmp_path):
        # Six files are known. A second service, with a cap of three, reads the same share:
        # whichever three it happens to see, three known files are now "not looked at".
        big = make_settings(tmp_path)
        store = Store(big.database_url)
        store.init()
        folder = big.root / LINA
        for n in range(6):
            put(folder, f"f{n}.txt")
        baseline(WatchService(big, store, make_children()))

        capped = WatchService(
            make_settings(tmp_path, STORAGE_MAX_FILES="3"), store, make_children()
        )
        for _ in range(6):
            capped.scan_once()

        assert {s.id: s for s in capped.statuses()}["lina"].truncated is True
        # Unseen is not the same as gone: nothing may be reported removed because of the cap.
        assert capped.events() == []
        store.dispose()

    def test_old_changes_are_forgotten_after_the_retention_period(self, settings, service, lina):
        put(lina, "a.docx")
        baseline(service)
        put(lina, "old.docx")
        long_ago = datetime.now(UTC).replace(tzinfo=None) - timedelta(days=settings.keep_days + 5)
        service.scan_once(now=long_ago)
        service.scan_once(now=long_ago)
        assert len(service.events()) == 1

        service.scan_once()  # a scan today prunes what is past retention

        assert service.events() == []


class TestNeverWrites:
    def test_a_full_lifecycle_leaves_the_watched_tree_byte_for_byte_alone(self, service, lina):
        put(lina, "maths/a.docx", "one")
        put(lina, "maths/b.docx", "two")
        baseline(service)
        before = tree(lina.parent)

        for _ in range(4):
            service.scan_once()

        assert tree(lina.parent) == before

    def test_it_creates_nothing_inside_the_share_either(self, service, share, lina):
        put(lina, "a.docx")
        before = sorted(p.name for p in share.iterdir())

        baseline(service)
        settle(service)

        assert sorted(p.name for p in share.iterdir()) == before


@pytest.mark.parametrize("scans", [1, 2, 3])
def test_a_scan_with_no_children_is_a_quiet_no_op(tmp_path, scans):
    settings = make_settings(tmp_path)
    store = Store(settings.database_url)
    store.init()
    service = WatchService(settings, store, make_children([]))

    for _ in range(scans):
        report = service.scan_once()

    assert (report.new, report.updated, report.removed, report.children) == (0, 0, 0, 0)
    store.dispose()

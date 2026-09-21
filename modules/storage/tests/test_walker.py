"""Reading a folder tree: what is seen, what is skipped, and that nothing is touched."""

import pytest

from app.settings import DEFAULT_IGNORE
from app.walker import is_ignored, walk

from .conftest import put, tree


class TestIsIgnored:
    @pytest.mark.parametrize(
        "name",
        [
            "~$cahier.docx",  # Word's lock file
            ".~lock.cahier.odt#",  # LibreOffice's
            "notes.tmp",
            "video.mkv.part",
            "Thumbs.db",
            "THUMBS.DB",
            "desktop.ini",
            "@eaDir",  # a Synology's own thumbnail folder
            "#recycle",
            ".sync",
            ".onedrive.lock",
        ],
    )
    def test_the_defaults_skip_lock_temp_hidden_and_nas_files(self, name):
        assert is_ignored(name, DEFAULT_IGNORE)

    @pytest.mark.parametrize(
        "name", ["cahier cours.docx", "maths", "templates", "Art plastiques", "notes.tmpl", "a~$b"]
    )
    def test_real_schoolwork_is_never_skipped(self, name):
        assert not is_ignored(name, DEFAULT_IGNORE)


class TestWalk:
    def test_it_finds_files_at_any_depth_with_slash_paths(self, tmp_path):
        put(tmp_path, "maths/cahier cours.docx", "abc")
        put(tmp_path, "maths/exercices/ex1.odt", "abcdef")
        put(tmp_path, "top.txt")

        found, truncated = walk(tmp_path, DEFAULT_IGNORE, 100)

        assert truncated is False
        assert set(found) == {"maths/cahier cours.docx", "maths/exercices/ex1.odt", "top.txt"}
        assert found["maths/cahier cours.docx"].size == 3
        assert found["maths/exercices/ex1.odt"].size == 6

    def test_ignored_files_and_folders_are_skipped_and_the_folders_not_entered(self, tmp_path):
        put(tmp_path, "maths/keep.docx")
        put(tmp_path, "maths/~$keep.docx")
        put(tmp_path, "maths/.~lock.keep.docx#")
        put(tmp_path, "maths/@eaDir/keep.docx@SynoEAStream")
        put(tmp_path, "#recycle/old.docx")

        found, _ = walk(tmp_path, DEFAULT_IGNORE, 100)

        assert set(found) == {"maths/keep.docx"}

    def test_the_cap_stops_the_walk_and_says_so(self, tmp_path):
        for n in range(6):
            put(tmp_path, f"f{n}.txt")

        found, truncated = walk(tmp_path, DEFAULT_IGNORE, 4)

        assert len(found) == 4
        assert truncated is True

    def test_a_symlink_is_neither_followed_nor_listed(self, tmp_path):
        outside = tmp_path / "outside"
        outside.mkdir()
        put(outside, "secret.txt")
        root = tmp_path / "child"
        root.mkdir()
        put(root, "real.txt")
        try:
            (root / "link-dir").symlink_to(outside, target_is_directory=True)
            (root / "link-file").symlink_to(outside / "secret.txt")
        except OSError:
            pytest.skip("cannot create symlinks here")

        found, _ = walk(root, DEFAULT_IGNORE, 100)

        assert set(found) == {"real.txt"}

    def test_a_missing_folder_is_empty_not_an_error(self, tmp_path):
        assert walk(tmp_path / "nope", DEFAULT_IGNORE, 100) == ({}, False)

    def test_walking_changes_nothing(self, tmp_path):
        put(tmp_path, "maths/a.docx")
        put(tmp_path, "b.txt")
        before = tree(tmp_path)

        walk(tmp_path, DEFAULT_IGNORE, 100)

        assert tree(tmp_path) == before

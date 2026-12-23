from dataclasses import dataclass

from filespec import TextFile
from filespec.files import MediaFile
from pydantic import ValidationError
from platformdirs import user_state_path
from pytest import raises

from execflow import AppSettings, CoreSettings, DependencyScope, DirectoryDependency, SettingsDependency
from execflow.folder_structure import DirectoryStructure


@dataclass
class NotesStructure(DirectoryStructure):
    notes: TextFile = "notes.txt"


class NotesCore(CoreSettings):
    structure: type[DirectoryStructure] = NotesStructure


def load(core: CoreSettings) -> DirectoryStructure:
    with DependencyScope() as scope:
        scope.provide(core=core, app=AppSettings())
        scope.load_all([DirectoryDependency])
        assert SettingsDependency in scope
        return scope.get(DirectoryDependency).directory


def test_loads_the_structure_at_the_root_path(tmp_path):
    root = tmp_path / "app"
    core = CoreSettings(root_path=root)
    assert not root.exists()

    directory = load(core)
    assert isinstance(directory.most_recent_log, MediaFile)
    assert (root / "recent_log.jsonl").exists()


def test_an_app_adds_its_own_files(tmp_path):
    root = tmp_path / "app"
    directory = load(NotesCore(root_path=root))
    assert isinstance(directory, NotesStructure)
    assert sorted(child.name for child in root.iterdir()) == ["notes.txt", "recent_log.jsonl"]


def test_existing_files_are_kept_but_the_log_starts_empty(tmp_path):
    (tmp_path / "notes.txt").write_text("keep me")
    (tmp_path / "recent_log.jsonl").write_text('{"last": "run"}\n')

    directory = load(NotesCore(root_path=tmp_path))
    assert directory.notes.load_file() == b"keep me"
    # reading a file is logged too, so only the last run's lines have to be gone
    assert {"last": "run"} not in directory.most_recent_log.load_file()


def test_the_structure_must_be_a_directory_structure():
    with raises(ValidationError, match="subclass of DirectoryStructure"):
        CoreSettings(structure=int)


def test_the_root_path_defaults_to_the_state_folder_of_the_app():
    class NamedCore(CoreSettings):
        name: str = "my_app"

    assert NamedCore().root_path == user_state_path("my_app")
    assert CoreSettings(name="other").root_path == user_state_path("other")


def test_missing_parents_of_the_root_path_are_created(tmp_path):
    root = tmp_path / "missing" / "app"
    load(CoreSettings(root_path=root))
    assert root.is_dir()

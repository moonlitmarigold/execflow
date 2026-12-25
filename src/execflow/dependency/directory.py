"""The dependency that loads the app's directory structure."""

from dataclasses import dataclass
from typing import Self

from ..folder_structure import DirectoryStructure
from ..core import Dependency, DependencyScope
from .logging import LoggingDependency
from .settings import SettingsDependency


@dataclass
class DirectoryDependency(Dependency):
    """The `structure` of the core settings, loaded at their `root_path`; loading creates what is missing::

        CoreSettings(root_path=Path("/srv/app"), structure=DirectoryStructure)
        scope.get(DirectoryDependency).directory.most_recent_log.path -> /srv/app/recent_log.jsonl

    Once it's loaded, the `LoggingDependency` writes to its `most_recent_log`, emptied first so it holds one run.

    Attributes:
        directory: The loaded structure.
    """

    DEPENDS_ON = (SettingsDependency, LoggingDependency)

    directory: DirectoryStructure

    @classmethod
    def load(cls, scope: DependencyScope) -> Self:
        core = scope.get(SettingsDependency).core
        directory = core.structure.load(core.root_path)
        directory.most_recent_log.save_file([])
        scope.get(LoggingDependency).write_to(directory.most_recent_log.path)
        return cls(directory)

    def exit(self):
        """Does nothing: the files stay on disk and none is kept open."""

"""The dependency that configures the logging of a run."""

import tempfile
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Self

from ..core import Dependency, DependencyScope
from .settings import SettingsDependency


@dataclass
class LoggingDependency(Dependency):
    """Applies the `logging_settings` of the app settings, first with a log file in the temp folder.

    So what goes wrong while the app starts is logged too, before its directory exists. The `DirectoryDependency`
    then moves the log into the directory::

        scope.load(LoggingDependency)     -> /tmp/<core.name>-startup.jsonl
        scope.load(DirectoryDependency)   -> write_to(<root_path>/recent_log.jsonl)

    It keeps the settings, not a copy of their logging part. So once the arg hooks changed them, another `apply()`
    is enough::

        settings.app.debug = True
        scope.get(LoggingDependency).apply()

    Attributes:
        settings: The settings of the run.
        log_file: The current log file; it replaces the one in `logging_settings`.
    """

    DEPENDS_ON = (SettingsDependency,)

    settings: SettingsDependency
    log_file: Path

    @classmethod
    def load(cls, scope: DependencyScope) -> Self:
        settings = scope.get(SettingsDependency)
        loaded = cls(settings, Path(tempfile.gettempdir()) / f"{settings.core.name}-startup.jsonl")
        loaded.apply()
        return loaded

    def write_to(self, log_file: Path):
        """Logs to `log_file` from now on; what was logged before stays in the old file."""
        self.log_file = log_file
        self.apply()

    def apply(self):
        """Configures logging from the current settings; debug output is on if either `debug` setting is."""
        app = self.settings.app
        replace(
            app.logging_settings,
            logging=self.logging_config(),
            debug=app.logging_settings.debug or app.debug,
        ).apply()

    def logging_config(self) -> dict[str, Any] | None:
        """Returns the `logging` of the app settings, with the `file` handler writing to `log_file`::

            {handlers: {file: {filename: "logs/wide_events.log"}}} -> {handlers: {file: {filename: <log_file>}}}
            {handlers: {console: {...}}}                           -> unchanged, the app logs to no file
            None                                                   -> None, the app configures logging itself
        """
        config = self.settings.app.logging_settings.logging
        if config is None or "file" not in config.get("handlers", {}):
            return config
        # new dicts: the config belongs to the settings and may be shared
        file = {**config["handlers"]["file"], "filename": str(self.log_file)}
        return {**config, "handlers": {**config["handlers"], "file": file}}

    def exit(self):
        """Does nothing: logging stays configured, so what happens after the scope closed is still logged."""

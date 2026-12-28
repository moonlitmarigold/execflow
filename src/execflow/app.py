from typing import ClassVar

from .core import Dependency, DependencyScope, InjectionDependency
from wide_events import *
from .settings import CoreSettings, AppSettings
from .args import ExecflowParseModel
from dataclasses import dataclass
import sys
import structlog
from wide_events import Settings
from .settings import FALLBACK_LOGGING
from .dependency.directory import DirectoryDependency
from .dependency.logging import LoggingDependency
from .dependency.settings import SettingsDependency


class App:
    """
    Inherit this class to configure the program run by the framework.
    In the __main__ use the classes .main() to start the framework.

    Collects all the base parameters like version, name or root folder

    Basic Run Process of the App:
    1. Load the Injection System and base dependencies configured from the App
    2. Get the run arguments and feed to the parser (base_parser_model)
    3. Let the parsed models change any necessary settings
    4. Reapply any settings that might have changed (logging)

    5. Build the execution plan, e.g. the workflow plan

    """

    base_parser_model:ClassVar[ExecflowParseModel]

    # the classes; each run builds fresh instances from their defaults, see load_settings()
    core_settings:ClassVar[type[CoreSettings]] = CoreSettings
    app_settings:ClassVar[type[AppSettings]] = AppSettings

    APP_DEPENDENCIES: ClassVar[tuple[type[Dependency], ...]] = (
    )
    BASE_DEPENDENCIES:tuple[type[Dependency], ...] = (
        SettingsDependency, DirectoryDependency, LoggingDependency,
    )

    def __init__(self):

        # the core logs through structlog, which prints to stdout until it is told to use the stdlib loggers
        structlog.configure(
            processors=[structlog.stdlib.render_to_log_kwargs],
            wrapper_class=structlog.stdlib.BoundLogger,
            logger_factory=structlog.stdlib.LoggerFactory(),
        )

        # Add a log_event
        scope = DependencyScope()
        scope.provide(core=self.core_settings(), app=self.app_settings())
        scope.load(InjectionDependency)
        scope.load_all(self.BASE_DEPENDENCIES)
        scope.load_all(self.APP_DEPENDENCIES)

        self.scope = scope


    def parse_arguments(self, scope:DependencyScope, argv: list[str]):
        # TODO: Use the dep version of the app and core on the settings
        args = sys.argv[1:] if argv is None else argv
        # the loaded ones, not new ones: the hooks' changes have to reach everything that uses the settings
        settings = self.scope.get(SettingsDependency)
        core, app = settings.core, settings.app
        parsed_model, _ = self.base_parser_model.parse_from_command(args)
        parsed_model.set_settings(core, app, scope)
        # again: the hooks may have changed the settings; an app can leave the dependency out
        if LoggingDependency in self.scope:
            self.scope.get(LoggingDependency).apply()
        return parsed_model, core, app

    def build_workflow_plan(self):
        pass


    def main(self,):
        scope = self.pre_run()
        parsed, core, app = self.parse_arguments(scope, [])
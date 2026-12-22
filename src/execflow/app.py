from typing import ClassVar

from .results import WorkflowResult
from .workflow import WorkflowPlan
from .dependency import Dependency, DependencyScope
from wide_events import *
from .plan import Plan
from .engine import Engine
from .vars import Vars
from .settings import CoreSettings, AppSettings
from .args import ExecflowParseModel
from dataclasses import dataclass
import sys
from wide_events import Settings
from .settings import FALLBACK_LOGGING

@dataclass
class RunInformation:

    scope:DependencyScope | None = None
    plan:WorkflowPlan | None = None

class App:
    """
    Inherit this class to configure the program run by the framework.
    In the __main__ use the classes .main() to start the framework.

    Collects all the base parameters like version, name or root folder

    Basic Run Process of the App:
    1. Get the run arguments and feed to the parser (base_parser_model)
    2. Let the parsed models change any necessary settings
    3. Load in the settings (logging config, triggers, etc)
    4. Load the base dependencies configured from the App

    """

    base_parser_model:ClassVar[ExecflowParseModel]

    # the classes; each run builds fresh instances from their defaults, see load_settings()
    core_settings:ClassVar[type[CoreSettings]] = CoreSettings
    app_settings:ClassVar[type[AppSettings]] = AppSettings

    fallback_logging: ClassVar[Settings] = FALLBACK_LOGGING  # until the args are parsed
    logging_settings: ClassVar[Settings] = Settings()  # the app's real logging

    BASE_DEPENDENCIES: ClassVar[tuple[type[Dependency], ...]] = ()

    def __init__(self):
        self.plan = Plan()
        self.scope = DependencyScope()
        self.vars = Vars()

    def pre_run(self):
        self.fallback_logging.apply()
        return DependencyScope()

    def parse_arguments(self, scope:DependencyScope, argv: list[str]):
        args = sys.argv[1:] if argv is None else argv
        core, app = self.core_settings(), self.app_settings()
        parsed_model, _ = self.base_parser_model.parse_from_command(args)
        parsed_model.set_settings(core, app, scope)
        return parsed_model, core, app


    def load_settings(self):
        # TODO: where to put all the logic for the loading?
        pass

    def main(self,):
        scope = self.pre_run()
        parsed, core, app = self.parse_arguments(scope, [])
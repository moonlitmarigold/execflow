from cli_parser import BaseParseModel
from dataclasses import dataclass
from .settings import CoreSettings, AppSettings
from .dependency import DependencyScope

class ExecflowBaseArg:
    """
    Mixin for the arg classes. Incooperates the "on_settings" and "on_parse" functions executed after the args are parsed.
    A plain class, not a pydantic model, as the cli_parser args are frozen dataclasses.
    """

    def on_settings(self, core_settings:CoreSettings, app_settings:AppSettings, scope:DependencyScope):
        pass

class ExecflowParseModel(BaseParseModel):
    """
    Adaptation from the cli_parser Class to cooperate the parsed models to have to ability to change settings or add
    Workflows to the execution plan
    """

    def set_settings(self, core_settings:CoreSettings, app_settings:AppSettings, scope:DependencyScope):
        self.on_settings(core_settings, app_settings, scope)

        for info in self.model_fields.values():
            parser = self.return_field_type(info)
            if self.is_base_model(parser):
                parser.set_settings(core_settings, app_settings, scope)
            else:
                parser.on_settings(core_settings, app_settings, scope)

    def on_settings(self, core_settings:CoreSettings, app_settings:AppSettings, scope:DependencyScope):
        pass
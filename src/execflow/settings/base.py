from pydantic import BaseModel, ConfigDict
from wide_events import Settings

class AppSettings(BaseModel):
    """
    List of changeable settings from the Parser
    Contains settings like the engine, runtime or debug mode, which can differ from argument to argument

    Every field has a default, so `AppSettings()` is the default version; a subclass overrides the defaults of its
    app. The arg hooks change the fields after parsing, so assignments are validated too.
    """

    model_config = ConfigDict(validate_assignment=True)

    # str as a placeholder for now
    runtime:str = "sync"
    engine:str = "main"

    debug:bool = False
    logging_settings:Settings = Settings()
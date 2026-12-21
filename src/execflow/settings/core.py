from pydantic import BaseModel, Field
from pathlib import Path

# TODO: Make ReadOnly
class CoreSettings(BaseModel):
    """
    List of unchangeable settings for the app
    includes parameters like name or version, which should not be changed by the parser.
    `name` and `version` have no sensible default: a subclass sets them, and `CoreSettings()` itself fails.
    """

    name:str = "Execflow"
    version:str = "0.0"
    root_path:Path = Field(default_factory=Path.cwd)

    def return_sample(self):
        pass
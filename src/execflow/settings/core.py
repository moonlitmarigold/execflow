from pydantic import BaseModel, Field
from pathlib import Path
from platformdirs import user_state_path
from ..folder_structure import DirectoryStructure

# TODO: Make ReadOnly
class CoreSettings(BaseModel):
    """
    List of unchangeable settings for the app
    includes parameters like name or version, which should not be changed by the parser.
    `name` and `version` have no sensible default: a subclass sets them, and `CoreSettings()` itself fails.
    """

    name:str = "Execflow"
    version:str = "0.0"
    # by the app's name, e.g. ~/.local/state/Execflow: the same folder no matter where the app is started
    root_path:Path = Field(default_factory=lambda settings: user_state_path(settings["name"]))
    structure:type[DirectoryStructure] = DirectoryStructure

    def return_sample(self):
        pass
from typing import ClassVar
from .core import Dependency, DependencyScope
from dataclasses import dataclass
from wide_events import DEFAULT_LOGGING, Settings

@dataclass()
class Config:

    NAME:ClassVar[str]
    VERSiON:ClassVar[str]

    RUN_DEPENDENCIES: ClassVar[tuple[type[Dependency], ...]] = ()
    LOGGING_CONFIG:dict = DEFAULT_LOGGING
    WIDE_EVENT_CONFIG:Settings = Settings()
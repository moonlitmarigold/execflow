"""Dependencies that execs need and the scopes that load them in order."""

from .base import *

from .directory import DirectoryDependency
from .injection import InjectionDependency
from .logging import LoggingDependency
from .settings import SettingsDependency

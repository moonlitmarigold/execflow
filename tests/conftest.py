import pytest
from termlog import LogConfig


# console only and warnings up: tests stay quiet and never write a log file
class QuietLogConfig(LogConfig):
    loggers = ("execflow",)


@pytest.fixture(autouse=True, scope="session")
def quiet_logging():
    QuietLogConfig.configure()

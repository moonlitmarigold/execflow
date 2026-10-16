import pytest
from termlog import LogConfig


# console only and warnings up: tests stay quiet and never write a log file
class QuietLogConfig(LogConfig):
    name = "execflow-tests"


@pytest.fixture(autouse=True)
def quiet_logging():
    QuietLogConfig.configure()

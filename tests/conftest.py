import logging
import tempfile

import pytest
from execflow import FunctionExec, LoadArgs, Sequence
from wide_events import LoggerNames, Settings


# keep the files an App creates (`root_path`, the startup log) out of the user's state folder, /tmp and the repo
@pytest.fixture(autouse=True)
def run_in_tmp_path(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.chdir(tmp_path)


# a loaded LoggingDependency configures logging for the whole process: undo it for the next test
@pytest.fixture(autouse=True)
def reset_wide_events():
    yield
    for name in LoggerNames:
        logger = logging.getLogger(name)
        for handler in logger.handlers[:]:
            logger.removeHandler(handler)
            handler.close()
        logger.setLevel(logging.NOTSET)
        logger.propagate = True
    Settings(logging=None).apply()


@pytest.fixture
def parse_args():
    """Returns a function that parses `argv` in the engine of an app, with everything else injected."""
    def parse(app, *argv):
        result = app.engine.start(Sequence("parse", (LoadArgs(ARGV=list(argv)), FunctionExec(app.parse_arguments))))
        assert result.ok, result
    return parse

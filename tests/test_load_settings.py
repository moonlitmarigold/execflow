from execflow import App
from wide_events import DEFAULT_LOGGING, Settings
from copy import deepcopy
from dataclasses import dataclass

config = deepcopy(DEFAULT_LOGGING)
config["handlers"]["file"]["filename"] = "test.log"

class LoggingApp(App):

    fallback_logging = Settings(logging=config)

def test_fallback():
    t = LoggingApp()
    t.pre_run()

    assert Settings.active().logging["handlers"]["file"]["filename"] == "test.log"
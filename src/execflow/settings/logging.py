from wide_events import Settings, DEFAULT_LOGGING
from copy import deepcopy
from platformdirs import user_state_path


config = deepcopy(DEFAULT_LOGGING)
config["handlers"]["file"]["filename"] = str(user_state_path("execflow") / "fallback.log")

# used until the args are parsed: they can still change the settings, but events from before that must not get lost
FALLBACK_LOGGING = Settings(
    logging=config,
    debug_logger_name="Exec-flow-debug"
)

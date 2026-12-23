import logging

from pytest import fixture, raises
from wide_events import LoggerNames, log_event

from execflow.inject import InjectionSystem, resolve_name, inject_args
from execflow.inject.error import InjectionDependencyNotLoaded, ArgumentNotLoaded


@fixture
def store():
    system = InjectionSystem.init()
    InjectionSystem.set(image="web", password="s3cr3t")
    yield InjectionSystem
    system.drop()


@fixture
def events():
    """The fields of every wide event logged during the test."""
    recorded = []

    class Recorder(logging.Handler):
        def emit(self, record):
            recorded.append(record.event)

    logger, handler = logging.getLogger(LoggerNames.EVENT_LOGGER), Recorder()
    level, disabled = logger.level, logger.disabled
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.disabled = False
    yield recorded
    logger.removeHandler(handler)
    logger.setLevel(level)
    logger.disabled = disabled


@inject_args
def deploy(image, password, tag="latest"):
    return image, password, tag


class Steps:
    @staticmethod
    @inject_args
    def static(image):
        return image

    @classmethod
    @inject_args
    def of_class(cls, image):
        return cls, image

    @inject_args
    def of_instance(self, image):
        return self, image


def test_resolve():
    with raises(InjectionDependencyNotLoaded):
        resolve_name('a')

    system = InjectionSystem.init()
    try:
        InjectionSystem.set(a="b")

        assert resolve_name('a') == "b"

        with raises(ArgumentNotLoaded, match="'c'.*'a'"):
            resolve_name("c")
    finally:
        system.drop()


def test_missing_args_are_filled_and_defaults_kept(store):
    assert deploy() == ("web", "s3cr3t", "latest")


def test_a_stored_value_wins_over_the_default(store):
    store.set(tag="v2")
    assert deploy() == ("web", "s3cr3t", "v2")


def test_passed_args_win_over_stored_values(store):
    assert deploy("api", tag="v1") == ("api", "s3cr3t", "v1")


def test_an_arg_without_value_or_default_raises_with_its_name(store):
    @inject_args
    def needs_port(port): ...

    with raises(ArgumentNotLoaded) as error:
        needs_port()
    assert error.value.name == "port"


def test_a_closed_system_raises_only_when_a_value_is_needed():
    with raises(InjectionDependencyNotLoaded):
        deploy()
    assert deploy("web", "pw") == ("web", "pw", "latest")


def test_static_class_and_instance_methods(store):
    steps = Steps()
    assert Steps.static() == "web"
    assert Steps.of_class() == (Steps, "web")
    assert steps.of_instance() == (steps, "web")


def test_var_args_are_not_injected(store):
    @inject_args
    def collect(image, *args, **kwargs):
        return image, args, kwargs

    assert collect() == ("web", (), {})
    assert collect("api", 1, extra=2) == ("api", (1,), {"extra": 2})


def test_the_event_names_the_injected_args_without_values(store, events):
    log_event(deploy)()

    assert events[0]["injected"] == {"deploy": ["image", "password"]}
    assert "s3cr3t" not in str(events)

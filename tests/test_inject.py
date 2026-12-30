import logging
from contextvars import ContextVar

from pytest import fixture, raises
from wide_events import LoggerNames, log_event

from execflow import ContextVarDependency, Dependency, DependencyScope, InjectionDependency
from execflow.core.inject import InjectionSystem, resolve_name, inject_args
from execflow.core.inject.error import InjectionDependencyNotLoaded, ArgumentNotLoaded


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


class ImageDependency(Dependency):
    def __init__(self, scope, image, tag):
        self.scope, self.image, self.tag = scope, image, tag

    @classmethod
    def load(cls, scope, image, tag="latest"):
        return cls(scope, image, tag)

    def exit(self): ...


class ChildImage(ImageDependency):
    @classmethod
    def load(cls, scope):
        return super().load(scope)


class PlainImage(ImageDependency):
    """Switches the injection off for the `load()` it inherits."""

    use_injection_system = False


class PlainDefault(Dependency):
    use_injection_system = False

    def __init__(self, image):
        self.image = image

    @classmethod
    def load(cls, scope, image="default"):
        return cls(image)

    def exit(self): ...


class ImageVar(ContextVarDependency):
    var = ContextVar("execflow.test.image")

    @classmethod
    def create(cls, scope, image):
        return image


def test_load_gets_the_scope_and_injected_args(store):
    with DependencyScope() as scope:
        loaded = scope.load(ImageDependency)
        assert (loaded.scope, loaded.image, loaded.tag) == (scope, "web", "latest")


def test_load_is_injected_through_super(store):
    with DependencyScope() as scope:
        assert scope.load(ChildImage).image == "web"


def test_load_without_a_value_raises_and_loads_nothing():
    with DependencyScope() as scope:
        with raises(InjectionDependencyNotLoaded):
            scope.load(ImageDependency)
        assert ImageDependency not in scope


def test_injection_can_be_switched_off(store):
    with DependencyScope() as scope:
        assert scope.load(PlainDefault).image == "default"
        with raises(TypeError, match="image"):
            scope.load(PlainImage)


def test_create_of_a_context_var_dependency_is_injected(store):
    with DependencyScope() as scope:
        scope.load(ImageVar)
        assert ImageVar.current() == "web"


def test_the_event_keeps_the_injected_args_of_every_load(store, events):
    @log_event
    def load_both():
        with DependencyScope() as scope:
            scope.load_all([ImageDependency, ImageVar])

    load_both()
    loads = [event for event in events[0]["nested_events"] if event["function"].endswith("load_dependency")]
    assert [event["injected"] for event in loads] == [
        {"ImageDependency.load": ["image"]}, {"ImageVar.create": ["image"]}]


def test_loads_and_exits_are_logged_with_the_dependency(store, events):
    with DependencyScope() as scope:
        scope.load(ImageDependency)
        # already loaded, so there is nothing to log
        scope.load(ImageDependency)

    name = ImageDependency.import_path()
    assert [(event["function"], event["dependency"]) for event in events] == [
        ("DependencyScope.load_dependency", {"name": name}), ("DependencyScope.exit_dependency", {"name": name})]


def test_a_failed_load_is_logged_with_its_error(events):
    with DependencyScope() as scope:
        scope.load(InjectionDependency)
        with raises(ArgumentNotLoaded):
            scope.load(ImageDependency)

    [failed] = [event for event in events if event["outcome"] == "failed"]
    assert failed["dependency"] == {"name": ImageDependency.import_path()}
    assert failed["exception"]["exception"].endswith("ArgumentNotLoaded")


def test_provide_opens_the_store_until_the_scope_closes():
    with DependencyScope() as scope:
        scope.provide(image="web")
        assert InjectionDependency in scope
        assert scope.load(ImageDependency).image == "web"
    assert not InjectionSystem.is_init()


def test_the_injection_dependency_opens_an_empty_store():
    with DependencyScope() as scope:
        scope.load(InjectionDependency)
        with raises(ArgumentNotLoaded, match="'image'"):
            scope.load(ImageDependency)


def test_provide_replaces_values_and_keeps_none():
    with DependencyScope() as scope:
        scope.provide(config={"a": 1}, tag="v1")
        scope.provide(config={"b": 2}, image=None)
        assert resolve_name("config") == {"b": 2}
        assert resolve_name("image") is None
        assert resolve_name("tag") == "v1"


def test_a_child_scope_provides_into_the_store_of_its_parent():
    with DependencyScope() as run:
        run.provide(image="web")
        with DependencyScope(parent=run) as workflow:
            workflow.provide(tag="v2")
            assert InjectionDependency not in workflow.loaded
            assert workflow.load(ImageDependency).tag == "v2"
        assert resolve_name("tag") == "v2"

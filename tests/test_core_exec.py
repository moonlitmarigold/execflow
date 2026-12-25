from dataclasses import FrozenInstanceError, dataclass

import pytest
from execflow import Dependency, DependencyScope
from execflow.core import Exec, FunctionExec
from execflow.core.inject import ArgumentNotLoaded, inject_args
from pydantic import TypeAdapter
from pydantic.errors import PydanticSchemaGenerationError


class Registry(Dependency):
    host = "ghcr.io"

    @classmethod
    def load(cls, scope):
        return cls()

    def exit(self): ...


@dataclass(frozen=True)
class BuildImage(Exec):
    output = "image"

    tag: str

    def run(self, registry, push=False):
        return f"{registry}/{self.tag}"


@dataclass(frozen=True)
class Push(Exec):
    NEEDS = (Registry,)

    def run(self, scope, image):
        return f"{image} -> {scope.get(Registry).host}"


@dataclass(frozen=True)
class Inspect(Exec):
    output = ("image", "digest")

    def run(self, image):
        return {"image": image, "digest": "ab"}


class Opaque: ...


@dataclass(frozen=True)
class Undumpable(Exec):
    value: Opaque

    def run(self):
        return self.value


class Images:

    @staticmethod
    def build(registry, tag="latest"):
        return f"{registry}/web:{tag}"

    @classmethod
    def owner_name(cls):
        return cls.__name__


class ChildImages(Images): ...


def test_runs_without_an_engine():
    assert BuildImage("web:1").run(registry="local") == "local/web:1"


def test_inputs_are_the_run_arguments_without_a_default():
    assert BuildImage("web:1").inputs() == ("registry",)
    assert Push().inputs() == ("scope", "image")


def test_needs_and_output_are_empty_by_default():
    assert (Exec.NEEDS, Exec.output) == ((), None)


def test_run_must_be_overridden():
    with pytest.raises(NotImplementedError, match=r"Exec doesn't define run\(\)"):
        Exec().run()


def test_execs_are_frozen_and_compare_by_their_fields():
    exec_ = BuildImage("web:1")
    assert exec_ == BuildImage("web:1")
    assert hash(exec_) == hash(BuildImage("web:1"))
    with pytest.raises(FrozenInstanceError):
        exec_.tag = "web:2"


def test_dump_holds_the_fields_only():
    assert BuildImage("web:1").dump() == {
        "exec": f"{__name__}.BuildImage", "exec_name": "BuildImage", "tag": "web:1",
    }


def test_an_exec_that_cant_be_dumped_still_runs():
    value = Opaque()
    assert Undumpable(value).run() is value
    with pytest.raises(PydanticSchemaGenerationError):
        Undumpable(value).dump()


def test_the_injection_fills_run_and_the_scope_gives_the_needs():
    with DependencyScope() as scope:
        scope.provide(scope=scope, registry="local")
        scope.load_all(Push.NEEDS)

        build = BuildImage("web:1")
        scope.provide(**{build.output: inject_args(build.run)()})

        assert inject_args(Push().run)() == "local/web:1 -> ghcr.io"


def test_a_missing_input_raises_with_its_name():
    with DependencyScope() as scope:
        scope.provide(scope=scope)
        with pytest.raises(ArgumentNotLoaded, match="'registry'"):
            inject_args(BuildImage("web:1").run)()


def test_one_output_takes_the_result_as_it_is():
    exec_ = BuildImage("web:1")
    assert exec_.outputs() == ("image",)
    assert exec_.named_outputs({"a": 1}) == {"image": {"a": 1}}


def test_several_outputs_take_a_dict():
    exec_ = Inspect()
    assert exec_.outputs() == ("image", "digest")
    assert exec_.named_outputs(exec_.run("web:1")) == {"image": "web:1", "digest": "ab"}


def test_without_an_output_the_result_is_dropped():
    assert Push().outputs() == ()
    assert Push().named_outputs("anything") == {}


def test_several_outputs_reject_anything_but_a_dict():
    with pytest.raises(TypeError, match="Inspect must return a dict with .*, got str"):
        Inspect().named_outputs("web:1")


@pytest.mark.parametrize("result", [{"image": "secret"}, {"image": "secret", "digest": "ab", "extra": 1}])
def test_several_outputs_need_exactly_their_names(result):
    with pytest.raises(ValueError, match="got the keys") as error:
        Inspect().named_outputs(result)
    assert "secret" not in str(error.value)


def build(tag, registry, push=False):
    return f"{registry}/{tag}"


def test_function_exec_takes_inputs_and_result_from_the_function():
    exec_ = FunctionExec(build, output="image")
    assert exec_.exec_name == "build"
    assert exec_.inputs() == ("tag", "registry")
    assert exec_.outputs() == ("image",)
    assert exec_.run("web:1", "local") == "local/web:1"


def test_function_exec_takes_static_and_class_methods():
    assert FunctionExec(Images.build).exec_name == "Images.build"
    assert FunctionExec(Images.build).run("local") == "local/web:latest"
    assert FunctionExec(Images.owner_name).run() == "Images"


def test_function_exec_args_are_no_inputs_and_are_never_injected():
    exec_ = FunctionExec(build, {"tag": "web:1"}, output="image")
    assert exec_.inputs() == ("registry",)
    with DependencyScope() as scope:
        scope.provide(registry="local", tag="other")
        assert inject_args(exec_.run)() == "local/web:1"


def test_function_exec_rejects_an_unknown_arg():
    with pytest.raises(TypeError, match="unexpected keyword argument 'tagg'"):
        FunctionExec(build, {"tagg": "web:1"})


def test_function_exec_rejects_what_cant_be_called():
    with pytest.raises(TypeError, match="func must be a function"):
        FunctionExec("build")


def test_function_exec_round_trips_through_json():
    exec_ = FunctionExec(build, {"tag": "web:1"}, output=("image", "digest"), NEEDS=(Registry,))
    adapter = TypeAdapter(FunctionExec)
    assert adapter.validate_json(adapter.dump_json(exec_)) == exec_
    assert exec_.dump() == {
        "exec": "execflow.core.function.FunctionExec", "exec_name": "build", "func": f"{__name__}:build",
        "args": {"tag": "web:1"}, "output": ["image", "digest"], "NEEDS": [f"{__name__}.Registry"],
    }


def test_an_inherited_class_method_loads_back_bound_to_the_child():
    adapter = TypeAdapter(FunctionExec)
    loaded = adapter.validate_json(adapter.dump_json(FunctionExec(ChildImages.owner_name)))
    assert loaded.run() == "ChildImages"


def test_a_lambda_runs_but_cant_be_dumped():
    exec_ = FunctionExec(lambda registry: registry.upper())
    assert exec_.run("local") == "LOCAL"
    with pytest.raises(ValueError, match="can't be imported back"):
        exec_.dump()

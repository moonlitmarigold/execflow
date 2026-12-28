from execflow import Engine, Pipeline, ExecWorkflow, FunctionExec, Dependency
from execflow import DependencyScope, Vars
from execflow.plan import Plan
from termlog import LogConfig, VerboseConsoleLogHandler, FileLogHandler, FileMirrorLogHandler

class Steps:

    @staticmethod
    def a(scope: DependencyScope, vars: Vars):
        raise NotImplementedError()


def test_engine(tmp_path):

    class AppFileLog(FileLogHandler):
        path = tmp_path / "logs" / "app.log"

    class BaseLogging(LogConfig):
        name = "execflow-tests"
        handlers = (VerboseConsoleLogHandler, AppFileLog, FileMirrorLogHandler)

    BaseLogging.configure()

    with Pipeline() as pipeline:
        with pipeline.plan.new_workflow(ExecWorkflow) as w1:
            w1.add(FunctionExec(Steps, "a"))
            _id = w1.id
        with pipeline.plan.new_workflow(ExecWorkflow) as w2:
            w2.after(w1)
        with pipeline.plan.new_workflow(ExecWorkflow) as w3:
            w3.pre_exec.append(w1)

        pipeline.run()



class PreData(Dependency):
    @classmethod
    def load(cls, scope: DependencyScope):
        return cls()

    def exit(self):
        pass


class PostConnection(PreData): ...


class NestedData(PreData): ...


def test_sub_workflow_dependencies_are_loaded():
    nested = ExecWorkflow().add_data(NestedData)
    pre = ExecWorkflow(pre_exec=[nested]).add_data(PreData)
    post = ExecWorkflow().add_connection(PostConnection)

    plan = Plan()
    with plan.new_workflow(ExecWorkflow) as main:
        main.add_data(PreData)
        main.pre_exec.append(pre)
        main.post_exec.append(post)

    assert main.data_dependencies == [PreData, NestedData]
    assert main.connection_dependencies == [PostConnection]

    with DependencyScope() as scope:
        engine = Engine(plan, scope, Vars())
        scope.load_all(engine.scope_dep)
        assert {PreData, NestedData, PostConnection} <= set(scope.loaded)

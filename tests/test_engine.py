from execflow import Engine, Pipeline, ExecWorkflow, FunctionExec
from execflow import DependencyScope, Vars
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

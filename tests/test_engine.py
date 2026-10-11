from execflow import Engine, Pipeline, ExecWorkflow, FunctionExec
from execflow import DependencyScope, Vars
from termlog import LogConfig, VerboseConsoleLogHandler, DebugLogHandler

class Steps:

    @staticmethod
    def a(scope: DependencyScope, vars: Vars):
        print(1)

class BaseLogging(LogConfig):

    loggers = ("execflow",)
    handlers = (
        VerboseConsoleLogHandler,
    )


def test_engine():

    BaseLogging.configure()

    with Pipeline() as pipeline:
        with pipeline.plan.new_workflow(ExecWorkflow) as w1:
            w1.add(FunctionExec(Steps, "a"))
            _id = w1.id
        with pipeline.plan.new_workflow(ExecWorkflow) as w2:
            w2.after(w1)

        pipeline.run()

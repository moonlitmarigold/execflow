from wide_events.triggers import TriggerRegister, BaseTrigger

execflow_trigger = TriggerRegister.new_namespace("execflow")

class ExecflowMainTrigger:

    def pre_start(self):
        pass
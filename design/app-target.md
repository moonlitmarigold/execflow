# App target

> An early sketch of how an app uses execflow. `Pipeline` was removed on 2026-12-28; `App` and the two-phase startup in
> [exec-engine.md](exec-engine.md) take its place.

```python
from execflow import App, Config, Pipeline


class App_Config(Config): # pydantic class
    # Every App using Execflow will define values like these
    name = ...
    version = ...
    #Engine = ...
    

# RUN
conf = App_Config()
# first round of parsing: Settings parsing (like debug or output folders)
with Pipeline(conf) as pipeline: # <- Load in the base dependencies (like logging)
    plan = pipeline.plan
    # parsing of the arguments to build the right config ( own parsing tool )
    # create the right plan
    
    #pipeline.load_settings(conf)
    # Split settings and plan:
    #   Settings: Things that wont change per run (version, name
    pipeline.set_plan(plan)
    
    pipeline.run()
    




    
```

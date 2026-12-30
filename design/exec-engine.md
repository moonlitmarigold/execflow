# Exec and Engine Notes

Ideas from 2026-12-23/24 for the base that every engine, runtime and the app itself run on. Built so far: `Exec`,
`FunctionExec`, `Flow`, `Group` and `Sequence` in `execflow/core/`. The old `execs/`, workflows, runtime, engine and
pipeline were removed on 2026-12-28, when execflow got its own repo; they are in infra at the tag `pre-split`. The
dependency and injection systems live in the core too since 2026-12-27; the settings, logging and directory dependencies
stay in `execflow/dependency/`, as they need execflow's settings.

Markers: **[decided]**, **[proposed]**, **[open]**.

## Exec

> An exec is one named piece of work: what it needs, what it does, and what it gives back.

```python
@dataclass(frozen=True)
class BuildImage(Exec):
    output = "image"               # the name its return value gets
    tag: str                       # known when planning

    def run(self, registry):       # known only when running
        return f"{registry}/{self.tag}"
```

- **[decided]** Most execs are classes whose instances go into the plan, like the arg classes of `cli_parser`.
- **[decided]** `FunctionExec` is the instance shortcut, so not every exec needs a class. It is not cachable:
  `FunctionExec(build, {"tag": "web:1"}, output="image")`, where the dict holds what is known when planning.
- **[decided]** Two kinds of input:

  | | Fields | `run()` arguments |
  |---|---|---|
  | Known | when planning | when running |
  | Come from | CLI, config | injection, earlier outputs |
  | Used for | JSON, hash, cache | the work itself |

- **[decided]** An exec returns its result; the engine stores it under `output`. This replaces writing to `vars`.
- **[decided]** `output` is one name (the result as it is) or a tuple of names (the result is a dict with exactly
  these keys). `named_outputs(result)` turns both into `{name: value}`.
- **[decided]** An exec doesn't catch errors, measure time, log or show progress (engine), doesn't know its order
  (group), and doesn't set up shared things (`Dependency`).
- **[decided]** A check is an exec that counts as failed if it returns something falsy: `Check` and `FunctionCheck` in
  `core/check.py`, built 2026-12-29. Checks have a method of their own, for the most room to customize:
  `BaseEngine.run_check()`, built 2026-12-30. With `warn`, a falsy return or a `CheckFailed` is only a warning.
- **[decided]** Timing the execs belongs to a layer, not to the engine: the `TimingLayer` fills in `started_at` and
  `duration_ms` of every result. Built on 2026-12-30.
- **[proposed]** The needs of a plan are checked before it runs: every `run()` argument without a default must be
  provided or be the `output` of an earlier exec.
- **[proposed]** Serializing is optional: an exec can be dumped if its fields can.

## Injection

- **[decided]** The scope itself goes into the injection, as both live equally long. An exec that needs a dependency
  takes `scope` and calls `scope.get(TerminalDependency)`; no lookup by type.
- **[decided]** An exec declares the dependencies it reads through `scope` in `NEEDS`, as they don't show in the
  signature of `run()`. The engine loads them and checks them before the run. Since 2026-12-28 `BaseEngine.start()`
  loads them, also those of nested flows.

## Cache

- **[decided]** Fixed inputs and outputs are what makes a cache possible.
- **[proposed]** key = exec class + fields + the values of the `run()` arguments; cached value = the return value.
- **[open]** What the key can't see: values read through `scope`, and changes to the code of `run()`.
- **[open]** Execs with an effect (deploy, write a file) can't be skipped just because the inputs are equal. Probably
  opt-in per class. See the workflow kinds in infra's `design/plan-workflow-notes.md`.

## Engine

**[proposed]** Groups say *what* runs next, the engine says *how* it runs. The core imports nothing from the rest of
execflow.

- `Flow(Exec)`: an exec made of execs, the base of `Group` and `Sequence`, see [Groups](#groups).
- `Engine`: runs one exec or flow through the layers; a `FlowHandler` drives the flows, see
  [Engine and FlowHandler](#engine-and-flowhandler).
- One result tree replaces `WorkflowResult` and `RuntimeResult`.
- App, engine and workflow become groups; the runtimes become engines with their own handlers. The app is two of them,
  see [Two-phase startup](#two-phase-startup).
- The app turns a failed result into an error message and an exit code, as the engine catches every error.
- One log event per run with the whole result tree: nested `log_event` calls are kept in the list
  `nested_events`, so sibling execs don't overwrite each other (since wide-events 3cf4871).
- The engine writes two event blocks: `exec` (name, type, depth, provided outputs, `warn`) and `flow` (steps, skipped
  ones, missing inputs of teardown steps). They hold names only, as a value may be a secret.
- The scope logs each load and exit of a dependency as an event with a `dependency` block, nested if an exec loads it.
  Since 2026-12-30, instead of structlog.

### Engine and FlowHandler

Suggested on 2026-12-27, decided on 2026-12-28. The `FlowHandler` in `core/engine/` is built and
runs one step at a time; the `ResourceHandler` is an empty class.

- **[decided]** The flow decides what runs next, the `FlowHandler` drives it, and the engine runs each exec:

  | Part | Job |
  |---|---|
  | `Flow.flow()` | decides the order: yields the steps to start now, returns whether the flow is ok |
  | `FlowHandler` | starts the yielded steps through the engine, waits for the next one to finish, sends `(step, result)` back, runs `on_verify` and `on_teardown`, and builds the result of the flow |
  | `BaseEngine` | tells flows from plain execs, wraps both in the layers, runs a plain exec: injection, outputs, errors to results |
  | `ResourceHandler` | limits how many execs run at once |

- **[decided]** The engine and the `FlowHandler` call each other, so nested flows need nothing extra:

  ```text
  engine.run(flow) -> layers -> FlowHandler -> engine.run(step) for each yielded step
  engine.run(exec) -> layers -> run_exec(exec)
  ```

- **[decided]** Only plain execs take a slot of the `ResourceHandler`. A flow that holds the last slot while it waits for
  its own steps deadlocks; reproduced on 2026-12-27 with a pool of one worker.
- **[decided]** So the limit can't be a layer that treats both alike, as the layers wrap flows too.
- **[decided]** A layer declares the dependencies it reads through the scope in `NEEDS`, like an exec. The engine loads
  them when it is created, before any exec, so they exit after everything the execs load. The core stays free of the
  UI: a report layer brings the `TerminalDependency` itself. Built on 2026-12-28.
- **[decided]** The engine also loads the `NEEDS` it is given itself, e.g. those of the app, before those of the layers.
  So nearly the whole run has logging and the UI. They load in the given order, and `values` are provided first, as
  `SettingsDependency` takes `core` and `app`. Built on 2026-12-30.
- **[open]** A dependency that can't load raises out of `BaseEngine(...)`, so there is no failed result and no layer sees
  the error. Two options from 2026-12-30, neither built:
  1. Load them wrapped in the `ErrorHandler`, whose job these errors will be later.
  2. Load them inside the layers that have no `NEEDS` themselves, e.g. the `ErrorLayer` and `TimingLayer`. The others
     can't be used yet, as their own dependencies are only being loaded.
- **[decided]** The built-in layers are declared around those of the user, built on 2026-12-30:

  ```text
  OUTER_LAYERS (ErrorLayer) -> LAYERS -> INNER_LAYERS (TimingLayer) -> run_exec / run_flow / run_check
  ```

  The timing is innermost, so it measures only the work and the other layers can read the time. The `ErrorLayer` does
  nothing yet: it only sees what a layer or a flow raises, as errors of `run()` are results already.
- **[decided]** A layer that treats every kind alike overrides `wrap_run(get_result, exec_info)`. It is
  around `get_result`, so it also runs in a layer that overrides `run_exec()`.

### Two-phase startup

From 2026-12-27. Since 2026-12-30 the engine loads the settings, logging and directory when it is created, so the
startup flow only has to parse the args.

- **[decided]** The app starts the engine twice on the same scope: first the startup, then the plan. The plan can't be
  built earlier, as the workflows depend on the loaded apps and the parsed args:

  ```python
  with engine.scope:
      booted = engine.start(Sequence("startup", (ParseArgs(),)))
      if not booted.ok:
          return booted
      return engine.start(self.build_plan())
  ```

- **[proposed]** `start()` runs once per phase, `run()` once per step. `start()` collects the `NEEDS` of all its steps,
  also those in nested flows and hooks, and loads them with `scope.load_all()` before the first exec. So a missing
  dependency stops the phase early, and parallel execs never load the same one twice. What the startup already loaded
  is skipped. Loading is built (`Exec.needs()`, `Flow.needs()`, 2026-12-28), and `start()` runs the exec since
  2026-12-30.
- **[proposed]** The app closes the scope, not `start()`: otherwise the first phase would close what the second needs.
- **[proposed]** How something gets into the run:

  | Situation | Use |
  |---|---|
  | An exec needs something, e.g. a terminal | `NEEDS`, loaded by `start()` |
  | An exec produces a plain value | `output` |
  | An exec sets something up for the whole run | `scope.load()` in its `run()`, only in the startup |

  Example: `LoadSettings` has `output = ("core", "app")`, then `LoadBase.run(scope, core, app)` loads the
  `SettingsDependency`, which gets both by injection. The last row stays in the startup because a plan doesn't show it,
  so it can't be checked before the run.
- **[open]** A dependency that needs the output of an exec in the plan, e.g. a connection to a server the run created,
  can't load in `start()`. Probably the `NEEDS` of a flow, loaded into a child scope when that flow starts.

### Groups

From 2026-12-27. `Flow`, `Group` and `Sequence` are built in `core/flow.py`, and the `FlowHandler`
drives them since 2026-12-28. A sketch with threads worked, but without injection and outputs.

- **[decided]** Two basic kinds, both made of execs, groups or sequences:

  | | Order | When a step fails |
  |---|---|---|
  | `Group` | a step waits only for the steps it depends on | only the steps that depend on it are skipped |
  | `Sequence` | strictly one after another | all later steps are skipped |

- **[proposed]** `flow()` is a generator: it yields the steps to start now and gets back whichever step finishes next.
  So a step in a `Group` starts as soon as its own dependencies are done. The engine only drives it, so it knows no
  kind of group:

  ```python
  class Sequence(Flow):
      def flow(self):
          for step in self.body:
              _, result = yield (step,)
              if not result.ok:
                  return False
          return True
  ```

- **[proposed]** Both extend a base `Flow`, as do later kinds: `Retry`, `Until` (a loop, always with a limit) and
  `Ensure` (skip if already true). Built when a workflow needs them. The engine never changes the order, as the same
  plan would then mean different things on different engines.
- **[proposed]** A `Group` gets its order from the inputs and outputs of its steps, plus an explicit `after` for steps
  that share no value. Inputs with a default count too, as the injection replaces a default. Two steps of a group
  can't provide the same output.
- **[decided]** A flow collects its outputs from the steps of its body, also through nested flows; they are never set by
  hand. In a `Sequence`, a later step replaces an earlier value of the same name. Outputs of the hooks stay inside.
- **[proposed]** Its inputs are what no step inside provides, so flows can be nested in a `Group` like any exec.
- **[open]** Two flows in a `Group` that use the same output name, e.g. `web` and `api` both building an `image`, are
  rejected, as every name goes up.
- **[decided]** Every group and sequence can have `on_verify` and `on_teardown`, so each level can have its own.
- **[proposed]** They are fields that hold execs, not registered callbacks, so they are hashed, dumped and reported.
  `on_verify` runs only if the steps were ok, and a failed one fails the group. `on_teardown` always runs once the
  group started, also on Ctrl-C. The `FlowHandler` runs both, the same way for every kind.
- **[decided]** The checks in `on_verify` run as a `Group` since 2026-12-29, so one run shows every failed check. Two
  checks with the same output are rejected when the flow is created.
- **[proposed]** The engine reports the steps of the body that never ran as skipped.
- **[decided]** Every group can have its own name. This replaces the fixed phases `setup`, `exec`, `verify` and
  `teardown` of `WorkflowPlan`: names and the two hooks cover them.
- **[proposed]** The name is only a label: the engine never acts on it, and the class name is the default.
- **[proposed]** Counting: each group counts its direct steps, so every level of the result tree has its own `3/4`.
  This replaces `full_len` and the sum over the phases in `WorkflowResult.count`.
- **[proposed]** A group's status comes from its own `flow()`, not from its counts: a `Retry` that worked on the third
  try is ok, although two of its steps failed.
- **[proposed]** The body is a field, so it can be hashed and its inputs checked before the run. Steps created inside
  `flow()` can't be. The hash covers the definition of a loop; how often it ran belongs in the result.
- **[open]** The number of steps of a loop isn't known before it ran, so a progress bar has to grow or count only the
  top level.
- **[proposed]** A failed teardown step fails the group, as something was left behind; the other teardown steps still
  run. Built this way on 2026-12-28.
- **[decided]** A teardown step whose input was never provided, because the step that provides it failed, is skipped.
  A step that creates something and then fails has to clean up itself.

### Levels and reports

The user builds the engine. These are suggestions, tried in a sketch on 2026-12-24.

- **[proposed]** The engine opens one level per group: a `DependencyScope` and a copy of the injection values. Both end
  with the group, and the outputs of its steps go up. That also solves the first two known problems below.
- **[proposed]** A `with` across several execs is a group with `NEEDS`: `load()` is the enter, `exit()` the exit.
- **[proposed]** Reports: one context manager in the engine around every exec. A group's stays open while its children
  run, so execs never open or close a report.
- **[proposed]** Something is an exec only if it should be reported, skipped, checked or cached on its own; everything
  else stays plain Python inside `run()`. So a loop is a group only if each round should show up in the report, and
  otherwise a normal `for`. There are no `If` or `With` execs.
- **[open]** `exit()` isn't told whether the group failed, which a commit or rollback needs.
- **[open]** `scope.provide()` loads its own `InjectionDependency`; with levels, the engine has to own the store.

## Known problem, fixed later

**[open]** The injection store is one `ContextVar` without layers:

- Parallel workflows can overwrite each other's outputs. Today `Vars.child()` prevents that.
- A child scope that provides itself as `scope` replaces its parent's entry, which stays wrong after the child closed.
- New threads don't see the store, unless they run in a `copy_context()`.

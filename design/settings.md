# Settings

> Moved from infra's `design/DESIGN.md` on 2026-12-28; from my notes of 2026-10-20. infra is the example app.
> Markers: **[decided]** agreed, **[proposed]** suggested but not agreed yet, **[open]** still to discuss.
>
> Not built. Today an app has `CoreSettings` and `AppSettings`, loaded through the `SettingsDependency`; `conf.py` is a
> draft that nothing imports and that fails on import (a dict as a dataclass default).

- **[decided]** execflow defines the general settings with defaults (e.g. the home, the runtime). An app overrides them
  and adds its own, like Django's `global_settings` and a project's `settings.py`.
- **[decided]** The settings are globally accessible, like `django.conf.settings`, without a scope passed in.
- **[decided]** They load their own values first and derive everything else. No path is fixed on import.
- **[decided]** execflow provides the layers, their merge, and an overview of every setting with its value and source.
  Which layers exist and what they hold is up to the app; infra has program, session, repo and project.

## How it works [proposed]

Prototyped on 2026-10-20 (layer order, overview, global access and a spawned worker process worked; the env
override is untested).

| Django | execflow / infra |
|---|---|
| `django.conf.global_settings` | `execflow.conf.Settings`, a frozen pydantic-settings model: `home`, `runtime`, … |
| the project's `settings.py` | `infra.settings.InfraSettings(Settings)`: overrides `home`, adds fields and `layers` |
| `from django.conf import settings` | `from execflow.conf import settings`, a lazy global (`LazySettings`) |
| `os.environ.setdefault("DJANGO_SETTINGS_MODULE", …)` | `settings.configure("infra.settings.InfraSettings")`, first line of `main()` |
| `ImproperlyConfigured` | an error on first access if nothing is configured |
| `override_settings` | `settings.override(...)` for tests |

**Loading**, on the first attribute access, under a lock:

1. **Own settings.** The configured class is built from its defaults and env vars only. This fixes the
   bootstrap values, above all `home`.
2. **Everything else.** Each layer finds its store through phase 1, e.g.
   `Repo.path(program) = program.home / "repo" / "settings.json"`. The layers are read lowest first,
   merged, and the class is built again with them. Derived values (`session_dir`, `history_dir`, the log
   path) are `computed_field`s, never module constants.

**Priority**, lowest to highest: class defaults → repo → project → session → env vars.

**Overview:** while merging, the loader records where each value came from: `default`, a layer name, `env`, or
`derived` for computed fields.

**Why a global and not a `ContextVarDependency`:** new threads don't inherit ContextVars, but every
thread sees a module global. `configure()` puts the class path in the env, so a spawned worker
process loads the same settings by itself.

**Rules:**
1. **Nothing reads `settings` at import time.** No module constants or class-attribute defaults built
   from it, or importing would load it before `configure()` ran.
2. **Bootstrap fields can't come from a layer.** If the repo layer set `home`, the layers would already
   have been read from the old home. The loader raises.
3. **The settings are frozen.** Commands that change a setting (e.g. `infra backend set`) write to a
   layer's store. Tests use `settings.override(...)`.
4. **Settings hold configuration, not run state.** Run state stays in the injection and the dependencies.

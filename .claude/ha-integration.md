# Shared context of the Home Assistant integrations

This file is kept in step with the `ha-dev-environment` Copier template by `copier update`: do not edit it here, improve it in the template. `CLAUDE.md` imports it and adds what belongs to this repository only; what `CLAUDE.md` states overrides the defaults below.

## The repository

- A Home Assistant custom integration generated from the `ha-dev-environment` Copier template. The project variables are in `.copier-answers.yml`.
- Integration code: `custom_components/pi_hole_v6/`. The folder name must stay exactly the domain: the release zips it under that name.
- No bundled API client: a single `integration` lint and test scope.
- Tests in `tests/`. Design notes in `docs/`: `docs/architecture.md`, and `docs/design/<feature>.md` for a sizeable feature.
- The Home Assistant version that matters is the `homeassistant` pin in `pyproject.toml`. Check the developer documentation (developers.home-assistant.io) and the core source for it rather than relying on memory: APIs change between releases.

## Commands

- `scripts/lint [scope]` and `scripts/test [scope]` run the same checks as CI: green locally predicts green in CI. Each test scope has its own coverage floor (`coverage_fail_under` in `.copier-answers.yml`, currently 0 %).
- `scripts/develop` starts Home Assistant against the gitignored `./config`.
- Always `uv run --no-sync …`, never `uv sync`: a sync uninstalls the packages a local Home Assistant needs.
- A new dependency: exact `==` pin in the `requirements` of `manifest.json`, added to `pyproject.toml` so the tests can import it, then `uv lock`.

## Files managed by the template

Do not edit, in this repository, the files that `copier update` keeps in step: `scripts/`, `.github/workflows/`, `.pre-commit-config.yaml`, `.commitlintrc.mjs`, `.copier-answers.yml`, `.claude/agents/`, `.claude/commands/`, this file. Change them in `ha-dev-environment` and release a template tag. `CLAUDE.md`, `README.md`, `hacs.json`, `manifest.json` and the integration code belong to the repository.

## Git

- `develop` takes day-to-day work through pull requests; `main` takes releases, through a pull request from `develop` titled `Release vX.Y.Z`. Never commit directly on `develop` or `main`: work on a topic branch `<type>/<short-topic>` (for example `feat/initial-implementation`).
- Commit messages follow `.commitlintrc.mjs`: `type: subject` with a type among `feat`, `fix`, `docs`, `style`, `refactor`, `test`, `chore`, `ci`, no scope, lowercase subject of 15 to 100 characters, no trailing period, **no body and no footer**. So no `Co-Authored-By` or other trailer: commitlint rejects them. Pass the message with a single `-m`.
- The git hooks (pre-commit and commit-msg, through `prek`) run on every commit. Never `--no-verify`. If a hook only rewrote files, stage them and commit again.
- The version in `manifest.json` is not bumped by hand: the release workflow writes it from the tag of the GitHub release.

## Design defaults

Unless `CLAUDE.md` says otherwise:

- **The client is a boundary.** It alone talks to the external service, returns the integration's own typed models and raises its own exceptions; it never imports `homeassistant`. No library type or exception leaks out of it.
- **No blocking I/O on the event loop.** Async HTTP through Home Assistant's shared `aiohttp` session; a synchronous library in an executor, under a timeout the client enforces.
- **Home Assistant patterns.** Config flow with a unique id, `DataUpdateCoordinator`, `entry.runtime_data`, `has_entity_name = True`, translations for every user-facing string, `ConfigEntryNotReady` / `UpdateFailed` (and `ConfigEntryAuthFailed` only when there is authentication), diagnostics with secrets redacted.
- **Designed for restarts.** The last good data is persisted with `homeassistant.helpers.storage.Store` (one store per config entry, saved after each successful refresh, removed with the entry). A restart serves fresh stored data without calling the source and falls back to it when a refresh fails. Nothing time-dependent lives only in memory.
- **Attribute keys are English** `snake_case`; values coming from the source keep the source's language.
- **Quality.** Everything typed (pyright), Google-style docstrings with every argument documented, tests without network access.

## Home Assistant API notes

Read in the source of `homeassistant` 2026.11.2, the version the template pins. Check them again against the pin of `pyproject.toml` when it moves.

- **Schemas** use `probatio` (`import probatio`), not `voluptuous`: Home Assistant's own lint configuration bans voluptuous.
- **`async_setup_entry` and `async_unload_entry` return `None`.** A custom integration that returns a boolean is tolerated (Home Assistant ignores it for custom integrations), but it is not what the core expects.
- **Actions are registered in `async_setup`** (quality scale rule `action-setup`), not in `async_setup_entry`. A handler must be decorated with `@callback` or be a coroutine: any other synchronous function runs in a thread, and changes the data outside the event loop.
- **A single-instance integration** sets `"single_config_entry": true` in `manifest.json`. An action finds its entry with `homeassistant.helpers.service.async_get_config_entry(hass, DOMAIN, None)`, which raises a `ServiceValidationError` when the entry is not loaded.
- **`Store.async_delay_save` is a debounce**: each call pushes the write back to `delay` seconds after the last call, and the data function is evaluated when the write happens. The final write is tied to the stop of Home Assistant, not to unloading an entry: call `async_save` in `async_unload_entry`, or a reload inside the delay loses the last changes. `atomic_writes=True` avoids a truncated file.
- **A `DataUpdateCoordinator` only runs while it has a listener.** Its timer starts with the first listener and stops with the last one, and "Enable polling for changes" turned off stops it too. For entities that are disabled by default, keep one permanent listener (`entry.async_on_unload(coordinator.async_add_listener(lambda: None))`). `async_update_listeners` refreshes the entities without moving the timer; `async_set_updated_data` restarts it.
- **`_unrecorded_attributes` is a class attribute**: `Entity.__init_subclass__` reads it once per class, so a value set in `__init__` is ignored.

## Agents

`.claude/agents/` holds the generic agents of the template. A feature goes `ha-architect` (design in `docs/`) → `ha-developer` (code) → `ha-test-writer` (tests and coverage) → `ha-reviewer` (read-only review). `ha-ci-quality-guardian` runs the CI checks before a commit or a pull request, `ha-release-manager` prepares a release, `ha-lookup` answers quick factual questions, `ha-webdesigner` designs the brand images.

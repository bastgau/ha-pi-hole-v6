# Pi-hole V6 Integration

@.claude/ha-integration.md

The line above imports the context shared by every integration of the `ha-dev-environment` template, kept in step by `copier update`. This file belongs to the repository: the template generates it once and never touches it again. Fill in the sections below; what they state overrides the shared defaults.

## What it does

<!-- What the integration exposes to Home Assistant (platforms, entities, services) and for whom. -->

## Data source

<!-- The external service or library: how it is reached, authentication, rate limits, how fresh its data is. -->

## Pitfalls of the data source

<!-- What is surprising in its data or behaviour: time zones, missing fields, language of the values, errors that look like successes. -->

## Fixed decisions

<!-- Decisions already taken and not to be reopened, in particular any departure from the shared design defaults, with the reason. -->

## What does not apply from the shared defaults

<!-- Shared defaults that do not fit this integration, for example the client boundary, a refresh coordinator or the restart cache when there is no external source. -->

## README

<!-- Who writes the README (no agent does it unless asked): installation, actions, removal, known limits. -->

## Brand

<!-- Colour, style and constraints for the images, fixed before the first pass of ha-webdesigner: a pass is what costs. -->

## Review points

- Entity names in `translations/*.json` shape entity ids, in the languages of Home Assistant's `NATIVE_ENTITY_IDS` and in English for the others. Rewording, adding or removing one changes the ids of entities created afterwards and the result of "Recreate entity IDs", never the existing ids. A change in `en.json` must be carried over to the ids listed in `docs/` and `tests/test_entity_ids.py`.

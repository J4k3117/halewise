<!-- SPDX-License-Identifier: AGPL-3.0-only -->

# Architecture

Halewise is a **modular monolith**: one backend process (Python/FastAPI) and one frontend (React), strictly cut
into **modules**. Each module can be developed on its own without breaking the others.

![Architecture overview](../images/diagram-architecture.png)

```mermaid
flowchart TB
  subgraph Frontend["Frontend (React, src/features/&lt;id&gt;)"]
    home[Home] --- stats[Statistics] --- coachUI[Coach chat]
    trainUI[Training] --- foodUI[Nutrition] --- bodyUI[Weight]
  end
  subgraph Backend["Backend (FastAPI, halewise.modules.&lt;name&gt;)"]
    api[/"/api/&lt;module&gt;/…"/]
    coach[coach] -->|tools| tools[(Tool registry)]
    tools --> training & nutrition & body
    training --> exercises
    nutrition --> foods
    coach --> llm[llm: Ollama / OpenAI-compatible]
  end
  Frontend -->|"typed clients from contracts/openapi"| api
  Backend --> pg[(PostgreSQL)]
```

## The rules (checked automatically)

| Rule | Checked by |
|---|---|
| A module imports only `halewise.contracts`, `halewise.core` and the **`ports.py`** of modules **below** it. | import-linter, `tests/architecture` |
| Modules in the same layer do not know each other. Communication upwards goes through **events** only. | import-linter |
| Every module has **its own tables** (prefix = module name), no foreign keys across module boundaries. | `ModuleSpec`, architecture test |
| Every module has **its own migration chain** (`backend/migrations/versions/<module>/`). | migration test |
| Each module's API is published as OpenAPI in `contracts/openapi/<module>.json`; the frontend only uses types generated from it. | `make contracts-check`, `gen:api:check` |
| Frontend features do not import each other. | eslint-plugin-boundaries |

## Layers

| Layer | Modules |
|---|---|
| 6 | `coach` – may read everything below (through ports) and use all tools |
| 5 | `insights` – read-only views for statistics, home page and coach context |
| 4 | `goals`, `integrations` |
| 3 | `training`, `nutrition`, `body`, `activities` |
| 2 | `exercises`, `foods` |
| 1 | `settings`, `llm`, `jobs` – infrastructure |

The generated pages (actual imports, data model, tools) are under [generated](generated/modules.md):
[modules and events](generated/modules.md), [data model](generated/data-model.md), [coach tools](generated/tools.md).

## Structure of a module

```text
backend/src/halewise/modules/<name>/
  ports.py     # public interface (protocols + DTOs) - the only thing other modules may import
  models.py    # tables <name>_*
  service.py   # implementation of the ports
  api.py       # HTTP endpoints /api/<name>/…
  tools.py     # tools for the AI coach (<name>_<verb>)
  module.py    # MODULE = ModuleSpec(...) - registration with the core
  adapters/    # replaceable implementations (e.g. Open Food Facts, fake)
```

The **`body`** module is the complete reference example; new modules follow its patterns. Modules register
through `module.py`; `app.py` is never edited to add one. Time comes from `scope.clock` / `scope.today()`, never
from `datetime.now()` in domain code.

## Live updates

Every event also goes to the frontend after the commit: `GET /api/system/events` (server-sent events). When it is
quiet for a while, the stream sends a `: ping` comment every 20 s so proxies keep the connection open. The
frontend reloads the matching data per event (`EVENT_INVALIDATIONS` in `frontend/src/lib/events`). If the
connection drops, it reloads all common data after reconnecting, because events may have been missed.
Example: when the coach writes a weekly review, `coach.review_created` (session, calendar week) tells the UI, and
it reloads the session list and the latest review.

## Images (media store)

Images are not stored in the database but as files under `data/media/<module>/<id>.<ext>`
(`halewise.core.media`). A module only reaches its own folder: `scope.media("<own name>")`; an architecture test
checks this.

- Only JPEG, PNG and WebP are allowed. The file content is checked (magic bytes), not just the declared type.
- At most 8 MB per image. `decode_data_url` turns a data URL (as with a photo sent to the coach) into bytes and
  type.
- Files are not part of the transaction: save the file first, then write the ID to the table; delete only after
  the commit (`scope.on_commit`).
- `data/media` belongs in the backup (see [Operations](../operations.md#backup)).

## Shared charts (frontend)

Features do not build charts with recharts themselves; they use the building blocks from `src/lib/ui/charts/`
(imported through `src/lib/ui`). This keeps home, statistics, weight and training consistent.

| Building block | Purpose |
|---|---|
| `LineSeriesChart` | values over time: several series (line, dots or both), optionally a band (e.g. target range) |
| `BarSeriesChart` | bars (e.g. per week), optionally a dashed target line |
| `Sparkline` | small line without axes for cards |
| `StatusHeatmap` | rows × columns (e.g. muscle group × week), colour by status: too little · on target · too much |
| `RangeTabs` + `rangeStartDay` | range `4W · 12W · 6M · 1Y · All` and its first day |

Colours come only from the theme variables (`--halewise-*`); series 1 is always the accent (`CHART_COLORS`).
Empty data shows a quiet hint instead of an empty chart. The feature formats values (`formatValue`, `formatX`);
texts such as "Target" and "Range" live in the shared translations (`common`).

## Language (English / German)

The UI is available in English and German. The choice is made in the settings and stored on the server
(`settings` module, `GET/PATCH /api/settings`), so it applies on all devices. On the first start the app takes the
browser language (`navigator.languages`), otherwise English, and saves it.

- Texts live only in `i18n/en.json` and `i18n/de.json`. Both files have the same keys; a test checks this, and a
  missing translation fails CI.
- Numbers and dates are formatted with `i18n.language` as locale (never a fixed `"de-DE"`).
- The backend reads the language through `SettingsService.language()` (port of the `settings` module, default
  `en`). Shorter: `await scope.language()`, once per request or job; without the `settings` module it is always
  English.
- Everything the backend writes itself exists in English and German (`halewise.core.i18n`): tool summaries, the
  coach prompt, weekly reviews, photo assessments, fixed texts. In short:
  `tr(lang, "Weight logged", "Gewicht eingetragen")`, numbers with `decimal(value, lang)`.
- Errors get a `Text("English.", "Deutsch.")`; the response (problem details, `detail`) comes in the chosen
  language.
- The names of the built-in exercises are stored in German in the database and in English in the code
  (`exercises/seed.py`); the search finds both.
- Tests: the default is English; the fixture `german` switches one test to German.

## The AI coach and its tools

![How the AI coach works](../images/diagram-coach.png)

```mermaid
sequenceDiagram
  actor User
  participant UI as Chat (frontend)
  participant C as coach
  participant L as llm (Ollama / OpenAI-compatible)
  participant T as Tool registry
  participant N as nutrition
  User->>UI: "ate 200 g skyr"
  UI->>C: message
  C->>L: history + tools (JSON schema)
  L-->>C: tool call nutrition_add_entry
  C->>T: call(nutrition_add_entry, …)
  T->>N: save entry
  N-->>T: ToolResult (summary, undo)
  T-->>C: result
  C-->>UI: action card "Logged: 200 g skyr" [Undo]
```

Each module offers its tools in `tools.py`. The coach hands them to the model as JSON-schema functions over the
OpenAI-compatible API (Ollama, vLLM, LM Studio or a hosted provider with a key). The model has no other tools and
no internet access: it looks up unknown foods with `foods_search` and otherwise asks. Demo and tests use a fake
adapter with fixed rules.

Which model answers is set in `[modules.llm]` (`openai_base_url`, `openai_model`) or in stored endpoints
(`/api/llm`). The modules' code does not change.

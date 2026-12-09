<!-- SPDX-License-Identifier: AGPL-3.0-only -->

# Contributing

Contributions are welcome: bug reports, ideas, documentation, translations and code. For anything larger than a
small fix, please open an issue first so the approach can be agreed on before the work starts.

## Development setup

Requirements: Python 3.13 with [uv](https://docs.astral.sh/uv/), Node.js 22 with npm, Docker (for the dev
database).

```bash
make sync                            # backend (uv) and frontend (npm) dependencies
make db-start                        # PostgreSQL on 127.0.0.1:55433
make dev                             # backend :8000 with reload + frontend http://localhost:5173
git config core.hooksPath .githooks  # once per clone: runs make check-fast before every push
```

`make demo` starts a local instance with made-up data ([docs/demo.md](docs/demo.md)). More details:
[docs/development.md](docs/development.md).

## Make targets

| Command | What it does |
|---|---|
| `make check` | everything CI runs (lint, types, import rules, tests, frontend checks, generated files) |
| `make check-fast` | quick pre-push check without database and frontend |
| `make test MODULES=body` | tests of one module plus the architecture tests |
| `make format` | ruff and prettier |
| `make contracts` | regenerate OpenAPI, tool schemas and frontend API types after API or tool changes |
| `make diagrams` | regenerate the generated architecture pages |
| `make screenshots` | regenerate the README images |
| `make secrets` | secret scan of the git history and the working tree with gitleaks (CI runs it too) |
| `make help` | all targets |

## Repository layout

- `backend/` – Python package `halewise` (`contracts/`, `core/`, `modules/<module>/`)
- `frontend/` – React, Vite, TypeScript, Tailwind (`src/app/` shell, `src/features/<id>/`, `src/lib/`)
- `contracts/` – generated OpenAPI and tool schemas per module
- `deploy/` – Dockerfile, Compose file, backup script
- `docs/` – documentation

## Architecture rules

Halewise is a modular monolith. The rules are enforced by import-linter, architecture tests and CI; the full
description is in [docs/architecture](docs/architecture/index.md).

- Modules sit in layers: `1 settings, llm, jobs · 2 exercises, foods · 3 training, nutrition, body, activities ·
  4 goals, integrations · 5 insights · 6 coach`.
- A module imports only `halewise.contracts`, `halewise.core` and the `ports.py` of modules in lower layers.
  Modules in the same layer never import each other; communication upwards goes through events.
- Each module owns its tables (prefix `<module>_`), has no foreign keys to other modules and its own Alembic branch
  in `backend/migrations/versions/<module>/`.
- Modules register through `module.py` (`ModuleSpec`); `app.py` is not edited to add one.
- Coach tools live in the module's `tools.py`, named `<module>_<verb>`. Tools that change data return an `undo`
  call.
- Domain code takes time from `scope.clock` / `scope.today()`, never from `datetime.now()`.
- Frontend features never import each other; shared code goes to `src/lib/`. UI strings go through i18n
  (`src/features/<id>/i18n/en.json` and `de.json`, same keys in both).
- The `body` module (backend, `frontend/src/features/body/`) is the reference for new code.

## Tests

- Backend tests live in `backend/tests/modules/<module>/`, frontend tests next to the component (`*.test.tsx`,
  MSW for the API).
- No network in tests except the test database. Tests never call real language models; the `demo` profile and
  the tests use fakes.
- Database tests use `HALEWISE_TEST_DATABASE_URL` if set, otherwise the dev database from `make db-start`.
- New behaviour and fixed bugs come with a test.

## Commits and pull requests

1. Branch from `main`: `feat/<issue>-<short-name>` or `fix/<issue>-<short-name>`.
2. Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/) with the module as scope,
   in English, for example `feat(body): show the trend over 365 days` or `fix(nutrition): round servings`.
3. Before opening the pull request: `make check` is green; after API or tool changes `make contracts` and
   `make diagrams` leave no open changes.
4. Open the pull request against `main` and reference the issue (`Fixes #123`). Keep it focused on one topic.
5. Code, identifiers, comments and docstrings (Google style) are in English.

## Code of conduct

Be kind and constructive. Harassment and personal attacks are not accepted in issues, pull requests or
discussions.

## Security issues

Please do not report vulnerabilities in public issues. See [SECURITY.md](SECURITY.md).

## License

Contributions are licensed under the [GNU Affero General Public License v3.0 only](LICENSE) (AGPL-3.0-only), the
same license as the project.

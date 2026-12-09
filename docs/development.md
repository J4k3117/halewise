<!-- SPDX-License-Identifier: AGPL-3.0-only -->

# Development

## Run locally

Requirements: Python 3.13 with [uv](https://docs.astral.sh/uv/), Node.js 22 with npm, Docker (for the dev
database).

```bash
make sync        # install backend (uv) and frontend (npm) dependencies
make db-start    # PostgreSQL 18 in Docker on 127.0.0.1:55433
make dev         # backend :8000 with reload + frontend :5173
git config core.hooksPath .githooks   # once per clone: check before every push
```

`make demo` starts the same setup with made-up demo data, see [Demo instance](demo.md).

## Test in the container

```bash
make container        # build the production image from the working tree and start it with PostgreSQL
                      # -> http://localhost:8090
make container-logs   # follow the log
make container-down   # stop (data stays)
scripts/local-container.sh reset   # stop and delete the local data
```

This is the same image and the same Compose file as in production (profile `prod`, migrations on start).
Settings and secrets live in `deploy/.env.local` (created on the first start, not committed). After code changes,
run `make container` again.

## Checks

| Command | What |
|---|---|
| `make check` | everything, like CI |
| `make check-fast` | fast, without database and frontend (runs before every push) |
| `make test MODULES=body` | only the tests of one module (plus the architecture tests) |
| `make contracts` | regenerate OpenAPI, tool schemas and frontend types (after API or tool changes) |
| `make diagrams` | regenerate the architecture pages in `docs/architecture/generated/` |
| `make screenshots` | regenerate the README images in `docs/images/` |

Database tests use `HALEWISE_TEST_DATABASE_URL` if it is set, otherwise the dev database from `make db-start`.

Structure and rules: [Architecture](architecture/index.md).

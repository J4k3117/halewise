<!-- SPDX-License-Identifier: AGPL-3.0-only -->

# Demo instance

A demo instance shows Halewise with six months of believable but **entirely made-up** data, for screenshots and
for trying the app without entering any data first. No real people, no personal data: foods, exercises and
texts are invented, and the progress photos are drawn silhouettes.

## What the demo contains

| Area | Data |
|---|---|
| Weight | About 6 months of morning weigh-ins: trend from 92 to 84 kg (faster at first), daily water swings, missed days, a holiday week, a few outliers; scale body fat that is noisy and slowly falls |
| Nutrition | Custom foods (English or German names) with plausible macros, a daily budget (lowered once half-way), about 85 % of days logged with breakfast, lunch, dinner and snacks, the protein goal reached on about three of four logged days, four saved meals |
| Training | Plan "Upper / Lower" with four routines of built-in exercises, 3-4 workouts a week, double progression (so statistics and records have something to show) |
| Photos | Front and side photos every 1-2 weeks as neutral silhouettes that get leaner over time, plus photo assessments by the coach |
| Coach | Weekly reviews for the last six weeks (texts built from the real week numbers) |
| Settings | Language English (German with `--language de`) |

The data is **deterministic**: the same seed, number of days and day give the same data. Dates are relative to
today, so the newest entries are always from today or yesterday.

## Start a demo locally

```bash
make sync     # once
make demo     # dev database "halewise_demo", seeds it on the first start, backend :8000 + frontend :5173
```

Open http://localhost:5173. The demo uses the `demo` profile: no external services, the coach answers with the
built-in fake model. Photos are stored in `data/demo/`.

Start over with fresh data: `make demo-reset`, then `make demo` again.

## Demo with Docker Compose

The demo needs a separate installation so that it never touches real data: its own directory (for example a second
clone of the repository) with its own `deploy/.env`, its own `HALEWISE_INSTANCE` and its own port. `backup.sh` in
that directory only works on the demo installation.

```bash
git clone <repository-url> halewise-demo
cd halewise-demo/deploy
cp .env.example .env     # set POSTGRES_PASSWORD; HALEWISE_INSTANCE=halewise-demo; HALEWISE_PROFILE=demo; HALEWISE_HTTP_PORT=8001
docker compose up -d --build
docker compose exec app halewise demo-seed
```

## Screenshots and diagrams for the README

```bash
make screenshots                                  # all images
scripts/screenshots.sh --only home,coach          # a subset (names: see scripts/screenshots.py)
scripts/screenshots.sh --no-app                   # only the diagrams and the silhouette pair
```

`make screenshots` creates a throw-away database (`halewise_screens`) on the dev server, seeds it, starts the
backend (profile `demo`) on port 8010 and the frontend on port 5180, captures the app with Playwright in English and
the light colour scheme (desktop 1440×900, phone 390×844) and drops the database again. The overview diagrams are plain
HTML pages in `docs/diagrams/`; the same run renders them to PNG. Everything lands in `docs/images/`.
Playwright and Pillow come in through `uv run --with`; they are not project dependencies.

## The seed command

```text
halewise demo-seed [--days N] [--seed S] [--if-empty]
```

| Option | Meaning |
|---|---|
| `--days N` | days of history up to today (7-730, default 182; with more than 182 days the time before the cut is flat) |
| `--seed S` | random seed (default 141) |
| `--if-empty` | do nothing if the database already holds data (exit code 0) |
| `--language en\|de` | language of the app and of all demo texts: food, meal and routine names, notes, assessments, reviews (default `en`) |

The command uses the normal settings (`HALEWISE_DATABASE_URL`, `HALEWISE_DATA_DIR`, `HALEWISE_TIMEZONE`, or
`--config`). It creates the tables if needed and refuses to run on a database that already holds weights, diary
entries, plans, workouts, saved meals or photos, so it needs a fresh database. Seeding six months takes a few seconds.

How it works (`backend/src/halewise/devtools/demo/`):

- `plan.py` plans every day without a database (fixed random seed).
- `seed.py` writes the plan only through the modules' service ports, with a clock that is moved to the time of
  each entry and a scripted model for the photo assessments and weekly reviews (`texts.py`, English and German
  via `halewise.core.i18n`).
- `silhouette.py` draws the progress photos: a parametric body outline rendered as SVG or, with a small
  pure-Python rasterizer, as PNG (no extra dependencies).
- `catalog.py` holds the foods, meals and the training plan (built-in exercises by slug).

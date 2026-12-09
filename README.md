<!-- SPDX-License-Identifier: AGPL-3.0-only -->

# Halewise

**A self-hosted health companion on the way to a personal health twin.**

Halewise collects the health data of one person in one place and lets an AI model work with it. The goal is a
health twin: a model of that person's health over time, covering fitness, nutrition, sleep, lab values and
complaints, that can point out trends and make suggestions.

The current version covers training, nutrition and body weight. An AI coach reads all sections and logs weights,
meals and workouts, builds plans and routines and sets the budget through the chat. It uses a local model (Ollama
or any other OpenAI-compatible server) or a hosted API. The app runs with Docker Compose on a home server.

Data is stored on that server and leaves it only for the services that need it: a hosted AI API if one is
configured (chat, the coach's context with training, nutrition and weight data, photos), food lookups at Open Food
Facts and USDA (search terms and barcodes), and the optional Withings sync, which only downloads weights from the
user's own Withings account.

![Home page of Halewise with today's routine, kcal and protein left, weight trend and weekly consistency](docs/images/home-desktop.png)

<sub>All screenshots show the built-in demo with made-up data, except the two phone screenshots under
[Phone access](#phone-access).</sub>

## Contents

- [The idea](#the-idea)
- [Features](#features)
- [Examples](#examples)
- [Getting started](#getting-started)
- [Architecture](#architecture)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [License](#license)
- [Security](#security)
- [Disclaimer](#disclaimer)

## The idea

Health data is usually spread over many places: a fitness app, a food tracker, a smart scale, a wearable, paper
test results and reports from the doctor. Each one sees a small part. Halewise brings these parts together on a
server the user controls, so that one AI model can look at all of them at once.

The project grows in steps (see the [roadmap](#roadmap)):

1. Today: training, nutrition, body weight and progress photos, with an AI coach.
2. Next: data from wearables, such as steps, heart rate, HRV and sleep.
3. Then: medical records that the user uploads, such as lab results, medical reports and letters, plus a diary
   for symptoms and wellbeing.
4. Goal: a health twin that uses all of this data and gives suggestions with their reasons.

Sport is the starting point because training and nutrition produce data every day. The long-term scope is general
health, not only sport.

## Features

The features below exist today.

![Overview of the sections and features](docs/images/diagram-features.png)

The app is mobile first: a web app that runs in the phone's browser and, added to the home screen, starts full
screen like an installed app, with no app store needed. The UI is available in English and German.

### Home

The home page answers "What's next?" with a few cards:

- Up today: the next routine of the active plan, started or continued with one tap.
- kcal and protein left for today, with a quick food entry and the barcode scanner. The quick entry sends a text
  such as "200 g skyr" to the coach. Without the coach module, the card links to the food diary instead.
- Weight trend of the last weeks at a glance.
- Consistency this week: workouts done against the plan, days with food logged, days on which the protein goal
  was reached, and muscle groups below or above their weekly volume target.
- Coach summary: the latest weekly review, the latest photo assessment and a reminder when progress photos are
  due.

### Statistics

Four tabs, each with the ranges 4 weeks, 12 weeks, 6 months, 1 year and all data:

- Training: workouts per week, tonnage, the share of planned muscle groups within their target range ("plan
  adherence"), sets per muscle group and week, and the history of each exercise with estimated 1RM and records.
- Nutrition: kcal against the budget per day and week, protein rate, logged days, macros and micronutrients,
  top foods.
- Body: trend weight, rate per week, scale body fat, the body fat range from the photo assessments and a photo
  timeline.
- Relations: intake against maintenance. Halewise estimates the real energy need from the weight trend and the
  logged intake.

### Training

Training is organised as plans → routines → exercises. Each exercise in a routine has target sets, a
repetition range and a weight step for progression. A built-in exercise library (English and German names,
muscle groups, equipment) covers the common lifts; custom exercises can be added.

![Training plan with four routines and the weekly sets per muscle group](docs/images/training-plan-desktop.png)

- Workout view made for the gym: large buttons for weight and reps, warm-up sets, the result of the last
  session next to each exercise, and the suggested next weight, applied with one tap. The screen stays on during
  a workout where the browser supports it (Wake Lock).
- Progression: double progression. When all sets reach the top of the rep range, the app suggests the next
  weight.
- Volume: sets per muscle group and week, compared with a lower and upper limit, both for the week so far and
  for the plan.
- History of all workouts.

<p>
  <img src="docs/images/workout-phone.png" alt="Workout view on a phone with warm-up and working sets" width="260">
</p>

### Nutrition

- Food diary by meal (breakfast, lunch, dinner, snacks) with a daily budget for kcal, protein, carbs and fat.
- Macros and micronutrients per day (vitamins and minerals where the food data has them).
- Food search in custom foods, Open Food Facts and USDA FoodData Central.
- Barcode scanner: phone camera, typed number or a photo of the barcode. Products are looked up in Open Food Facts
  and USDA.
- Saved meals for recurring combinations, and "copy yesterday".
- Meal photo estimate: the AI model splits a photo into components with estimated amounts. Each item can be
  replaced by a food from the database, resized or removed before saving.

![Food diary of one day with the macro bars](docs/images/nutrition-day-desktop.png)

![Meal photo estimate with adjustable components](docs/images/meal-photo-review-desktop.png)

### Weight

- Trend weight: a smoothed line through the daily weigh-ins, so water swings and single outliers do not hide
  the actual direction. The page shows the change per week and over the selected range.
- Scale body fat: shown as a rough signal. Bioimpedance values jump from day to day; only the trend over weeks
  counts.
- Import of weights from a CSV file, and automatic sync from a Withings scale.
- Progress photos (front, side, back): a live camera with the last photo as a half-transparent guide, a
  self-timer, a reminder when photos are due, a timeline and a before/after slider. In the demo the photos are
  drawn silhouettes (front and side only).
- AI assessment of the photos: a rough body fat range, a comparison with an earlier round and a recommendation
  (keep cutting, maintain, build, recomp). It is labelled as a rough estimate.

<p>
  <img src="docs/images/weight-trend-phone.png" alt="Weight page on a phone with trend weight and daily weigh-ins" width="260">
</p>

![Progress photos as silhouettes with the AI assessment](docs/images/progress-photos-desktop.png)

### Settings

- Language: English or German, stored on the server and used on all devices.
- Colour scheme: Halewise bronze (dark, default), Night blue, Light. It is saved per device.
- AI models: endpoints for Ollama, vLLM, LM Studio, hosted APIs or Whisper, a connection test, and roles
  (coach, quick tasks, voice input).
- Connections: the Withings scale.

![Settings with language, colour scheme and AI model roles](docs/images/settings-desktop.png)

### AI coach

The coach button sits on every page and opens a chat.

- Chat with tools: the coach logs weights, meals and sets, builds plans and routines, sets the budget, creates
  custom exercises, foods and saved meals, and reads statistics through the same services the pages use. Each
  change appears as a card with an Open button. New and changed entries can be undone; deletions, such as
  removing a plan, cannot.
- Voice input through a self-hosted Whisper server (optional Compose profile).
- Photos: the meal photo and progress photo features on the Nutrition and Weight pages send photos to the
  configured model (role "Coach") for an estimate. The chat has no attach button.
- Weekly review: once a week (by default on Sunday evening) the coach sums up training, nutrition and the
  weight trend, with three points for the next week. A review can also be written on demand. Day and time are
  set in the coach panel.
- Earlier chats stay available.

The coach cannot browse the web. Its only tools are those of the modules; the food search among them queries Open
Food Facts and USDA. The demo and the tests use a rule-based fake model, so no model is needed to try the app.

![Coach chat with action cards for a logged weight and a logged food](docs/images/coach-chat-desktop.png)

![How the AI coach works](docs/images/diagram-coach.png)

## Examples

The demo holds six months of made-up data: a cut from 92 to about 84 kg with four workouts a week.

### Weight trend

The dots are daily weigh-ins, the line is the trend weight. Daily water swings barely move the trend.

![Weight trend over 90 days](docs/images/weight-trend-desktop.png)

### kcal tracking

Intake per day against the budget (dashed line), weekly averages, and the share of days on which the protein goal
was reached. Days without entries are not counted.

![Nutrition statistics with kcal against budget](docs/images/statistics-nutrition-desktop.png)

### Maintenance estimate

From the logged intake and the change of the trend weight, Halewise estimates the real maintenance calories per
week and over the whole range.

![Relations tab with intake, maintenance and weight trend](docs/images/statistics-relations-desktop.png)

### Training statistics

Workouts and tonnage per week. The dip in the middle is a holiday week.

![Training statistics with workouts and tonnage per week](docs/images/statistics-training-desktop.png)

## Getting started

### Requirements

- A Linux server (or any machine) with Docker and Docker Compose 2.24 or newer. The build uses BuildKit, the
  default in current Docker versions. Windows and macOS use Docker Desktop; on Windows, WSL 2 with Docker Engine
  works as well.
- Optional, for the AI coach: a machine that can run a language model with Ollama (see
  [local models](docs/local-models.md) for memory and GPU hints), or access to a hosted OpenAI-compatible API.

### Quick start with Docker Compose

```bash
git clone https://github.com/J4k3117/halewise.git halewise
cd halewise/deploy
cp .env.example .env
```

`HALEWISE_SECRET_KEY` encrypts stored API keys and Withings tokens, and the app does not start without it. A key
can be generated with:

```bash
python3 -c "import base64, os; print(base64.urlsafe_b64encode(os.urandom(32)).decode())"
```

Without Python, OpenSSL gives the same kind of key:

```bash
openssl rand -base64 32 | tr '+/' '-_'
```

Required values in `deploy/.env`:

```bash
POSTGRES_PASSWORD=<a long random password>
HALEWISE_SECRET_KEY=<the generated key>
```

The database password is used inside the database URL, so it should contain letters and digits only, for example
from `openssl rand -hex 32`.

`HALEWISE_ALLOWED_HOSTS` is needed as soon as the app is opened under another host name, for example behind a
reverse proxy, by IP address or by a VPN name:

```bash
HALEWISE_ALLOWED_HOSTS=halewise.example.org   # host names the app is opened with
```

Start:

```bash
docker compose up -d --build
```

The first start builds the image with backend and frontend and takes several minutes; later starts reuse the build.
The app then runs on `http://127.0.0.1:8000` and applies its database migrations on start. It listens on
localhost only. For access from a phone or other devices, see [Phone access](#phone-access).

### Optional profiles: Ollama and Whisper

Compose profiles add a local model server and speech recognition. In `deploy/.env`:

```bash
COMPOSE_PROFILES=ollama,whisper
HALEWISE_MODULES__LLM__OPENAI_BASE_URL=http://ollama:11434/v1
HALEWISE_MODULES__LLM__OPENAI_MODEL=qwen3:14b
HALEWISE_MODULES__LLM__WHISPER_BASE_URL=http://whisper:8000/v1
```

After `docker compose up -d`, the model is pulled once:

```bash
docker compose exec ollama ollama pull qwen3:14b
```

The Whisper model downloads by itself on the first start. Ollama on another machine, GPU setup and model
recommendations: [docs/local-models.md](docs/local-models.md). The coach chat needs a model with tool calling;
meal photos and progress-photo assessments need a model with vision. Endpoints and roles can also be managed in
the app under **Settings → AI models**.

Ollama can also run outside Docker: directly on the same machine, for example to use its GPU without the NVIDIA
Container Toolkit, or on another machine reached through an SSH tunnel. In both cases the base URL is
`http://host.docker.internal:11434/v1` and no profile is needed. Setup:
[Ollama on the same machine](docs/local-models.md#ollama-on-the-same-machine) and
[SSH tunnel](docs/local-models.md#ollama-on-another-machine-through-an-ssh-tunnel).

### Phone access

Halewise is a web app: the phone opens it in the browser, and **Add to Home Screen** makes it start like an
installed app. It works the same whether Halewise runs on the PC, as above, or on a home server such as a VM on
Proxmox, and wherever the model runs (same machine or SSH tunnel). There are two ways to reach it:

- **A) Tailscale** ([tailscale.com](https://tailscale.com), a VPN service with a free plan):
  `tailscale serve --bg 8000` on the server gives an address like `https://halewise.tail1234.ts.net`. The phone
  reaches it on any Wi-Fi and on mobile data, with HTTPS and no port opened in the router; the traffic is
  end-to-end encrypted.
- **B) Local network**, without extra software: `HALEWISE_BIND=0.0.0.0` in `deploy/.env`, then
  `http://192.168.1.50:8000` (the server's address) in the home Wi-Fi. Plain HTTP, so the live barcode camera,
  voice input and the app installation on Android do not work there.

For both, the address goes into `HALEWISE_ALLOWED_HOSTS`, and an access token (`HALEWISE_ACCESS_TOKEN`) keeps other
devices out. A homelab with its own domain can use a reverse proxy instead. Step by step, with a check and
troubleshooting: [docs/operations.md](docs/operations.md#phone-access).

<p>
  <img src="docs/images/phone-access-home.png" alt="Home page of Halewise in a phone browser, opened over HTTPS through Tailscale" width="260">
  <img src="docs/images/phone-access-coach.png" alt="Coach chat on a phone logging 50 g oatmeal for breakfast, opened through Tailscale" width="260">
</p>

<sub>Taken on a phone through Tailscale (way A), with a fresh installation and the local model `qwen4:35b-a3b`.</sub>

### Configuration

Settings come from environment variables in `deploy/.env` (Docker) or from a `halewise.toml` file. Every key in
[`halewise.example.toml`](halewise.example.toml) also works as an environment variable: `HALEWISE_<KEY>`, nested
with `__`, for example `HALEWISE_MODULES__LLM__OPENAI_MODEL`. In Docker, the database URL and the data directory
are set by the Compose file. Settings made in the app (budgets, AI endpoints, language) live in the database.

| Variable | Purpose |
|---|---|
| `POSTGRES_PASSWORD` | database password, letters and digits only (required) |
| `HALEWISE_SECRET_KEY` | encrypts stored API keys and Withings tokens (required) |
| `HALEWISE_ALLOWED_HOSTS` | host names of the app, needed for any host name other than localhost |
| `HALEWISE_ACCESS_TOKEN` | optional shared access token for the whole app |
| `HALEWISE_HTTP_PORT`, `HALEWISE_BIND` | port and address (default `127.0.0.1:8000`) |
| `HALEWISE_INSTANCE` | Compose project name; each installation on one host needs its own directory with its own `.env` |
| `TZ` | time zone |

### Food databases

The barcode scanner and the food search use Open Food Facts; no account or key is needed. The search also
queries USDA FoodData Central. Without a key it uses the shared, heavily rate-limited `DEMO_KEY`; a free key
from [fdc.nal.usda.gov](https://fdc.nal.usda.gov/api-key-signup) goes into `HALEWISE_MODULES__FOODS__USDA_API_KEY`.
Found products are cached locally.

Food data from Open Food Facts is available under the [Open Database License](https://opendatacommons.org/licenses/odbl/1-0/) (© Open Food Facts contributors, [openfoodfacts.org](https://world.openfoodfacts.org)). USDA FoodData Central data is in the public domain.

### Withings scale (optional)

Halewise can fetch weights from the Withings cloud every few hours. It needs a free developer app at
developer.withings.com with the callback URL `https://<host>/api/integrations/withings/callback`. The app's client
ID, its secret and the same callback URL go into `.env` (the callback URL as
`HALEWISE_MODULES__INTEGRATIONS__WITHINGS_REDIRECT_URI`). Then one click on **Settings → Connections → Connect
Withings** links the scale. Step by step: [docs/operations.md](docs/operations.md#withings-scale).

### Backup and update

`deploy/backup.sh` writes the database and the data directory (including photos) into one archive and can restore
it:

```bash
./backup.sh                        # backup to ./backups, keeps the last 14
./backup.sh --with-env             # the same, plus .env with HALEWISE_SECRET_KEY
./backup.sh restore <file> --yes   # restore
```

`.env` with `HALEWISE_SECRET_KEY` is only included with `./backup.sh --with-env`. Without the key, stored API keys
and Withings tokens cannot be decrypted after a restore.

Update:

```bash
git pull
cd deploy && ./backup.sh && docker compose up -d --build
```

Details: [docs/operations.md](docs/operations.md).

### Demo instance

The demo fills a fresh database with six months of made-up data and uses a fake AI model, so nothing leaves the
machine. For development: `make sync && make demo`, then http://localhost:5173. With Docker Compose, the demo is
a second installation in its own directory (for example a second clone of the repository) with its own `.env`:
`HALEWISE_INSTANCE=halewise-demo`, `HALEWISE_PROFILE=demo`, `HALEWISE_HTTP_PORT=8001`. There,
`docker compose exec app halewise demo-seed` fills it, and `backup.sh` only works on that installation. See
[docs/demo.md](docs/demo.md).

## Architecture

![Halewise architecture: six layers of modules](docs/images/diagram-architecture.png)

Halewise is a modular monolith: one FastAPI backend, one React frontend, one PostgreSQL database. Each module
(training, nutrition, body, coach and so on) owns its tables, its API and its coach tools, and modules only depend
on the public ports of lower layers. Tests and CI check these rules. More in
[docs/architecture](docs/architecture/index.md), and the development setup in
[CONTRIBUTING.md](CONTRIBUTING.md) and [docs/development.md](docs/development.md).

## Roadmap

![Roadmap to a health twin](docs/images/diagram-roadmap.png)

Today: see [Features](#features).

The steps below have no dates, and their order may change.

### Next: wearables

- Data from wearables and other devices, independent of the vendor: steps, heart rate, resting heart rate, heart
  rate variability (HRV), sleep, blood oxygen, blood pressure.
- Daily readiness from sleep, HRV and resting heart rate, so the coach can plan training around recovery.
- Cardio activities: running, cycling, swimming.

### Then: medical records

- Upload of the user's own medical documents as PDFs, photos or exports from an electronic health record (FHIR).
  The configured language model extracts structured data. With a hosted API, the documents leave the server.
  Halewise does not connect to health record systems. Uploaded records supplement the data tracked in the app.
- Lab values over time, medical reports and letters, diagnoses, medications and vaccinations.
- A diary for symptoms and wellbeing: complaints, pain, energy, mood, stress.
- One timeline with all records and tracked data.

### Goal: health twin

- One record of the complete health history, stored on the user's server: fitness, body, nutrition, sleep, lab
  values, diagnoses and complaints.
- Suggestions that take all data into account, each with its reasons. An example is a training plan adjusted to
  current complaints.
- Trends worth raising with a doctor, such as a lab value that drifts over several years or sleep that gets worse.
- "What if" scenarios for planned changes in training or nutrition, such as the expected effect of a lower calorie
  budget on the weight trend, and a summary to prepare a doctor's visit.
- The twin gives insights and suggestions, not diagnoses.

Wearable and device integrations, parsers for medical documents and translations into more languages are good
places to start contributing.

## Contributing

Issues and pull requests are welcome. Setup, make targets, architecture rules, tests and the pull request flow
are described in [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Copyright (c) 2026 Jakob Folz, Robert Aufschläger

Halewise is licensed under the [GNU Affero General Public License v3.0 only](LICENSE) (AGPL-3.0-only). Running a
modified version as a network service requires offering its source code to the users of that service.

The code was written with the help of AI coding assistants. All changes were reviewed and tested before they
were merged.

## Security

Vulnerabilities should be reported privately through GitHub security advisories, not in public issues. See
[SECURITY.md](SECURITY.md).

## Disclaimer

Halewise is not a medical device. It is meant for personal record keeping, training and nutrition, not for
diagnosing, treating or preventing disease, and it does not give medical advice. Body fat values, photo
assessments, maintenance estimates and coach answers are rough estimates based on consumer devices, simple
calculations and language models, and they can be wrong. The same applies to the planned features: insights from
lab values, medical documents or symptoms are suggestions, not diagnoses. Medications and treatments should not be
changed based on the app. Health decisions belong with a doctor or another qualified professional.

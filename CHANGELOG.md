<!-- SPDX-License-Identifier: AGPL-3.0-only -->

# Changelog

All notable changes to Halewise. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and
versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased] - 0.1.0

First public release. Halewise is a self-hosted fitness app for one person: training, nutrition and weight in one
place, with an AI coach that can work in every section.

### Added

- **Training:** plans with routines and exercises, a built-in exercise library (English and German names) plus
  custom exercises, a mobile-first workout view with warm-up sets and the last session's result, double
  progression, weekly sets per muscle group against a target band, and a workout history.
- **Nutrition:** food diary by meal with a daily budget for kcal and macros, micronutrients, food search in custom
  foods, Open Food Facts and USDA FoodData Central, a barcode scanner, saved meals, "copy yesterday", estimated
  ingredients, and meal photo estimates by a vision model.
- **Weight:** smoothed trend weight, scale body fat trend, CSV import, Withings sync, progress photos with a
  before/after slider, and an AI assessment of the photos.
- **Statistics:** training, nutrition, body and relations (intake against weight change, actual maintenance
  calories) over a selectable range.
- **Home page:** today's routine, kcal and protein left, trend weight, consistency of the week and the coach's
  latest summary.
- **AI coach:** chat on every page with tools for all sections; each change shows up as a card with Undo. Voice
  input through a self-hosted Whisper server and a weekly review. Works with any OpenAI-compatible endpoint
  (Ollama, vLLM, LM Studio or a hosted API) with roles per task.
- **Settings:** English or German UI, colour schemes, AI model endpoints with a connection test, connections.
- **Operations:** Docker image and Docker Compose setup with PostgreSQL, backup and restore script, health check
  and smoke test, demo data (`make demo`) with a rule-based fake model, so no model is needed to try the app.
- **Development:** modular monolith with enforced layer rules, generated OpenAPI and tool contracts per module,
  CI with backend and frontend checks and a secret scan.
- Guide to local models with Ollama on the same machine outside Docker, Ollama on another machine through an SSH
  tunnel, GPU notes for WSL 2, measured response times and troubleshooting (`docs/local-models.md`). The app
  container reaches the Docker host as `host.docker.internal`.
- Guide to phone access (`docs/operations.md`) for Halewise on a PC or in a Proxmox VM: Tailscale with HTTPS, the
  local network without extra software, or an own domain with a reverse proxy (Caddy and nginx examples); access
  token, a check with the smoke test, Add to Home Screen and troubleshooting. `.env.example` lists the settings.
- The connection test waits as long as a model request (default 180 s) and explains a timeout. Without a model,
  the coach status points to Settings → AI models.

<!-- SPDX-License-Identifier: AGPL-3.0-only -->

# Security policy

## Supported versions

Security fixes go into the latest release and the `main` branch. Older releases do not get fixes.

## Reporting a vulnerability

Please report vulnerabilities **privately**, not in public issues, pull requests or discussions.

1. Open the repository on GitHub and go to **Security → Advisories → Report a vulnerability**
   (GitHub's private vulnerability reporting).
2. Describe the problem, the affected version or commit, and the steps to reproduce it. A proof of concept helps.

The report is only visible to the maintainers. Expect a first reply within a week. Once a fix is ready, it is
released and the advisory is published, with credit to the reporter unless anonymity is requested.

## Scope

Halewise is a self-hosted app for a single person. It is meant to run behind a reverse proxy with HTTPS or inside
a VPN, not openly on the internet (see [docs/operations.md](docs/operations.md)). Relevant reports include, for
example, ways to read or change data without access, injection, unsafe handling of uploaded images, or leaking
stored API keys. Problems that only occur when the app is exposed without protection against this advice are
still welcome, but get lower priority.

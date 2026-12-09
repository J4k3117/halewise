<!-- SPDX-License-Identifier: AGPL-3.0-only -->

# Local models

Halewise talks to language models through any **OpenAI-compatible** server (`/v1/chat/completions`): Ollama,
vLLM, LM Studio, llama.cpp's `llama-server`, or a hosted API with its own key. A self-hosted model keeps
chat messages, the coach's context and photos at home. This page shows how to set one up and which models work well.

## Quick start with the bundled Ollama

In `deploy/.env`:

```bash
COMPOSE_PROFILES=ollama
HALEWISE_MODULES__LLM__OPENAI_BASE_URL=http://ollama:11434/v1
HALEWISE_MODULES__LLM__OPENAI_MODEL=qwen3:14b
```

Then start everything and fetch the model once (several GB, takes a while):

```bash
docker compose up -d
docker compose exec ollama ollama pull qwen3:14b
docker compose exec ollama ollama list        # what is installed
```

Open **Settings → AI models** in the app: the role "Coach" should say "Ready · openai_compatible:qwen3:14b".
Models stay in the `ollama` volume and survive updates. The Ollama service has no published port; only the app
reaches it on the internal Compose network.

Useful settings in `.env`:

| Variable | Default | Meaning |
|---|---|---|
| `HALEWISE_OLLAMA_CONTEXT_LENGTH` | `16384` | Context window in tokens. The coach's instructions and tools need well above Ollama's small default; more context needs more memory. |
| `HALEWISE_OLLAMA_KEEP_ALIVE` | `30m` | How long a model stays loaded after the last request. The first answer after that is slow (loading). |

With speech recognition as well: `COMPOSE_PROFILES=ollama,whisper` (see `docs/operations.md`).

### GPU

Ollama runs on the CPU by default. With an NVIDIA card, install the NVIDIA Container Toolkit on the host and
uncomment the `deploy:` block of the `ollama` service in `deploy/docker-compose.yml`. Without the toolkit the
container sees no GPU. For AMD cards use the image tag with the `-rocm` suffix and pass `/dev/kfd` and `/dev/dri`
into the container (see the Ollama docs).

On Windows with WSL 2, the GPU reaches Linux through the Windows NVIDIA driver. An old driver means CPU only, both
for the container and for an Ollama installed directly in WSL; a current driver from nvidia.com fixes that.
`nvidia-smi` inside WSL shows whether the GPU is visible.

## Ollama on the same machine

An Ollama installed directly on the Docker host (outside Docker) can use the GPU without the NVIDIA Container
Toolkit. Inside the app container, `localhost` is the container itself, not the host. The Compose file therefore
maps `host.docker.internal` to the host, and the base URL is:

```bash
HALEWISE_MODULES__LLM__OPENAI_BASE_URL=http://host.docker.internal:11434/v1
HALEWISE_MODULES__LLM__OPENAI_MODEL=qwen3:14b
```

No `ollama` profile is needed. Docker Desktop on Windows or macOS needs nothing else: the default Ollama on port
11434 is reachable.

Linux and WSL 2 with Docker Engine need one more setting. Ollama listens on `127.0.0.1` by default, which
containers cannot reach. It has to listen on the Docker bridge address instead (usually `172.17.0.1`, see
`ip -4 addr show docker0`). This address is reachable for containers on this machine but not from the local
network. For the systemd service of the Ollama installer:

```bash
sudo systemctl edit ollama
```

```ini
[Unit]
After=docker.service

[Service]
Environment="OLLAMA_HOST=172.17.0.1:11434"
```

```bash
sudo systemctl restart ollama
OLLAMA_HOST=172.17.0.1:11434 ollama list    # the CLI needs the same address
```

The bridge address only exists while Docker runs, hence `After=docker.service`.

## Ollama (or another server) on a different machine

A desktop with a GPU or a Mac often runs models much faster than the home server. Install Ollama there, let it
listen on the network (`OLLAMA_HOST=0.0.0.0:11434`) and point Halewise at it, without the `ollama` profile:

```bash
HALEWISE_MODULES__LLM__OPENAI_BASE_URL=http://192.168.1.20:11434/v1
HALEWISE_MODULES__LLM__OPENAI_MODEL=qwen3:14b
```

Ollama has no login. Only expose it in a trusted network (or behind a VPN), never to the internet.

## Ollama on another machine through an SSH tunnel

When Ollama on the other machine only listens on `127.0.0.1` (for example in a container with a port bound to
localhost), or should not be open to the network at all, an SSH tunnel brings it to the Docker host. On the
Docker host (Linux or WSL 2 with Docker Engine):

```bash
ssh -N -L 172.17.0.1:11434:127.0.0.1:11434 user@gpu-host
```

The tunnel listens on the Docker bridge address, so the app reaches it under the same base URL as a local Ollama:
`http://host.docker.internal:11434/v1`. With Docker Desktop the tunnel can stay on localhost:
`ssh -N -L 11434:127.0.0.1:11434 user@gpu-host`.

The tunnel ends with the SSH session. To keep it running, `autossh` restarts it after a dropped connection:

```bash
autossh -M 0 -N -o ServerAliveInterval=30 -o ServerAliveCountMax=3 -o ExitOnForwardFailure=yes \
  -L 172.17.0.1:11434:127.0.0.1:11434 user@gpu-host
```

Alternatively a systemd user unit, e.g. `~/.config/systemd/user/ollama-tunnel.service` (needs an SSH key without a
password prompt):

```ini
[Unit]
Description=SSH tunnel to Ollama
After=network-online.target

[Service]
ExecStart=/usr/bin/ssh -N -o ServerAliveInterval=30 -o ExitOnForwardFailure=yes -L 172.17.0.1:11434:127.0.0.1:11434 user@gpu-host
Restart=always
RestartSec=10

[Install]
WantedBy=default.target
```

```bash
systemctl --user enable --now ollama-tunnel
loginctl enable-linger "$USER"    # keeps it running without a login session
```

Other servers: vLLM (`http://<host>:8000/v1`; start it with `--enable-auto-tool-choice` and the
`--tool-call-parser` that fits the model, otherwise tool calls arrive as plain text), LM Studio
(`http://<host>:1234/v1`), llama.cpp `llama-server --jinja` (`http://<host>:8080/v1`). A hosted API needs
`HALEWISE_MODULES__LLM__OPENAI_API_KEY` as well; chat messages, the coach's context (training, nutrition and weight
data) and photos then leave the home network.

## Settings → AI models

Instead of `.env`, models can also be managed in the app. Settings there win over `.env`.

- **Endpoints**: kind (OpenAI-compatible, Whisper for speech recognition, or the demo), name, base URL, model and an
  optional API key. A stored key is encrypted with `HALEWISE_SECRET_KEY` and never shown again ("API key: set").
- **Test connection** sends a one-word prompt (or half a second of silence to Whisper) and shows the answer time
  or the server's error, e.g. `model "qwen3:14b" not found, try pulling it first`. It waits as long as a normal
  request (`HALEWISE_MODULES__LLM__OPENAI_TIMEOUT_S`, default 180 s); `HALEWISE_MODULES__LLM__TEST_TIMEOUT_S`
  sets a different limit for the test only.
- **Roles**:
    - **Coach**: the chat with tools, the meal photo estimate and the progress-photo assessment.
    - **Quick tasks** (`fast`): short helper calls; without its own endpoint it uses the coach's model.
    - **Voice input** (`transcribe`): speech to text; needs a Whisper endpoint.

  "Default" means the model from `.env` / `halewise.toml`. Each role shows whether it is ready right now.

## Which model?

Halewise needs two abilities, depending on the feature:

- **Tool calling** (coach chat): the model must answer with structured function calls to log weights, meals and
  workouts. Small or old models often call tools with broken arguments; Halewise then tells the model what was
  wrong so it can try again, but a good tool-calling model saves the detours.
- **Image understanding / vision** (meal photo, progress-photo assessment): the model must accept images. A
  text-only model on the role "Coach" works for the chat, but these two features then fail.
- **Speech** (voice input): a separate Whisper server, not the chat model (see `docs/operations.md`).

On ollama.com each model page shows the tags **tools** and **vision**. Good starting points (Ollama names, Q4
quantization):

| Model | Tools | Vision | Memory (approx.) | Notes |
|---|---|---|---|---|
| `qwen3:8b` | yes | no | 6-8 GB | Good tool calls for its size; fine on CPU with patience. |
| `qwen3:14b` | yes | no | 10-12 GB | Recommended default for the coach. |
| `qwen3:30b-a3b` | yes | no | 20-24 GB | Mixture of experts: large model quality, fast even on CPU if RAM allows. |
| `gpt-oss:20b` | yes | no | 14-16 GB | Strong tool calling and reasoning. |
| `qwen3-vl:8b` | yes | yes | 8-10 GB | One model for chat and photos on modest hardware. |
| `mistral-small3.2:24b` | yes | yes | 16-20 GB | Tools and vision in one model; good German. |
| `gemma3:12b` | no (in Ollama) | yes | 10-12 GB | Good at images, weaker at tool calls. |

Thinking models (Qwen3, gpt-oss) reason before they answer; Halewise hides the reasoning and shows only the answer.

Model names and versions change quickly; if one is missing, pick the current successor with the same tags.

## Hardware hints

- **Memory** is what counts: a Q4-quantized model needs roughly 0.6-0.7 GB per billion parameters, plus 1-3 GB
  for the context window. The model must fit into the GPU's VRAM to be fast; otherwise it runs (slowly) in RAM.
- **CPU only**: 7-8B models answer at a few words per second on a recent desktop CPU; 14B is noticeably slower.
  Give the container enough RAM and cores. Mixture-of-experts models (`qwen3:30b-a3b`) are a good CPU choice with
  32 GB RAM.
- **GPU**: 8 GB VRAM fits 7-8B models, 12-16 GB fits 14B, 24 GB fits 24-32B. Apple Silicon Macs share memory and
  run Ollama natively well; point Halewise at the Mac over the network.
- **First answer** after a pause is slow because the model loads (seconds on a GPU, up to a minute on a CPU).
  `HALEWISE_OLLAMA_KEEP_ALIVE` keeps it loaded longer, at the cost of memory.
- **Timeouts**: slow hardware may need more than the default 180 s per request:
  `HALEWISE_MODULES__LLM__OPENAI_TIMEOUT_S=300`. The connection test uses the same limit.

## Measured examples

Response times from one test run with the setup from the README, measured in the app. They give an idea of the
range, not a benchmark.

"GPU box" is a desktop-class machine with a modern NVIDIA GPU in the local network, with Ollama in Docker bound to
`127.0.0.1` and reached through an SSH tunnel. "Laptop CPU" is a recent laptop running WSL 2 without GPU
acceleration.

| Setup | Model | Connection test | Chat with a tool call | Other |
|---|---|---|---|---|
| GPU box, SSH tunnel | `qwen3.5:9b` (already loaded) | 27 s | 8 s | Food search plus diary entry: 14 s. Meal photo estimate: 122 s, components correct. |
| Laptop CPU, Ollama directly in WSL | `qwen3.5:4b` | no answer within 120 s (the former limit) | 242 s | |
| Laptop CPU, bundled Ollama (set up only in `.env`) | `qwen3.5:4b` | | 221 s | Model download (`ollama pull`): 37 s. |

Thinking models (such as Qwen3 and Qwen3.5) reason before the first word of the answer. Even the connection test
then takes a while, and the meal photo estimate takes longest. Non-thinking or smaller models answer faster; a GPU
makes the biggest difference.

## Troubleshooting

- *"not reachable"*: wrong base URL or the server is not running. Inside Compose the bundled Ollama is
  `http://ollama:11434/v1`, not `localhost`.
- *`localhost` does not work*: inside the app container `localhost` is the container. An Ollama or an SSH tunnel on
  the Docker host is `http://host.docker.internal:11434/v1`; on Linux it must listen on the Docker bridge address,
  not on `127.0.0.1` (see [Ollama on the same machine](#ollama-on-the-same-machine)). A host firewall must allow
  the port from the Docker networks.
- *The connection test runs into a timeout*: typical for a CPU without GPU or a thinking model, see
  [Measured examples](#measured-examples). The chat may still work, so it is worth a try. Otherwise a GPU, a
  smaller model or a non-thinking model helps; a longer limit: `HALEWISE_MODULES__LLM__OPENAI_TIMEOUT_S`.
- *"model … not found"*: the model is not pulled yet: `docker compose exec ollama ollama pull <model>`. Ollama
  model names include the size tag (`qwen3:14b`); without one Ollama means `:latest`.
- *The coach describes a tool call instead of doing it*: the model or the server does not support tool calling
  (on vLLM: tool parser missing). Use a model with the **tools** tag.
- *Meal photo fails*: the coach's model has no vision; choose one with the **vision** tag.
- *Streaming problems behind a proxy*: Halewise streams answers (server-sent events) and falls back to normal
  requests when a server rejects streaming. To switch streaming off completely:
  `HALEWISE_MODULES__LLM__OPENAI_STREAM=false`.

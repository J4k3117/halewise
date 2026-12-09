<!-- SPDX-License-Identifier: AGPL-3.0-only -->

# Operations

Halewise runs with **Docker Compose**: one container for the app (backend and built frontend), one for
PostgreSQL. Everything needed lives in `deploy/`.

## Install

```bash
git clone https://github.com/J4k3117/halewise.git halewise
cd halewise/deploy
cp .env.example .env     # fill in the values, see below
docker compose up -d --build
```

The app then runs on `http://127.0.0.1:8000` (port: `HALEWISE_HTTP_PORT`, address: `HALEWISE_BIND`). It applies
the database migrations on start.

Important values in `deploy/.env`:

| Variable | Purpose |
|---|---|
| `POSTGRES_PASSWORD` | Database password (required) |
| `HALEWISE_SECRET_KEY` | Key for stored credentials such as API keys (required); the command to generate one is in `.env.example` |
| `HALEWISE_ALLOWED_HOSTS` | Host names the app is opened with (comma-separated) |
| `HALEWISE_ACCESS_TOKEN` | Optional: one shared access token for the whole app |
| `HALEWISE_INSTANCE` | Name of the Compose project; needed when several installations run on one machine |
| `TZ` | Time zone (default `Europe/Berlin`) |

Halewise is made for **one person**. It should not be exposed to the internet without protection: by default it
listens on `127.0.0.1` only. For access from outside, put a reverse proxy with HTTPS or a VPN in front of it; the
next section shows how.

## Phone access

Halewise is a web app. There is nothing to install from an app store: the phone opens it in the browser, and
**Add to Home Screen** turns it into an app icon that starts full screen, without the browser bar. Updates arrive
with the next update of the server. There is no offline mode: the phone needs a connection to the server.

Halewise runs either on a PC, as in the [README](../README.md#getting-started), or on a home server, for example
in a VM on Proxmox. The language model can run on the same machine or on another one, in the network or through an
SSH tunnel ([local-models.md](local-models.md)); that makes no difference for the phone. The phone only talks to
Halewise:

```text
phone ──(home Wi-Fi or Tailscale)──> Halewise :8000 ──> Ollama (same machine or SSH tunnel)
```

### Choose a way

There are two ways to reach Halewise from the phone. Both can run at the same time.

| | A) Tailscale | B) Local network |
|---|---|---|
| Works on | any Wi-Fi and mobile data | only the home Wi-Fi |
| HTTPS | yes, with a valid certificate | no, plain `http://` |
| Live barcode camera, voice input, Android app install | yes | no (a photo of the barcode or the typed number still works) |
| Extra software | Tailscale on the server and the phone, an account (free plan) | none |
| Who can open the app | only your own devices | everyone in the network, so the access token is a must |

Browsers allow the camera and the microphone only over HTTPS; the Withings connection needs `https://` as well. A
homelab with its own domain and reverse proxy can have HTTPS in the local network too: see
[way C](#way-c-own-domain-with-a-reverse-proxy).

The steps below use `192.168.1.50` for the server's address and `halewise.tail1234.ts.net` for the Tailscale
address; replace them with your own.

### 1. Where Halewise runs

**On a PC.** Nothing changes in the installation. The phone reaches Halewise only while the PC is on and Docker
runs. Tailscale (way A) also works on Windows and is the simplest choice there: with Docker Engine in WSL 2, the
port is not reachable from the network without further WSL settings, and Tailscale on Windows does not need it.

**On a home server (Proxmox).** The server is always on, so the phone always reaches Halewise:

1. Create a VM with Debian or Ubuntu, 2 CPU cores, 4 GB RAM and 20 GB disk. The running app and the database need
   well under 1 GB; the rest is for building the image. The language model usually runs elsewhere, on a PC with a
   GPU, through the network or an SSH tunnel from the VM ([local-models.md](local-models.md)). Docker also runs in
   an LXC container with `nesting=1`, but a VM avoids the known problems of Docker in LXC.
2. Give the VM a fixed address, for example with a DHCP reservation in the router (`192.168.1.50` below).
3. Install Docker and Halewise as in [Install](#install). Docker starts at boot and the containers restart by
   themselves (`restart: unless-stopped`), so Halewise comes back after a reboot of the VM or the Proxmox host.
4. Back up the VM with Proxmox backups, and Halewise itself with `./backup.sh --with-env` ([Backup](#backup)).

### 2. Access token

Both ways make Halewise reachable from other devices, so set an access token first. In `deploy/`:

```bash
echo "HALEWISE_ACCESS_TOKEN=$(openssl rand -hex 16)" >> .env
docker compose up -d
```

Every device enters it once (step 5). To read it again later: `grep HALEWISE_ACCESS_TOKEN .env`.

### 3. Way A: Tailscale

[Tailscale](https://tailscale.com) is a commercial VPN service with a free plan for personal use. The server
gets an `https://` address with a valid certificate from Let's Encrypt, no port is opened in the router, and
Halewise keeps listening on `127.0.0.1`.

1. Create a Tailscale account. In the admin console under **DNS**, turn on **MagicDNS** and **HTTPS
   Certificates**.
2. On the server (Linux, or WSL 2 with Docker Engine):

   ```bash
   curl -fsSL https://tailscale.com/install.sh | sh
   sudo tailscale up --hostname=halewise     # prints a link: open it and sign in
   sudo tailscale serve --bg 8000            # HTTPS on port 443, forwarded to Halewise on 127.0.0.1:8000
   tailscale serve status
   ```

   The last command shows the address:

   ```text
   https://halewise.tail1234.ts.net (tailnet only)
   |-- / proxy http://127.0.0.1:8000
   ```

   On a Windows PC: install the Tailscale app, sign in, and run `tailscale serve --bg 8000` in PowerShell. The
   setting survives a reboot on both systems.
3. In `deploy/.env`, add the address to the host names (comma-separated, without `https://`), then restart:

   ```bash
   HALEWISE_ALLOWED_HOSTS=halewise.tail1234.ts.net
   ```

   ```bash
   docker compose up -d
   ```

4. On the phone: install the Tailscale app, sign in with the same account and switch it on.

The phone reaches Halewise only while Tailscale is on there.

What Tailscale sees: the connections are end-to-end encrypted (WireGuard), also when they are relayed through
Tailscale's servers, and the HTTPS certificate stays on the server. The app data and the access token therefore
travel only between phone and server. Tailscale's servers know the account, the device names and their addresses.
Certificates are logged publicly (Certificate Transparency), so the machine name and the tailnet name become
public; the app itself stays private. Without an outside service: WireGuard on the router together with way B or
[way C](#way-c-own-domain-with-a-reverse-proxy).

### 4. Way B: Local network

No extra software: the phone opens Halewise by the server's address in the home Wi-Fi.

1. Give the server a fixed address, for example with a DHCP reservation in the router (`ip -4 addr` shows the
   current one).
2. In `deploy/.env`, let Halewise listen on the network and allow the address (and the machine name, if the
   router resolves it), then restart:

   ```bash
   HALEWISE_BIND=0.0.0.0
   HALEWISE_ALLOWED_HOSTS=192.168.1.50
   ```

   ```bash
   docker compose up -d
   ```

3. The phone must be in the same network. A guest Wi-Fi or another VLAN is usually cut off from the server.

On Linux, Docker opens the port past `ufw`; to limit who can reach it, use the router's or the hypervisor's
firewall. On Windows the firewall has to allow port 8000. With Docker Engine in WSL 2 the port is not reachable
from the network this way; use way A there.

With both ways set up, Halewise answers on both addresses. For Tailscale only, set `HALEWISE_BIND=127.0.0.1` again.

### 5. Check, log in, add to the home screen

1. **Check from the server.** The smoke test sends the token and the host name like the phone does. In `deploy/`:

   ```bash
   export HALEWISE_ACCESS_TOKEN=$(grep ^HALEWISE_ACCESS_TOKEN= .env | cut -d= -f2)
   python3 smoke.py --url https://halewise.tail1234.ts.net --host halewise.tail1234.ts.net   # way A
   python3 smoke.py --url http://192.168.1.50:8000 --host 192.168.1.50                       # way B
   ```

   It ends with `smoke: all checks passed`.
2. **Log in on the phone.** Open `https://halewise.tail1234.ts.net/?access_token=<token>` (way A) or
   `http://192.168.1.50:8000/?access_token=<token>` (way B). Sending the link to yourself, for example in a
   messenger, saves typing. Without the token in the link, Halewise shows a form for it. The phone keeps the
   token for 400 days, per address: the Tailscale address, the IP address and `localhost` each need it once.
3. **Add to the home screen.**
    - **iPhone (Safari):** Share button → **Add to Home Screen**. The home-screen app has its own storage,
      separate from Safari: enter the token once more when it first starts from the icon.
    - **Android (Chrome):** menu **⋮** → **Add to Home screen** or **Install app** (installing needs way A or C).

### Way C: Own domain with a reverse proxy

This suits a homelab that already has a domain and a reverse proxy, for example Caddy, Nginx Proxy Manager or
Traefik. It gives HTTPS in the local network without Tailscale. The certificate comes from Let's Encrypt through
the **DNS challenge**, so the name does not have to be reachable from the internet.

1. Pick a name such as `halewise.home.example.org` and point it to the proxy's LAN address, in the local DNS
   (router, Pi-hole, AdGuard Home) or as a public DNS record with the private address.
2. Run the proxy on the same machine as Halewise (Halewise keeps `127.0.0.1`), or in its own VM or LXC container.
   In the second case set `HALEWISE_BIND=192.168.1.50` in `deploy/.env` and allow port 8000 only from the proxy,
   for example with the Proxmox firewall; otherwise anyone in the network can bypass the proxy on plain `http://`.
3. Caddy example (`/etc/caddy/Caddyfile`). Caddy needs the DNS module of the DNS provider (here
   [caddy-dns/cloudflare](https://github.com/caddy-dns/cloudflare)):

   ```caddyfile
   halewise.home.example.org {
       tls {
           dns cloudflare {env.CLOUDFLARE_API_TOKEN}
       }
       reverse_proxy 127.0.0.1:8000   # or 192.168.1.50:8000 from another machine
   }
   ```

   With nginx, pass the host name and allow photo uploads (up to 8 MB):

   ```nginx
   location / {
       proxy_pass http://192.168.1.50:8000;
       proxy_set_header Host $host;
       proxy_set_header X-Forwarded-Proto $scheme;
       client_max_body_size 10m;
   }
   ```

   The coach's streamed answers need no extra setting: Halewise sends `X-Accel-Buffering: no`.
4. In `deploy/.env`: `HALEWISE_ALLOWED_HOSTS=halewise.home.example.org`, then `docker compose up -d`.
5. Away from home: a VPN into the home network, for example WireGuard on the router or a Tailscale subnet router.
   Forwarding a port from the internet to Halewise is not recommended.

### Troubleshooting

| Symptom | Cause and fix |
|---|---|
| "Invalid host header" | The host name is missing in `HALEWISE_ALLOWED_HOSTS`; add it and run `docker compose up -d`. |
| The page does not load at all | No route: Tailscale off on the phone, a guest Wi-Fi or another network (way B), the PC is off, or the phone does not know the local DNS name. |
| The form asks for the token again | A new address (IP, Tailscale or `localhost`) or the iPhone home-screen app; enter the token once more. |
| The camera scanner does not start | No HTTPS (way B). Use a photo of the barcode or the number, or way A or C. |
| Photo upload fails with "413" | nginx limit; set `client_max_body_size 10m`. |

## Update

```bash
cd halewise && git pull
cd deploy
./backup.sh                  # back up first
docker compose up -d --build
```

## Backup

`deploy/backup.sh` saves the database (`pg_dump`) and the data directory (`/data`) into one tar file.

```bash
./backup.sh                        # backup to ./backups (HALEWISE_BACKUP_DIR), keeps 14 (HALEWISE_BACKUP_KEEP)
./backup.sh --with-env             # also .env (contains HALEWISE_SECRET_KEY - store it safely)
./backup.sh list                   # list backups
./backup.sh restore <file> --yes   # restore a backup (replaces database and /data)
```

The data directory holds the **images** (`/data/media`, e.g. progress photos); the database only stores their
IDs. Always back up both together. For regular backups, call `./backup.sh` from cron or a systemd timer.

## Language model for the coach

The AI coach needs an **OpenAI-compatible** server: Ollama, vLLM, LM Studio or a hosted provider with an API key.
Without one the app works normally; only the coach reports that no language model is set up.

With the bundled Ollama (values in `.env`):

```bash
COMPOSE_PROFILES=ollama
HALEWISE_MODULES__LLM__OPENAI_BASE_URL=http://ollama:11434/v1
HALEWISE_MODULES__LLM__OPENAI_MODEL=qwen3:14b
```

Then run `docker compose up -d` and pull the model once: `docker compose exec ollama ollama pull qwen3:14b`.
Together with speech recognition: `COMPOSE_PROFILES=ollama,whisper`. The model should support tool calling
(function calling), and image input for the photo features.

Another server: set the base URL (usually ending in `/v1`) and the model name, and if needed
`HALEWISE_MODULES__LLM__OPENAI_API_KEY`. Chat messages, the coach's context (training, nutrition and weight data) and
photos go to that server, so with a hosted provider they leave the home network.

Endpoints and roles can also be set in the app: **Settings → AI models** (with "Test connection"). Recommended
models, hardware, GPU and Ollama on another machine: [Local models](local-models.md).

## Optional services

- **Ollama** (open models for the coach): `docker compose --profile ollama up -d`, see above.
- **Speech recognition (Whisper, CPU)** for voice messages to the coach. In `.env`:

    ```bash
    COMPOSE_PROFILES=whisper
    HALEWISE_MODULES__LLM__WHISPER_BASE_URL=http://whisper:8000/v1
    ```

    On the first start the helper service `whisper-model` downloads the model (a few minutes,
    `docker compose logs -f whisper-model`). Needs about 0.5-1 GB RAM. Another model:
    `HALEWISE_MODULES__LLM__WHISPER_MODEL=Systran/faster-whisper-medium`. Browsers allow the microphone only over
    `https://` (or on `localhost`).

## Food databases

Barcodes and the food search use **Open Food Facts** (no key needed). The search also queries **USDA FoodData
Central**; without a key it uses the heavily limited `DEMO_KEY`. A free key
([api-key-signup](https://fdc.nal.usda.gov/api-key-signup)) goes into `.env`:

```bash
HALEWISE_MODULES__FOODS__USDA_API_KEY=...
```

## Withings scale

Halewise can fetch the weights of a Withings scale from the Withings cloud every few hours.

1. Create an app on [developer.withings.com](https://developer.withings.com/) ("Public API integration").
   Callback URL: `https://<halewise-address>/api/integrations/withings/callback`. The address does not need to be
   public, because the redirect runs through the browser. Note the client ID and secret.
2. Put them into `deploy/.env` and restart (`docker compose up -d`):

    ```bash
    HALEWISE_MODULES__INTEGRATIONS__WITHINGS_CLIENT_ID=...
    HALEWISE_MODULES__INTEGRATIONS__WITHINGS_CLIENT_SECRET=...
    HALEWISE_MODULES__INTEGRATIONS__WITHINGS_REDIRECT_URI=https://<halewise-address>/api/integrations/withings/callback
    ```

3. In the app: *Settings → Connections → Connect Withings*.

The callback URL must be exactly the same at Withings and in `.env`.

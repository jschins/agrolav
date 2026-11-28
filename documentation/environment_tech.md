# Environment variables and config files

Authoritative inventory of every **non-secret** environment variable the
services read and the files they live in (local and on the server
`expenses.apsurt.nl`), plus how the configuration can silently disappear.

Passwords and secret variables are **not** documented here — they live only
in the single secret file and are covered by
[`passwords.md`](passwords.md). This document covers layout and mechanics.

---



## 1. How each component loads configuration

| App | Loads `.env`? | Where | Precedence |
|---|---|---|---|
| hub | Yes | `hub/.env`, then repo-root `/.env` (import-time `user_store._load_dotenv`, fills only **unset** vars) | 1. process env (systemd `EnvironmentFile`) · 2. `hub/.env` · 3. root `/.env` · 4. built-in defaults |
| client | Yes | `client/.env`, then repo-root `/.env` (import-time `app/__init__._load_dotenv`, fills only **unset** vars) | same |
| balance | Yes | `balance/.env`, then repo-root `/.env` (import-time `db._ensure_dotenv`, `load_dotenv` fills unset only) | same |
| maaltijden | Yes | `maaltijden/.env`, then repo-root `/.env` (import-time `db._ensure_dotenv`, `load_dotenv` fills unset only) | same |

Rules shared by all apps:

- Already-set values (systemd `EnvironmentFile` on the server, an exported
  variable, a local override) are **never overridden** by a `.env` file.
- The repo-root `/.env` is the single source for every **secret** variable,
  read by all apps automatically — the loaders already walk up to it.
- Per-service `.env` files hold only non-secret, machine-local settings
  (`HOST`, `PORT`, `HUB_DEV_LOGIN`, …). They are optional; the app runs on
  built-in defaults without them.
- `client/.env` used to be inert (client had no dotenv loader). It is now
  read, but still must not contain secrets.

---


## 2. Non-secret variables

Secret variables (`HUB_DATABASE_URL`, `MSSQL_SA_PASSWORD`, `CENTRALE_API_KEY`,
`CLIENT_SESSION_SECRET`, `HUB_OTP_SECRET`, Twilio) are omitted on purpose.



### 2.1 Client (`client/app`) — browser-facing BFF, port 8300

Read in: `client/app/centrale_sync.py`, `client/app/main.py`, `client/app/auth.py`.

| Variable | Default | Meaning |
|---|---|---|
| `HOST` | `127.0.0.1` | bind host (`main.py`) |
| `PORT` | `8300` | bind port (`centrale_sync.py`, `main.py`) |
| `SERVER_URL` | `http://127.0.0.1:8200` | **internal** BFF→hub API base (`centrale_sync.py`) |
| `PUBLIC_HUB_URL` | empty → falls back to internal `SERVER_URL` | the **single browser-facing** hub base used for the Add-person wizard link; set to `https://expenses.apsurt.nl` on the server |
| `CENTRALE_SYNC` | on | `0`/`false`/`off`/`no` disables hub sync (`centrale_sync.py`) |
| `CLIENT_AUTH` | on | `0` disables browser login (`auth.py`) |
| `CLIENT_COUNTRY` / `CLIENT_CENTER` / `CLIENT_ACCESS` / `CLIENT_PERSON` / `CLIENT_BOOTSTRAP_CENTER` | empty | bootstrap defaults for the SPA (`centrale_sync.py`) |
| `COMPUTERNAME` / `HOSTNAME` | OS value | fallback machine label (`centrale_sync.py`) |



### 2.2 Hub (`hub/app`) — API + add-person wizard, port 8200

Read in: `hub/app/main.py`, `hub/app/core/single_client.py`,
`hub/app/user_store.py`, `hub/app/hub_ip.py`, `hub/app/runtime.py`.

| Variable | Default | Meaning |
|---|---|---|
| `HOST` | `0.0.0.0` | bind host (`main.py`) |
| `PORT` | `8200` | bind port (`main.py`) |
| `ENABLEBANKING_REDIRECT_URL` | `https://deoudegracht.nl/banking-callback.html` | Enable Banking OAuth callback; on the server `https://expenses.apsurt.nl/api/consent/callback` |
| `HUB_CLIENT_URL` | `http://127.0.0.1:8300` | base the wizard returns the browser to after OAuth; on the server `https://expenses.apsurt.nl` |
| `HUB_DEV_LOGIN` | `0` | dev flag: skips the country/center IP gate for loopback and writes nothing to `dbo.visitor_ip`. **Never set on the server** |
| `AGROLAV_SQL_DISK` | process cwd | scratch-root for on-disk JSON when SQL is not configured (`runtime.py`) |



### 2.3 Balance (`balance/app`) — port 8500

Which process serves the sheet is in `overview_tech.md`. Read in: `balance/app/db.py`, `balance/app/result_main.py`.

| Variable | Default | Meaning |
|---|---|---|
| `HOST` | `127.0.0.1` | bind host |
| `PORT` | `8500` in `result_main.py` | bind port |
| `BALANCE_COUNTRY_ID` | empty | pin the active country when the request has no country subpath (`balance.py`) |
| `BALANCE_DIST` | built-in path | override for the static `dist` directory |



### 2.4 Maaltijden (`maaltijden/app`) — meal matrix, port 8400

Read in: `maaltijden/app/db.py`, `maaltijden/app/main.py`, `maaltijden/app/auth.py`.

| Variable | Default | Meaning |
|---|---|---|
| `HOST` | `127.0.0.1` | bind host (`main.py`) |
| `PORT` | `8400` | bind port (`main.py`) |
| `MAALTIJDEN_DIST` | built-in path | override for the static `dist` directory (`main.py`) |



### 2.5 Caddy

The server Caddy unit loads the repo-root `/opt/agrolav/.env` via
`EnvironmentFile`; the repo `client/Caddyfile` injects the hub key with the
placeholder `header_up Authorization "Bearer {$CENTRALE_API_KEY}"` on
`/add-person*`, `/api/status` and `/api/local/*`.

---


## 3. Files



### 3.1 Local (this repo)

| File | Committed? | Contains |
|---|---|---|
| `/.env` | no (gitignored by `/.env`) | **every password** — the single secret file |
| `hub/.env.example` | yes | non-secret example template |
| `hub/.env`, `client/.env`, `balance/.env`, `maaltijden/.env` | no | non-secret machine-local settings |
| `documentation/passwords.md` | yes | where secrets live + how to change them |



### 3.2 Server `agrolav@188.166.115.242` (ssh port 4523)

Everything under `/etc/agrolav` and `/opt/agrolav/.env` is root-only and
**outside git**. Backup manually.

| File | Read by | Contains |
|---|---|---|
| `/opt/agrolav/.env` | hub, client, balance, maaltijden (dotenv loaders) + Caddy (`EnvironmentFile`) | **every password** — the single secret file |
| `/etc/agrolav/hub.env` | systemd `EnvironmentFile` → agrolav-hub | non-secret settings only |
| `/etc/agrolav/client.env` | systemd `EnvironmentFile` → agrolav-client | non-secret settings only |
| `/etc/agrolav/balance.env` | systemd `EnvironmentFile` → agrolav-balance | non-secret settings only |
| `/etc/agrolav/maaltijden.env` | systemd `EnvironmentFile` → agrolav-maaltijden | non-secret settings only |
| `/opt/agrolav/*/.env` | the apps’ import-time dotenv | non-secret machine-local settings |
| `/etc/caddy/Caddyfile` | caddy `run --environ --config` | routing + `Authorization: Bearer {$CENTRALE_API_KEY}` placeholder |

Systemd units (what pins the non-secret config source):

```
agrolav-hub        EnvironmentFile=/etc/agrolav/hub.env         ExecStart=/home/agrolav/.local/bin/uv run hub
agrolav-client     EnvironmentFile=/etc/agrolav/client.env      ExecStart=/home/agrolav/.local/bin/uv run client
agrolav-balance     (unit on the server, not in git)             ExecStart=/opt/agrolav/balance/.venv/bin/uvicorn app.result_main:app --host 127.0.0.1 --port 8500
agrolav-maaltijden EnvironmentFile=/etc/agrolav/maaltijden.env  ExecStart=/opt/agrolav/maaltijden/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8400
caddy              EnvironmentFile=/opt/agrolav/.env            ExecStart=/usr/bin/caddy run --environ --config /etc/caddy/Caddyfile
```

---



## 4. How a clone, git clean, or reimage drops env files

1. **Fresh clone / new machine.** `git clone` brings code but **zero** env
   files. The repo ships only `hub/.env.example` + this document + the
   passwords doc; a deploy from the repo alone has no secrets and most
   non-secret settings by design.
2. **`git reset --hard`** reverts only *tracked* files; it normally leaves the
   gitignored `.env` files alone — unless a `.env` was ever committed
   (force-added, or added before `.gitignore` covered it — that history was
   scrubbed and the files are ignored now).
3. **`git clean -fdx`** deletes every *ignored* file: all local per-service
   `.env` files, the root `/.env`, and the built frontend dists. This is the
   fastest way to lose everything local. The root `/.env` is the one file that
   truly matters; keep a copy (e.g. in a password manager).
4. **Server files are outside git.** `/opt/agrolav/.env`, `/etc/agrolav/*.env`
   and `/etc/caddy/Caddyfile` survive every git operation but are lost on a
   droplet reimage, a disk swap, a manual `rm`, or a "cleanup". There is no
   committed copy; the recovery path is the redacted shape in this document +
   `passwords.md` + re-entering the real values from wherever you keep them.
5. **Config-source refactors leave files stale** (e.g. the Add-person bug,
   Sep 2026): a variable moves or appears while the env files keep the old
   name, and the app silently falls back to a default. After any refactor,
   diff this table against the running processes
   (`systemctl show <unit> -p Environment` or `/proc/<MainPID>/environ`).



### Restore / prevention checklist

- Locally: the only file with real content is the root `/.env` (secrets) —
  keep it in your password manager. Per-service `.env` files are re-creatable
  from the tables in §2 and `hub/.env.example`.
- Server: keep a copy of `/opt/agrolav/.env` + the `/etc/agrolav/*.env` files
  (root-only, redacted if shared).
- Never set `HUB_DEV_LOGIN` on the server.
- Keep secrets in exactly one file per environment (see `passwords.md`).



# Kill a process
Windows doesn't propagate Ctrl+C to child processes the same way Unix does — uv run spawns Python/uvicorn in a separate process group, and the signal never reaches it. Use a separate terminal:
- taskkill /F /IM python.exe
Or kill by PID (from the "Started server process xxxxx" line):
- taskkill /PID 16404 /F






# Moved from ex-login.md



## Login request path and scrypt hash

```text
Browser → client POST /api/login
       → hub POST /api/auth/login  (username + password + client_ip)
            → person with mobile_phone: { otp_required, otp_token }
            → otherwise { user }
       → hub POST /api/auth/otp/verify  (person SMS step only)
       → client sets the session cookie
```

Hash format (shared by hub and client):

```text
scrypt$16384$8$1$<urlsafe-salt>$<urlsafe-digest>
```

Helpers live in `shared/`. New persons are inserted with a hash of the
formula password, so they can log in until they set their own.

---



## Set password

UI: new password, confirm, optional mobile (`+316…` or `06…`). **Save** / **Cancel**;
the header menu is hidden on this page.

APIs: client `POST /api/auth/password` → hub `POST /api/auth/password`.
Rejects if new ≠ confirm, or if new is empty.

---



## SMS one-time code

Keys in env, not git: `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`,
`TWILIO_FROM`. If any of the three is missing, the hub still prints the
code so local testing works without sending SMS.

After password OK, a person or unit login with `mobile_phone` set gets
`otp_required` instead of a session. The client shows a 6-digit field and
**Resend**. Hub `POST /api/auth/otp/verify` and `POST /api/auth/otp/resend`.
Country and center never take this path.

---



## password_hash and mobile_phone on dbo.person

On `dbo.person`:


| Column          | Type                 | Role                    |
| --------------- | -------------------- | ----------------------- |
| `password_hash` | `NVARCHAR(256) NULL` | scrypt; never plaintext |
| `mobile_phone`  | `NVARCHAR(32) NULL`  | E.164                   |


---



## Where login and OTP are implemented


| Area              | Where                                              |
| ----------------- | -------------------------------------------------- |
| Hash helpers      | `shared/` (re-export in `client/app/passwords.py`) |
| Authenticate      | `hub/app/user_store.py`                            |
| Login + OTP       | `hub/app/main.py`, `hub/app/person_otp.py`         |
| Set password UI   | `client/frontend/src/App.tsx`                      |
| Add-person mobile | hub wizard `_ADD_PERSON_HTML`                      |


---


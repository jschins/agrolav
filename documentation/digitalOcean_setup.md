# DigitalOcean infrastructure setup

## 1. Current infrastructure

The DigitalOcean account currently contains two domains and one Droplet.

### Domains

  ------------------------------------------------------------------------

  Domain                   DigitalOcean DNS        Notes                           records shown           

  ------------------------ ----------------------- -----------------------

  `apsurt.nl`              2 A / 3 NS / 1 SOA      Has two A records in  the DigitalOcean DNS zone.

  `deboog-uitgeverij.nl`   3 NS / 1 SOA            No A records are shown in the DigitalOcean DNS zone.

  ------------------------------------------------------------------------

An A record maps a hostname to an IPv4 address. NS records identify the
authoritative DNS nameservers, and the SOA record contains DNS-zone
administrative information. The record counts alone do not prove that a
website is working; the registrar's delegation and the actual record
values also matter.

### Existing Droplet: `stichtingen`

  Property           Value

  ------------------ ----------------------------------------

  Droplet name       `stichtingen`
  Public IPv4        `188.166.115.242`
  Plan               2 GB RAM / 1 Intel vCPU / 70 GB disk
  Region             AMS3 (Amsterdam)
  Operating system   Ubuntu (exact release to be confirmed)
  Status             Active

**Intended role:** keep this Droplet dedicated to accountancy. The two
public websites should not be hosted on it.

Before making changes to this server, inspect what is installed and
running. Do not install or reconfigure Nginx/Apache, or change firewall
rules, until the current setup is understood.

## 2. Registrar and DNS provider for `apsurt.nl`

The supplied SIDN RDAP response identifies:

- **Registry:** SIDN (the registry for `.nl` domains).
- **Registrar entry in RDAP:** `Domain Robot`.
- **Registrar organisation / operator:** InterNetX GmbH (the RDAP
record includes an InterNetX abuse contact and an address in
Regensburg, Germany).
- **Authoritative nameservers:** `ns1.digitalocean.com`,
`ns2.digitalocean.com`, and `ns3.digitalocean.com`.

This means domain registration is handled through the Domain Robot /
InterNetX registrar service, while DNS hosting is delegated to
DigitalOcean.

The RDAP record shows the domain as active and records its registration
date as 2021-07-07. Registrant contact details are redacted in the
supplied response.

## 3. Agreed target architecture

Create a second Droplet named `websites`.

  -----------------------------------------------------------------------

  Server                              Intended role

  ----------------------------------- -----------------------------------

  `websites`                          Public-facing web server for both
                                      websites; also hosts the controlled
                                      VPN/gateway functions

##   `stichtingen`                       Private accountancy server only

Both websites will run on `websites`:

- `apsurt.nl`
- `deboog-uitgeverij.nl`

They will have separate website directories, web-server virtual-host
configurations, and HTTPS certificates. They can share one Droplet and
one public IP address; Nginx or Apache routes requests to the correct
website based on the requested hostname.

### Intended traffic flow

```text
Internet
   |
   v
websites (public web server)
   |-- apsurt.nl
   |-- deboog-uitgeverij.nl
   |
   |-- WireGuard VPN endpoint / controlled gateway
   |
   v
Private VPC network
   |
   v
stichtingen (accountancy; restricted access)
```

The gateway should enforce IP-dependent access policies, but an IP
address alone should not be treated as user authentication. Use VPN
authentication and application-level authentication/authorization as
well.

For secure isolation:

- Allow public HTTP/HTTPS traffic to `websites`.
- Restrict SSH administration to approved administrator addresses or a
secure management VPN.
- Do not expose accountancy application ports on `stichtingen` to the
general internet.
- Permit only the required traffic from approved gateway/VPN sources
to `stichtingen`.
- Deny other inbound traffic by default.
- Preserve a separate, tested administrative recovery route so that a
firewall change cannot lock out the administrator.
- Configure trusted proxy headers carefully if the gateway passes
visitor IP information to an application. Do not trust arbitrary
client-supplied forwarding headers.

A reverse proxy on `websites` can enforce source-IP rules for services
routed through it. DigitalOcean Cloud Firewalls can additionally
restrict traffic by source, protocol, and port. These are complementary
controls, not substitutes for application authentication.

## 4. Existing VPC

The supplied DigitalOcean VPC listing identifies the existing Amsterdam
VPC:

  Property              Value

  --------------------- -----------------

  Name                  `default-ams3`
  Region                AMS3
  IPv4 range            `10.110.0.0/20`
  Peering connections   0
  Partner attachments   0
  NAT gateways          0
  Resources shown       1

**Decision:** select this existing VPC when creating `websites`,
provided the `stichtingen` Droplet is indeed attached to it. The VPC
listing shows one resource, but the Droplet's Networking panel should be
checked to confirm its membership and private IPv4 address.

Do not create another VPC unless inspection shows that `stichtingen` is
not attached to `default-ams3`.

## 5. New Droplet: `websites`

Agreed starting configuration:

  Setting          Choice

  ---------------- ----------------------------

  Name             `websites`
  Region           Amsterdam (AMS3)
  Image            Ubuntu 24.04 LTS
  Plan             Basic
  CPU type         Regular
  RAM              2 GB
  Authentication   SSH key authentication
  VPC              Existing `default-ams3`
  Monitoring       Enabled
  Backups          Enabled, subject to budget
  Tag              `websites`

A 2 GB / 1 vCPU Droplet is a reasonable economical starting point for
two modest websites. Capacity can be increased if actual traffic or
application requirements demand it.

Create the Droplet through the DigitalOcean control panel:
https://cloud.digitalocean.com/droplets/new

**Do not create it in a different region or a different VPC.** Select
`default-ams3` explicitly after confirming that it is the VPC used by
`stichtingen`.

Do not share private SSH keys. Use an existing public SSH key registered
with DigitalOcean, or add a new public key.

## 6. `uitgeverij-deboog.nl`

## 7. Recommended implementation order

Proceed in stages and verify each stage before changing the next.

### Stage 1 --- Inspect `stichtingen`

Connect using SSH:

```bash
ssh root@188.166.115.242
```

If root login is disabled, use the configured administrative username.

Run these read-only checks:

```bash
lsb_release -a
systemctl status nginx --no-pager
systemctl status apache2 --no-pager
sudo ss -tulpn
ls -lah /var/www/
df -h
```

Record which web server and services are active, what ports are
listening, and whether existing website files are present. Do not paste
passwords, private keys, tokens, or other secrets into chat.

### Stage 2 --- Confirm VPC membership

In DigitalOcean, open the `stichtingen` Droplet and inspect its
Networking section. Record:

- VPC name
- Private IPv4 address
- Public IPv4 address

Confirm that its VPC is `default-ams3` (`10.110.0.0/20`).

### Stage 3 --- Create `websites`

Create the new Droplet with the settings in section 5. Confirm that it
has:

- A public IPv4 address
- A private IPv4 address in `default-ams3`

Record the private and public IP addresses of both Droplets.

### Stage 4 --- Establish and test private connectivity

Verify that the two Droplets can communicate over their private
addresses. Do not yet lock down the existing server's firewall. First
test the required routes and ports and preserve a working administrator
access path.

### Stage 5 --- Configure the two websites

Install and configure a web server (Nginx is a suitable default if no
existing requirement dictates otherwise). Create separate site roots and
virtual-host configurations, for example:

```text
/var/www/
    apsurt.nl/
        public/
    deboog-uitgeverij.nl/
        public/
```

Configure DNS A records for the website hostnames to point to the public
IP of `websites`, once the new IP is known. Typical records are:

  Hostname                     Record type   Value

  ---------------------------- ------------- ---------------------------

  `apsurt.nl`                  A             Public IPv4 of `websites`
  `www.apsurt.nl`              A             Public IPv4 of `websites`
  `deboog-uitgeverij.nl`       A             Public IPv4 of `websites`
  `www.deboog-uitgeverij.nl`   A             Public IPv4 of `websites`

Check existing DNS records before adding or replacing records. Preserve
any required mail-related records (MX, TXT, SPF, DKIM, DMARC) and other
existing services. Do not blindly replace the DNS zone.

### Stage 6 --- Configure VPN and gateway

Install WireGuard on the chosen VPN endpoint (planned to be `websites`).
Configure individual peer keys for authorized users/devices. Give each
peer only the routes and access it needs.

Define the permitted source IPs and access rights. Use firewall rules on
both Droplets and application-level authentication. Do not rely solely
on source IP addresses, because IP addresses can change and are not
proof of a user's identity.

### Stage 7 --- Restrict `stichtingen`

Only after VPN and private connectivity have been tested:

- Restrict accountancy application ports to the required private/VPN
sources.
- Restrict SSH to a secure management route.
- Deny direct public access to accountancy services.
- Keep a tested recovery route and verify access before ending the
maintenance session.

### Stage 8 --- HTTPS and final tests

Issue and install HTTPS certificates for the two public websites (for
example, using Let's Encrypt). Test that each domain serves the correct
website and that the accountancy server is not directly reachable from
the public internet.

## 8. Information to collect after creating `websites`

Send or record the following values (IP addresses are not passwords or
private keys, but avoid publishing them unnecessarily):

  Item                         Value

  ---------------------------- ---------------------------------------------

  `websites` public IPv4       To be filled in
  `websites` private IPv4      To be filled in
  `stichtingen` public IPv4    `188.166.115.242`
  `stichtingen` private IPv4   To be filled in
  VPC name                     `default-ams3` (confirm Droplet membership)
  VPC range                    `10.110.0.0/20`

## 9. Important safety notes

- Do not change the `stichtingen` firewall until the new Droplet,
private networking, VPN, and administrator access have been tested.
- Do not disable password or SSH access until key-based access has
been tested in a second session.
- Do not expose database ports or accountancy application ports to the
public internet.
- Do not assume that a reverse proxy alone is a complete security
boundary.
- Keep software updated and maintain tested backups.
- Keep private SSH keys, WireGuard private keys, passwords, API
tokens, and recovery codes secret.
- Make one change at a time and test it before proceeding.

------------------------------------------------------------------------

## Current status

**Decisions made:** - Two separate Droplets. - `websites` will host both
public websites. - `stichtingen` remains dedicated to accountancy. - New
Droplet size: 2 GB RAM. - New Droplet region: AMS3. - Use existing VPC
`default-ams3` if `stichtingen` is attached to it. - Accountancy access
will use a VPN. - `apsurt.nl` uses Domain
Robot / InterNetX for registration and DigitalOcean nameservers for DNS.

**Next action:** inspect the Networking panel of `stichtingen` to
confirm its VPC and private IP, then create `websites` in that same VPC.
Do not change the existing accountancy server's firewall yet.

------------------------------------------------------------------------

## 10. Rename agrolav to boekhouding

Section 10.1 is a replace of the word inside the bookkeeping files. It
breaks things, and it belongs in `C:\Coding\boekhouding` after the split in
chapter 11, not in the shop folder.

`C:\Coding\agrolav` is not renamed. Chapter 11 copies it to
`C:\Coding\boekhouding`, takes the shop out of that copy, and leaves
`C:\Coding\agrolav` as the shop.

### 10.1 Replacing every "agrolav" inside the folder

Inside the files, "agrolav" is mostly not a label. It is the name of things
that live outside the folder. A replace changes the reference and leaves
the thing as it was, so the reference stops matching.

| Thing named agrolav | Where the thing lives |
| --- | --- |
| SQL Server database `agrolav` | Local container and the Droplet's SQL Server |
| Docker container `agrolav-sql` | Docker on the PC |
| Linux user and group `agrolav` | Droplet |
| `/opt/agrolav`, `/etc/agrolav` | Droplet |
| systemd units `agrolav-hub`, `agrolav-client`, `agrolav-balance`, `agrolav-maaltijden` | Droplet |
| Variable `AGROLAV_SQL_DISK` in `/etc/agrolav/hub.env` | Droplet |
| Host name `boekhouding.agrolav.nl` | DNS of the domain `agrolav.nl` |
| Backup files `agrolav*.bak` | `C:\SQLBackups` and `/opt/sql_backups` |
| GitHub repository `jschins/agrolav` | GitHub |

#### Never include these in the replace

- `.git/`. The replace rewrites the remote address in `.git/config` to a
  repository that does not exist, and it can damage the stored history.
- The root `.env`. It holds `DATABASE=agrolav` and the passwords. A replace
  inside a password changes what the apps send, while SQL Server keeps the
  old password. Every app then fails to log in to SQL Server, the shop
  included.
- `.venv/`, `node_modules/`, `dist/` and `build/` in every app. These are
  generated and contain the folder path.

#### What stops working

| Replaced text | Files | Consequence |
| --- | --- | --- |
| `DATABASE=agrolav` | root `.env` | No database `boekhouding` exists. Hub, balance and maaltijden cannot open their database. The shop still sells, because its own database is `webshop`, but `/bank` and `remind` fail: they read the bookkeeping database. |
| `USE agrolav` | 35 scripts in `hub/sql`, `balance/sql`, `maaltijden/sql` | Each script stops at its first line, on the PC and on the Droplet. |
| `container_name: agrolav-sql` | `docker-compose.sqlserver.yml` | The next `docker compose up -d` replaces the container. The local databases `agrolav` and `webshop` sit in the container's writable layer, so both are gone. This hits the shop and the bookkeeping alike. |
| `$RemoteUser`, `$Databases`, `/opt/agrolav`, `chown 10001:agrolav` | `scripts/pull-remote-backup.ps1` | The script logs in as a user that does not exist. No backup of `agrolav` or `webshop` is pulled any more. |
| `$Container`, `$Database`, `agrolav*.bak` | `scripts/upload-most-recent-remote-download-to-local.ps1` | It finds no container, and no backup file under the new name. |
| `AGROLAV_SQL_DISK` | `hub/app/runtime.py`, `hub/.env`, compose file | Consistent on the PC. On the Droplet the hub no longer reads the line in `/etc/agrolav/hub.env` and uses its working directory instead of `/opt/agrolav/workspaces`. |
| `boekhouding.agrolav.nl` | `client/Caddyfile` | Becomes `boekhouding.boekhouding.nl`, a name that is not ours. Once the file is copied to `/etc/caddy`, Caddy cannot get a certificate for it and the old name is no longer served. `expenses.apsurt.nl` keeps working. |
| `X-Agrolav-Country` | `hub/app/main.py`, `client/app/centrale_sync.py` | Works when hub and client are restarted together. With only one restarted, the hub does not receive the country. |
| `agrolav-balance`, `agrolav-close`, `agrolav-export-*`, `agrolav-focus-front` | `client/frontend`, `balance/frontend` | These are the messages between the main window and the Resultaat and Balans windows. Both frontends must be rebuilt and every open tab reloaded. A tab from the old build no longer closes, exports or comes to the front. |
| `ssh agrolav@…`, `/opt/agrolav`, `/etc/agrolav`, `systemctl … agrolav-hub` | `documentation/`, the README files | Nothing stops running. Every copy-paste command in the documentation is wrong, because the Droplet still has the old user, folders and units. |

#### What is harmless

- `Agrolav` as the issuer in `hub/app/person_otp.py` and its test. Codes in
  an authenticator app keep working, because the secret is unchanged. Only
  a new enrolment shows the new name.
- The function `_agrolav_url` and the comments in `shop/app`, the
  description in `hub/pyproject.toml`, the titles in the README files.
- The file names `hub/sql/empty_agrolav.sql` and
  `hub/sql/sheet_agrolav_0921.sql`. No code refers to them.

#### Summary for the two projects

After chapter 11 the shop has its own folder and its own copy of `.env`.
A replace in the bookkeeping folder does not touch it. The shop's own
instances of the word are comments and the function `_agrolav_url`.

The bookkeeping breaks in every row of the table above. To rename it fully,
each outside thing has to be renamed in the same maintenance window as the
commit that renames its references: the database on both SQL Servers
(`ALTER DATABASE [agrolav] MODIFY NAME = [boekhouding]`) with
`HUB_DATABASE_URL` in both `.env` files, the Linux user, `/opt/agrolav`,
`/etc/agrolav`, the four systemd units, and the `EnvironmentFile` line of
Caddy. The cheaper route is to replace only the harmless items and leave
the names in the table as they are.

### 10.2 The folder is not renamed

`C:\Coding\agrolav` stays where it is. Chapter 11 makes the copy
`C:\Coding\boekhouding` and splits the two projects between them.

The repairs a rename would have needed still apply to that copy, because
the copied Python environments contain `C:\Coding\agrolav` and Compose
takes its project name from the folder the command is run in. Those
repairs are in chapter 11.

------------------------------------------------------------------------

## 11. Split the folder into boekhouding and the shop

`C:\Coding\boekhouding` becomes the bookkeeping. `C:\Coding\agrolav` stays
and becomes the shop. The shop there now is the one for
deboog-uitgeverij.nl. A second shop, for agrolav.nl, comes later; it does
not exist yet and this chapter does not create it.

The local databases are not in either folder. They stay in the container
`agrolav-sql`. Both folders keep using it at `127.0.0.1,1433`.

### 11.1 Copy

Commit and push first. Back up both local databases. Stop hub, client,
balance, maaltijden, shop and admin, and close Cursor and every terminal
that is inside the folder. Windows will not copy a file that is open.

```sql
BACKUP DATABASE [agrolav]
TO DISK = N'/var/opt/mssql/backup/local_backups/agrolav.bak'
WITH INIT, COMPRESSION, CHECKSUM;

BACKUP DATABASE [webshop]
TO DISK = N'/var/opt/mssql/backup/local_backups/webshop.bak'
WITH INIT, COMPRESSION, CHECKSUM;
```

```powershell
robocopy C:\Coding\agrolav C:\Coding\boekhouding /E /COPY:DAT /R:1 /W:1
```

This copies everything, including `.git`, `.env` and the `.venv` folders.
Robocopy reports success with an exit code from 0 to 7. PowerShell prints
that as an error; the copy still worked when the code is in that range.

The two folders now hold the same git checkout of `jschins/agrolav`. Do
not commit in either of them until 11.4.

### 11.2 Take the shop out of the copy

Delete `C:\Coding\boekhouding\shop`.

The copied environments still point at `C:\Coding\agrolav`. Rebuild the
four that remain:

```powershell
cd C:\Coding\boekhouding
foreach ($app in "hub", "client", "balance", "maaltijden") {
    Remove-Item -Recurse -Force "$app\.venv"
    Push-Location $app; uv sync; Pop-Location
}
```

`node_modules` has no absolute path in it. If a frontend build fails, run
`npm ci` in that frontend.

### 11.3 Make `C:\Coding\agrolav` the shop

Move the contents of `shop` up to `C:\Coding\agrolav`, then remove the
empty `shop` directory. `shop\app` becomes `C:\Coding\agrolav\app`, and the
same for `tests`, `sql`, `catalog.json`, `pyproject.toml` and the rest.

Then delete everything that is not the shop:

| Delete | Keep |
| --- | --- |
| `hub`, `client`, `balance`, `maaltijden`, `shared` | `app`, `tests`, `sql`, `catalog.json`, `pyproject.toml`, `uv.lock`, `README.md`, `agenda.txt` and the other files that came out of `shop` |
| `documentation`, `domain`, `rooster` | `.env` |
| `AGENDA.txt`, `build-bootstrap.ps1`, `docker-compose.sqlserver.yml`, the root `README.md` | `.gitignore`, trimmed so it ignores `.venv/`, `__pycache__/` and `/.env` |
| `scripts` except the five shop scripts | `scripts\load_bestellingen.py`, `scripts\load_paper_books.py`, `scripts\json_to_csv.py`, `scripts\webheld_bestellingen.py`, `scripts\show-shop-processes.ps1` |

`docker-compose.sqlserver.yml` stays in `C:\Coding\boekhouding` only. One
compose file starts the one container. A second `up` from the shop folder
would try to create another container with the same name.

Three files look for `.env` one level above `shop`. After the move that
level is `C:\Coding`, and the file is now next to `app`. Point them at
the shop folder:

| File | Now | After the move |
| --- | --- | --- |
| `app\main.py`, `load_root_env` | `_ROOT.parent / ".env"` | `_ROOT / ".env"` |
| `app\orders.py`, `_load_root_env` | `parents[2] / ".env"` | `parents[1] / ".env"` |
| `sql\run_sql.py` | `parents[2] / ".env"` | `parents[1] / ".env"` |

The five shop scripts build paths as `<folder>\shop\...`. That directory
is gone. Point them at the folder itself.

The shop environment was built for `C:\Coding\agrolav\shop\app`. Rebuild it
from the new root:

```powershell
cd C:\Coding\agrolav
Remove-Item -Recurse -Force .venv
uv sync
```

### 11.4 Give the shop its own git repository

Chapter 12 does not do this. There the bookkeeping remote is the
existing `jschins/boekhouding`, and `jschins/agrolav` is left as it is.
The copy in 11.1 still has its remote set to `jschins/agrolav` until
12.1 points it at `jschins/boekhouding`.

`C:\Coding\agrolav` must not push to `jschins/boekhouding`. A push from
the shop folder would delete `hub`, `client`, `balance` and `maaltijden`
there. It also must not push a commit that deletes those directories to
`jschins/agrolav`, because `stichtingen` still pulls that repository.

Today the shop runs from `/opt/agrolav/shop` in the same clone as the
bookkeeping. Do not pull on `stichtingen` a commit that removes `shop/`
while the shop still runs from that directory.

On the target layout:

| Droplet | Pulls |
| --- | --- |
| `stichtingen` | `jschins/boekhouding`, once its remote is changed. Until then, `jschins/agrolav`. |
| `websites` | the shop repository. It does not pull `jschins/boekhouding`. |

### 11.5 The container

`agrolav-sql` keeps running. Its mount is `C:\SQLBackups`, which is
outside both folders. Start it with `docker start agrolav-sql`.

Compose was last run in `C:\Coding\agrolav`, and the container belongs to
project `agrolav`. From the bookkeeping folder:

```powershell
docker compose -p agrolav -f docker-compose.sqlserver.yml up -d
```

Without `-p agrolav` Compose starts a project named `boekhouding` and
fails, because the container name `agrolav-sql` is taken. Never run
`docker compose down`. That removes the container, and both local
databases with it.

### 11.6 Check

1. From `C:\Coding\boekhouding`, start hub and client and log in.
2. From `C:\Coding\agrolav`, start `shop` and open `http://127.0.0.1:9000`.
   Admin is `admin` on port 9100. Both read the `.env` in that folder.
3. `git remote -v` in the bookkeeping folder shows
   `jschins/boekhouding`. `jschins/agrolav` is unchanged.
4. A push to `jschins/boekhouding` does not reach `stichtingen` until
   that Droplet's remote is changed. Do not push a deletion of `shop/`
   to `jschins/agrolav` while the shop still runs from `/opt/agrolav/shop`.

### 11.7 The second shop

The root of `C:\Coding\agrolav` is the deboog shop: one `app`, one
`pyproject.toml`, one `catalog.json`. The shop for agrolav.nl needs its
own of each, so it will be a subfolder. The two shops share this folder's
`.env`, its git repository, and the container `agrolav-sql`.

The shop reads two databases. `WEBSHOP_DATABASE_URL` names `webshop`.
`HUB_DATABASE_URL` names `agrolav`, and the shop only reads it. On
`websites`, that second address is the private address of `stichtingen`,
port 1433, and the firewall of `stichtingen` admits `websites` on that
port. Set `WEBSHOP_DATABASE_URL` there explicitly. Without it the shop
takes `HUB_DATABASE_URL` and swaps the database name, so it looks for
`webshop` on the bookkeeping server.

------------------------------------------------------------------------

## 12. Boekhouding from `C:\Coding\boekhouding`

This chapter gets the bookkeeping working from the new folder. It does
not do the shop move in 11.3, and it does not push a commit that deletes
`shop/`.

The databases that matter are on `stichtingen` (`188.166.115.242`), in
the container `MSSQL2022`: `agrolav` for the bookkeeping and `webshop`
for the shop. The copies already on this PC are in
`C:\SQLBackups\remote_backups`. The local container `agrolav-sql` is not
used here. Do not restore into it, and do not rename it.

### 12.1 The folder

Do 11.1, the copy. Rebuild the four environments as in 11.2. Leave
`C:\Coding\agrolav` as it is, so the shop on this PC is unchanged.

Deleting `C:\Coding\boekhouding\shop` is optional and local. Do not
commit that deletion. The Droplet still runs the shop from
`/opt/agrolav/shop` in the same clone.

The site keeps running from `/opt/agrolav` on `stichtingen`. The new
folder is the copy you edit and the copy that pulls the backups.

The copy still has its remote set to `jschins/agrolav`, because `.git`
was copied with the folder. The bookkeeping remote is the existing
`jschins/boekhouding`. Point the new folder at it:

```powershell
git -C C:\Coding\boekhouding remote set-url origin git@github.com:jschins/boekhouding.git
```

`jschins/agrolav` stays as it is. `stichtingen` keeps pulling that
repository until its remote is changed. That change is not a rename.

### 12.2 The pull script, before any rename

`scripts\pull-remote-backup.ps1` does not use the folder it is run from.
The host, the user, the backup directory and the local directory are
fixed in the script:

| Setting | Value |
| --- | --- |
| Droplet | `agrolav@188.166.115.242`, port 4523 |
| Remote directory | `/opt/sql_backups/remote_backups` |
| Local directory | `C:\SQLBackups\remote_backups` |
| Databases | `agrolav` and `webshop` |
| Container | `MSSQL2022` |
| `sa` password read from | `/root/sqlserver/.env`, then `/opt/agrolav/.env` |

Run it from the new folder:

```powershell
powershell -File C:\Coding\boekhouding\scripts\pull-remote-backup.ps1
```

It writes a fresh `agrolav.bak` and `webshop.bak` on `stichtingen`,
copies them here as `agrolavYYYYMMDD_HHMM.bak` and
`webshopYYYYMMDD_HHMM.bak`, and then deletes every `.bak` on the
Droplet under `/opt/sql_backups/remote_backups`. The dated files already
in `C:\SQLBackups\remote_backups` stay.

Do this once before the rename in 12.3. That run is the last backup
under the old database name, and it shows the script works from the new
folder.

### 12.3 First rename: the database `agrolav`

This is the smallest remote rename. The Linux user, `/opt/agrolav`,
`/etc/agrolav`, the systemd units and the DNS name stay. `webshop` stays.

The script will fail after the rename until its database list is
updated. `BACKUP DATABASE [agrolav]` does not find a database of that
name. Change the database name in the script, not the login. These stay
as they are: `$RemoteUser = "agrolav"`, `chown 10001:agrolav`,
`/opt/agrolav/.env`, and the askpass file name.

In `C:\Coding\boekhouding\scripts\pull-remote-backup.ps1`:

| Place | Becomes |
| --- | --- |
| `$Databases = @("agrolav", "webshop")` | `@("boekhouding", "webshop")` |
| `for DB in agrolav webshop` | `for DB in boekhouding webshop` |
| the dated-file cleanup `agrolav[0-9]…_.bak` on the Droplet | the same pattern with `boekhouding` |
| `/tmp/agrolav.bak` in the cleanup | `/tmp/boekhouding.bak` |

On `stichtingen`, in order:

1. Stop the processes that hold the database open.

   ```bash
   sudo systemctl stop agrolav-hub agrolav-client agrolav-balance agrolav-maaltijden
   ```

   Stop the shop process as well if it is running. It reads this database.

2. Rename it. SSMS, or `sqlcmd` inside `MSSQL2022`.

   ```sql
   USE master;
   ALTER DATABASE [agrolav] SET SINGLE_USER WITH ROLLBACK IMMEDIATE;
   ALTER DATABASE [agrolav] MODIFY NAME = [boekhouding];
   ALTER DATABASE [boekhouding] SET MULTI_USER;
   ```

3. In `/opt/agrolav/.env`, change `DATABASE=agrolav` to
   `DATABASE=boekhouding` inside `HUB_DATABASE_URL` only. Leave
   `WEBSHOP_DATABASE_URL` on `webshop`. The password contains the same
   letters; do not edit `PWD=` or `MSSQL_SA_PASSWORD`.

4. Do the same `DATABASE=` change in `C:\Coding\boekhouding\.env`, so
   the PC copy matches. That file is not on the Droplet.

5. In the bookkeeping folder, change `USE agrolav` to `USE boekhouding`
   in `hub\sql`, `balance\sql` and `maaltijden\sql`. Those scripts are
   not used by the running site. They fail at the first line if the
   name is still the old one.

6. Start the processes again.

   ```bash
   sudo systemctl start agrolav-hub agrolav-client agrolav-balance agrolav-maaltijden
   ```

   Start the shop again. It reads `HUB_DATABASE_URL` from the same
   `/opt/agrolav/.env`, so the one edit points it at `boekhouding`.

7. Run the pull script from 12.2 a second time. The new files are
   `boekhoudingYYYYMMDD_HHMM.bak` and `webshopYYYYMMDD_HHMM.bak` in
   `C:\SQLBackups\remote_backups`. The older `agrolav*.bak` files there
   are the archive from before the rename. The script does not delete
   them.

Log in on `https://expenses.apsurt.nl` after step 6. A failure to open
the database is the `DATABASE=` value in `/opt/agrolav/.env`, or a
process that was not restarted.

### 12.4 Renames that wait

Each of these breaks the pull script or the running site, and none of
them is needed for 12.2 or 12.3.

| Rename | What breaks until it is updated in the same step |
| --- | --- |
| Linux user `agrolav` | SSH in the pull script, and `chown 10001:agrolav` |
| `/opt/agrolav` or `/etc/agrolav` | The `sa` password file the script reads, and every systemd unit |
| systemd units `agrolav-hub` and the other three | The restart commands, and the site until the units are reinstalled |
| `boekhouding.agrolav.nl` in the Caddyfile | The certificate and that host name |

`jschins/agrolav` is not in this list. The bookkeeping already has
`jschins/boekhouding`, set in 12.1. Renaming `jschins/agrolav` would
break the Droplet's current remote and would not give the bookkeeping
a repository it does not already have.

# DigitalOcean infrastructure setup

## 1. Current infrastructure

The DigitalOcean account currently contains two domains and one Droplet.

### Domains

  ------------------------------------------------------------------------
  Domain                   DigitalOcean DNS        Notes
                           records shown           
  ------------------------ ----------------------- -----------------------
  `apsurt.nl`              2 A / 3 NS / 1 SOA      Has two A records in
                                                   the DigitalOcean DNS
                                                   zone.

  `deboog-uitgeverij.nl`   3 NS / 1 SOA            No A records are shown
                                                   in the DigitalOcean DNS
                                                   zone.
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

-   **Registry:** SIDN (the registry for `.nl` domains).
-   **Registrar entry in RDAP:** `Domain Robot`.
-   **Registrar organisation / operator:** InterNetX GmbH (the RDAP
    record includes an InterNetX abuse contact and an address in
    Regensburg, Germany).
-   **Authoritative nameservers:** `ns1.digitalocean.com`,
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

  `stichtingen`                       Private accountancy server only
  -----------------------------------------------------------------------

Both websites will run on `websites`:

-   `apsurt.nl`
-   `deboog-uitgeverij.nl`

They will have separate website directories, web-server virtual-host
configurations, and HTTPS certificates. They can share one Droplet and
one public IP address; Nginx or Apache routes requests to the correct
website based on the requested hostname.

### Intended traffic flow

``` text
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

-   Allow public HTTP/HTTPS traffic to `websites`.
-   Restrict SSH administration to approved administrator addresses or a
    secure management VPN.
-   Do not expose accountancy application ports on `stichtingen` to the
    general internet.
-   Permit only the required traffic from approved gateway/VPN sources
    to `stichtingen`.
-   Deny other inbound traffic by default.
-   Preserve a separate, tested administrative recovery route so that a
    firewall change cannot lock out the administrator.
-   Configure trusted proxy headers carefully if the gateway passes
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

## 6. Domain `stichtingen.nl`

The decision is **Option A**:

> Register `stichtingen.nl` as a private identity for accountancy
> infrastructure, VPN and administration. Do not create a public
> accountancy website.

The domain does not need to be registered during Droplet creation. A
Droplet can be created and configured using its IP addresses first.

A domain name, a Droplet name, and a server hostname are different
things:

-   `stichtingen` is the DigitalOcean Droplet's resource name.
-   `stichtingen.nl` would be a registered internet domain.
-   A hostname such as `vpn.stichtingen.nl` would be a DNS name within
    that domain.

Register `stichtingen.nl` when ready to establish the VPN and private
service naming. Registration can be done through a domain registrar;
DigitalOcean can optionally host the DNS zone.

### Suggested naming

  -----------------------------------------------------------------------
  Name                                Intended use
  ----------------------------------- -----------------------------------
  `stichtingen.nl`                    Reserved for the accountancy
                                      infrastructure identity; no public
                                      website

  `vpn.stichtingen.nl`                VPN endpoint on the `websites`
                                      Droplet

  `admin.stichtingen.nl`              Optional private administrative
                                      name, reachable only through VPN
  -----------------------------------------------------------------------

Avoid publishing a public A record for `stichtingen.nl` that points
directly to the accountancy server. In particular, do not expose
administrative services publicly. If DNS records are created for private
services, consider split-horizon/private DNS or ensure that the records
do not reveal or enable direct access to the accountancy Droplet.

A public DNS record for `vpn.stichtingen.nl` may point to the public IP
of `websites`, because VPN clients need to find the VPN endpoint. The
VPN itself must still require cryptographic authentication.

## 7. Recommended implementation order

Proceed in stages and verify each stage before changing the next.

### Stage 1 --- Inspect `stichtingen`

Connect using SSH:

``` bash
ssh root@188.166.115.242
```

If root login is disabled, use the configured administrative username.

Run these read-only checks:

``` bash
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

-   VPC name
-   Private IPv4 address
-   Public IPv4 address

Confirm that its VPC is `default-ams3` (`10.110.0.0/20`).

### Stage 3 --- Create `websites`

Create the new Droplet with the settings in section 5. Confirm that it
has:

-   A public IPv4 address
-   A private IPv4 address in `default-ams3`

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

``` text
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

-   Restrict accountancy application ports to the required private/VPN
    sources.
-   Restrict SSH to a secure management route.
-   Deny direct public access to accountancy services.
-   Keep a tested recovery route and verify access before ending the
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

-   Do not change the `stichtingen` firewall until the new Droplet,
    private networking, VPN, and administrator access have been tested.
-   Do not disable password or SSH access until key-based access has
    been tested in a second session.
-   Do not expose database ports or accountancy application ports to the
    public internet.
-   Do not assume that a reverse proxy alone is a complete security
    boundary.
-   Keep software updated and maintain tested backups.
-   Keep private SSH keys, WireGuard private keys, passwords, API
    tokens, and recovery codes secret.
-   Make one change at a time and test it before proceeding.

------------------------------------------------------------------------

## Current status

**Decisions made:** - Two separate Droplets. - `websites` will host both
public websites. - `stichtingen` remains dedicated to accountancy. - New
Droplet size: 2 GB RAM. - New Droplet region: AMS3. - Use existing VPC
`default-ams3` if `stichtingen` is attached to it. - Accountancy access
will use a VPN. - `stichtingen.nl` is intended as a private
infrastructure identity, not a public website. - `apsurt.nl` uses Domain
Robot / InterNetX for registration and DigitalOcean nameservers for DNS.

**Next action:** inspect the Networking panel of `stichtingen` to
confirm its VPC and private IP, then create `websites` in that same VPC.
Do not change the existing accountancy server's firewall yet.

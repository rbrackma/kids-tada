# ADR-0084: HTTPS at Home with Let's Encrypt

**Date:** 2026-12-24
**Status:** **Proposed.** Nothing is built. Two things have to be tried on the NAS first (see « Test first »).

**See also:** [ADR-0075](0075-no-https-at-home-a-tunnel-instead.md) (plain `http` and a tunnel: still what applies today) ·
[ADR-0049](0049-parent-lock-and-child-reachable-surfaces.md) (the code of Admin, and the module ports still open) ·
[ADR-0083](0083-install-the-kiosk-and-admin-as-apps.md) (installing as an app)

## Context

Admin can now ask for a code. That code, like a school password, crosses the Wi-Fi in plain `http` while it is typed, and so
does the cookie that remembers a device, at every request. Somebody who records the Wi-Fi could copy them. HTTPS closes that.

**Is it possible without opening the NAS to the internet? Yes.** Let's Encrypt has two usual ways to check that a
name is yours:

- it visits the machine (HTTP-01): that needs an open port, which we don't want;
- it reads a line in the name's DNS (DNS-01): the machine is never contacted, and the name may lead to a home address such
  as `192.168.…` ([an explanation](https://community.letsencrypt.org/t/private-domains-nat-and-lets-encrypt/61362)).

**Is it easy? The certificate is, Kids-TaDa isn't ready.** The pages call ten different ports (8000 to 8006, 8008, 9999, 12345), and
a page in HTTPS may not call an address in `http`. Everything has to be behind HTTPS at once.

## Proposal

### Step 1: one address (worth it without HTTPS too)

Each app's web server passes calls on inside Docker: `/api` to the backend, `/api/school`, `/api/scans`, `/api/files` to the modules.

- The pages then call the address they came from. No other port is needed.
- **The module ports can be closed**, and the modules come under Admin's code. That is the gap ADR-0049 still has.
- The old addresses `:9999` and `:12345` stay the same for the family.

### Step 2: a name and a certificate, optional

| | Who makes the certificate | You need | Effort |
|---|---|---|---|
| **A. Synology does it** | DSM, for a free `….synology.me` name. Synology checks it through DNS for its own names ([its guide](https://synology.com/en-us/knowledgebase/tutorials/611)) | A Synology account | Clicks in DSM; DSM renews it |
| **B. A small web server in Docker** (Caddy) | Caddy, through the DNS of a domain you own | A domain, and a key to change its DNS, kept on the NAS | One more container, one key to protect |

**A first**, because this household and most readers have a Synology NAS and nothing has to be bought. DSM's reverse proxy then
leads two HTTPS addresses to ports 9999 and 12345. B is for other NAS brands.

**`http` stays available.** The wall screen may stay on it, so a certificate that wasn't renewed never blanks it.

### Step 3: small things that follow

- The code's cookie is marked « only over HTTPS ». The backend already does this when it is called over HTTPS; behind a proxy it
  must be told so.
- The guide, the FAQ and the kiosk's QR codes learn the new address.

## What to know before choosing it

- **The name is public.** Every certificate is listed in public logs. Choose a name without the family's name.
- **Renewal must work by itself.** Certificates last 90 days today; Let's Encrypt goes down to 64 days in February 2027 and 45 days in
  February 2028 ([its schedule](https://letsencrypt.org/docs/cert-lifetimes/)).
- **Some routers block it.** A Fritz!Box, for one, refuses a name that leads to a home address, until the name is added to its
  exceptions (« DNS-Rebind-Schutz »).
- **Without internet, the name may not be found.** The numeric address in `http` still works.
- **It isn't a login.** HTTPS hides what travels. Who may open Admin is the code's job.

## Test first

1. In DSM, can a `synology.me` name be registered with the NAS's **home** address, and is the certificate made with no port open?
   Reports on the internet differ.
2. Does a phone on the home Wi-Fi reach the NAS by that name, or does the router block it?

If either fails, B, or the tunnel of ADR-0075, which needs none of this.

## Rejected

- **A home-made certificate:** every device has to be told to trust it, and a family learns to tap through warnings (ADR-0075).
- **A certificate for the numeric address:** a home address belongs to nobody, so no public authority signs it.
- **Opening port 80 or 443 on the router:** it would put the NAS on the internet to protect it from the Wi-Fi.

## Consequences (if built)

- Passwords, the code and the children's data are encrypted between each phone and the NAS.
- Step 1 touches every call of Admin and the web server of both apps. It is the large part, and the useful one.
- ADR-0075 stays valid until then, and for whoever doesn't take step 2.

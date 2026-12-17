# Self-hosted MinistryPlatform behind Cloudflare

Field notes from putting a **self-hosted MinistryPlatform** (single IIS server, single public IP) behind the **Cloudflare proxy** (orange cloud). It covers two things:

1. **Protecting MP with Cloudflare's WAF and bot rules** without breaking API integrations, including the exceptions MP's SQL-style API filters need.
2. **Fixing the problem that showed up right after:** MP widget forms randomly failing with CSRF errors.

We did this in December 2026, the week Microsoft disclosed **NemesIIS (CVE-2026-142748)**, a critical, actively exploited remote code execution flaw in ASP.NET on .NET Framework. If you self-host MP, patch first, then consider a layer like this.

> **Just want the steps?** Go to **[QUICKSTART.md](QUICKSTART.md)**.

> **Not affiliated with ACS / Think Ministry / MinistryPlatform or Cloudflare.** This is one church IT team's write-up. Test in your own environment, outside service hours, with a config backup in hand.

---

## TL;DR

### Part 1: Cloudflare security rules (Cloudflare Pro)

Keep the **Cloudflare Managed Ruleset on everywhere**, including the MP APIs; it carries the CVE rules (NemesIIS among them). Only for MP's three API paths (`/ministryplatformapi/`, `/mp/api/` for the Platform UI, and `/widgets/api/`), matched case-insensitively:

- **Skip Super Bot Fight Mode**, because integrations can't solve challenges.
- **Skip specific Managed Ruleset SQLi rules** (we skip 32, starting with `SQLi - IS NULL`), because MP filters like `Email_Address IS NOT NULL` look like SQL injection. Also skip `XSS, HTML Injection - Base Tag`, which blocked file uploads.
- **Skip the OWASP Core Ruleset**, because several SQL-like conditions add up to `949110: Inbound Anomaly Score Exceeded`.

Also add a **Compression Rule** (Rules, not Security) with the same paths, set to **Disable compression**. Some integrations can't read compressed responses and fail with `invalid character '\x1f'`.

Then lock the origin firewall to Cloudflare's IP ranges. Details: [docs/05](docs/05-cloudflare-security-rules.md) and [docs/06](docs/06-cloudflare-other-settings.md).

### Part 2: The widget CSRF problem

**Symptom:** After enabling the Cloudflare proxy, people filling out MP widget forms (event registration, custom forms, group inquiries, serve sign-ups) intermittently got *"There was an error creating your registration"* / *"Something went wrong"*. Behind the scenes, `/widgets/Api/*` POSTs returned **403** with `SecondaryStatusCode: "CSRF"`.

**Cause:** The widgets app ties its CSRF token to the **client IP**. Behind Cloudflare, IIS sees a *Cloudflare* IP, not the visitor's. Cloudflare reuses a connection for bursts of requests, but after an idle gap (like a person filling out a form) it may open a new connection to your origin from a **different Cloudflare IP**. The token was issued to IP A, the submit arrives from IP B, and the token is rejected.

**Fix (two parts, both required):**

1. Tell the widgets app (ASP.NET Core, in-process) to trust forwarded headers by adding one line to `widgets\web.config`:

   ```xml
   <environmentVariable name="ASPNETCORE_FORWARDEDHEADERS_ENABLED" value="true" />
   ```

2. **Lock your origin firewall so only Cloudflare's IP ranges can reach the MP server on 443.** Step 1 makes the app trust `X-Forwarded-For` from *any* sender, so it is only safe when nobody can reach IIS without going through Cloudflare.

**What did *not* fix it:** an IIS URL Rewrite rule that sets `REMOTE_ADDR` from `CF-Connecting-IP`. That is the common advice for IIS behind Cloudflare, but the widgets app is ASP.NET Core running in-process and ignores it. The rule is harmless and we left it in place, but it has to be updated or removed if the proxy ever changes. See [docs/04-what-didnt-work.md](docs/04-what-didnt-work.md).

---

## Contents

| Doc | What's in it |
|---|---|
| [01 – Symptoms and diagnosis](docs/01-symptoms-and-diagnosis.md) | What users saw, what the logs showed, and how we proved it was the Cloudflare IP changing |
| [02 – The fix: forwarded headers for the widgets app](docs/02-fix-widgets-forwarded-headers.md) | Step-by-step `web.config` change for people who don't live in IIS |
| [03 – Lock the origin to Cloudflare](docs/03-origin-lockdown.md) | Firewall lockdown, pre-flight checks, and logging the real visitor IP |
| [04 – What didn't work](docs/04-what-didnt-work.md) | URL Rewrite / `REMOTE_ADDR`, Cloudflare session affinity, and other dead ends |
| [05 – Cloudflare security rules](docs/05-cloudflare-security-rules.md) | WAF, Super Bot Fight Mode and OWASP setup for MP, the API exceptions, NemesIIS, troubleshooting blocked API calls |
| [06 – Other Cloudflare settings](docs/06-cloudflare-other-settings.md) | Disabling compression for the API (the `\x1f` error), caching and APO, SSL mode, debugging |
| [07 – Open questions and gotchas](docs/07-open-questions.md) | App restarts invalidating tokens, `ASPNETCORE_ENVIRONMENT`, secrets in IIS logs |
| [QUICKSTART.md](QUICKSTART.md) | The whole setup as one page of steps, no commentary |
| [CHECKLIST.md](CHECKLIST.md) | Short checklist, including what to re-check after every MP upgrade |

| Tool | What it does |
|---|---|
| [scripts/csrf-idle-test.js](scripts/csrf-idle-test.js) | Browser-console test that holds a CSRF token through idle gaps. Fails before the fix, passes after |
| [scripts/iis_csrf_report.py](scripts/iis_csrf_report.py) | Reads an IIS W3C log and reports widget POST outcomes by "token and submit came through the same / different Cloudflare IP" |
| [config/widgets-web.config.example](config/widgets-web.config.example) | Example of where the line goes in `widgets\web.config` |

---

## Environment this was tested on

- MinistryPlatform, **self-hosted**, single Windows/IIS server, single public IP
- Widgets app at `/widgets` (`PortalComponents.dll`, ASP.NET Core, `hostingModel="InProcess"`)
- Cloudflare **Pro** plan, proxy (orange cloud) on the MP hostname, firewall at the network perimeter
- Front-end error monitoring with GlitchTip (Sentry-compatible), which is how the problem was first spotted

If MinistryPlatform hosts your instance for you, most of this doesn't apply: you don't control the origin, its load balancer or its `web.config`. Talk to MP support before proxying a hosted instance through Cloudflare.

## Results

On the day we diagnosed it, before the fix, one IIS log showed (excluding our own testing):

| Endpoint | 200 | 403 |
|---|---|---|
| `CustomFormApi/PostFormData` | 105 | **187** |
| `GroupsApi/Inquire` | 2 | **8** |
| `EventsApi/CheckAvailability` (runs before registration) | 4 | **7** |
| `OpportunitiesApi/Respond` | 1 | **3** |
| `HouseholdApi/GetHousehold` | 6 | 2 |

After the fix, a held token was accepted across a Cloudflare IP change every time (73 of 73 test POSTs passed CSRF, including 4 that deliberately crossed IPs), and real visitors completed paid registrations with tokens issued through one Cloudflare IP and submitted through another. The only failures afterward were in the ~30 seconds after the app restarted (see [07](docs/07-open-questions.md)).

## Contributing

Corrections and confirmations from other self-hosted MP churches are welcome, especially on the open questions in [docs/07](docs/07-open-questions.md) and any other WAF false positives your integrations hit. Please open an issue with your MP version and what you saw.

# Self-hosted MinistryPlatform behind Cloudflare

How one church IT team put a **self-hosted MinistryPlatform** server (single IIS server, single public IP) behind the **Cloudflare proxy**: the WAF and bot rules that protect it without breaking API integrations, the fix for the widget errors that showed up afterward, and the order to do it all in.

We did this in December 2026, the week Microsoft disclosed **NemesIIS (CVE-2026-142748)**, a critical, actively exploited remote code execution flaw in ASP.NET on .NET Framework. If you self-host MP, patch first, then consider a layer like this.

> **Just want the steps?** Go to **[QUICKSTART.md](QUICKSTART.md)**.

> **Not affiliated with ACS / Think Ministry / MinistryPlatform or Cloudflare.** Test in your own environment, with backups and a rollback plan.

---

## How the project goes

| Phase | What happens | Live traffic affected? |
|---|---|---|
| **1. Before you start** | Patch, inventory what connects to MP, back up, add an IIS log field, check the certificate | No |
| **2. Build the Cloudflare rules** | WAF and bot protections, exceptions for MP's paths, compression rule, Rocket Loader off | No; rules only apply once traffic is proxied |
| **3. Cutover** | Orange cloud → confirm → widgets fix → firewall lockdown | Yes; one short window |
| **4. Verify** | Test the API, integrations, Platform UI and widgets; run the scripts; watch Security Events | — |

Most of the work happens in phases 1 and 2, days ahead, so the cutover itself is four steps.

## What you'll need to know

**Cloudflare's WAF blocks MP's API out of the box.** The MP REST API takes SQL-style filters like `Email_Address IS NOT NULL`, and the Platform UI and website widgets send similar data. Cloudflare reads that as SQL injection. We keep the **Managed Ruleset on everywhere** (it carries the CVE rules, NemesIIS included) and skip only specific rules, plus Super Bot Fight Mode, on three API paths: `/ministryplatformapi/`, `/mp/api/` and `/widgets/api/`. The OWASP ruleset is skipped on those paths and on the rest of `/mp/`.

**MP reports can break too.** The OWASP ruleset challenged the scripts and images MP's report viewer loads in the background, so reports didn't load. Skipping OWASP for all of `/mp/` fixed it. We also turned off Cloudflare's **Rocket Loader**, which rewrites the report viewer's scripts.

**Some integrations can't read compressed responses.** They fail with `invalid character '\x1f'` (SecureGive did, for us). A compression rule turns compression off for the same paths.

**Website widget forms break intermittently behind Cloudflare** unless you make one change to the widgets app's `web.config`. People see *"There was an error creating your registration"*; the widget API returns 403 with `SecondaryStatusCode: "CSRF"`. The widgets app ties its token to the visitor's IP, and behind Cloudflare it sees Cloudflare's IPs, which change partway through filling out a form. Setting `ASPNETCORE_FORWARDEDHEADERS_ENABLED` to `true` fixes it. The common IIS URL Rewrite fix does not.

**That fix is only safe with the firewall locked to Cloudflare's IP ranges**, which you should do anyway so nobody can bypass Cloudflare. It also changes how you roll back: reopen the firewall *before* grey-clouding, or MP goes down.

## Contents

| | |
|---|---|
| [QUICKSTART.md](QUICKSTART.md) | The whole project as one page of steps, no commentary |
| [01 – Before you start](docs/01-before-you-start.md) | Patching, inventory of what connects to MP, backups, IIS log field, certificate, planning the window |
| [02 – Cloudflare security rules](docs/02-cloudflare-security-rules.md) | WAF, Super Bot Fight Mode and OWASP setup, the path exceptions and skip list, NemesIIS |
| [03 – Other Cloudflare settings](docs/03-cloudflare-other-settings.md) | Compression rule (the `\x1f` error), Rocket Loader, caching, APO |
| [04 – Cutover](docs/04-cutover.md) | Orange cloud, widgets fix, firewall lockdown, optional URL Rewrite rule, **rollback** |
| [05 – Verify and troubleshoot](docs/05-verify-and-troubleshoot.md) | Test lists, both scripts, troubleshooting by symptom, ongoing maintenance |
| [06 – Background: the widget CSRF problem](docs/06-background-widget-csrf.md) | How we diagnosed it, why the fix works, what didn't work |
| [07 – Open questions](docs/07-open-questions.md) | App restarts invalidating tokens, `ASPNETCORE_ENVIRONMENT`, secrets in IIS logs |

| Tool | What it does |
|---|---|
| [scripts/csrf-idle-test.js](scripts/csrf-idle-test.js) | Browser-console test that holds a widget CSRF token through idle gaps. Fails without the widgets fix, passes with it |
| [scripts/iis_csrf_report.py](scripts/iis_csrf_report.py) | Reads an IIS log and reports widget POST outcomes by "token and submit came through the same / different Cloudflare IP", plus any non-Cloudflare client IPs |
| [config/widgets-web.config.example](config/widgets-web.config.example) | Where the line goes in `widgets\web.config` |

## Environment this was tested on

- MinistryPlatform, **self-hosted**, single Windows/IIS server, single public IP
- Widgets app at `/widgets` (`PortalComponents.dll`, ASP.NET Core, `hostingModel="InProcess"`)
- Cloudflare **Pro**, firewall at the network perimeter
- Front-end error monitoring with GlitchTip (Sentry-compatible), which is how the widget problem was first spotted

If MinistryPlatform hosts your instance for you, most of this doesn't apply: you don't control the origin, its firewall or its `web.config`. Talk to MP support before proxying a hosted instance through Cloudflare.

## Contributing

Corrections and confirmations from other self-hosted MP churches are welcome, especially on the [open questions](docs/07-open-questions.md) and any other WAF false positives your integrations hit. Please open an issue with your MP version and what you saw.

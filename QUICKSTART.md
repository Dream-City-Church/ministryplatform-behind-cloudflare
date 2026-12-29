# Quickstart: self-hosted MinistryPlatform behind Cloudflare

Just the steps, in the order you do them. Each heading links to the doc with the reasons.

Tested with Cloudflare **Pro**, self-hosted MP on a single IIS server.

---

## Phase 1: Before you start (days ahead, no effect on live traffic) — [docs/01](docs/01-before-you-start.md)

- [ ] Install current Windows Server and .NET Framework security updates, including the Dec 8, 2026 fix for **CVE-2026-142748 (NemesIIS)**. Reboot.
- [ ] Inventory everything that connects to MP: integrations, sync jobs, Azure, check-in kiosks and print service, staff on the LAN. Each must use the **hostname**, not the IP.
- [ ] Review a day of IIS logs for client IPs you can't explain.
- [ ] Remove or change other DNS records that point at the MP server's IP.
- [ ] Back up: `appcmd add backup "before-cloudflare"`, `widgets\web.config` → `web.config.bak`, and your current firewall rule.
- [ ] Add the IIS log field: MP site → **Logging** → **Select Fields…** → **Add Field…** → name `CF-Connecting-IP`, type **Request Header**, source `CF-Connecting-IP` → OK → OK → **Apply**.
- [ ] Confirm the origin has a valid public certificate. Set Cloudflare **SSL/TLS** to **Full (strict)**.
- [ ] Pick a quiet cutover window and tell integration owners.

## Phase 2: Build the Cloudflare rules (before cutover; no effect until the orange cloud) — [docs/02](docs/02-cloudflare-security-rules.md), [docs/03](docs/03-cloudflare-other-settings.md)

**Protections on:** Managed Ruleset · OWASP Core Ruleset · Super Bot Fight Mode · Browser Integrity Check · DDoS · Rate limiting.

**The bot, managed rules and compression rules below use this expression.** The OWASP exception uses a wider one. Replace the hostname with yours in both.

```
(http.host eq "your.ministryplatform.host" and (starts_with(lower(http.request.uri.path), "/ministryplatformapi/") or starts_with(lower(http.request.uri.path), "/mp/api/") or starts_with(lower(http.request.uri.path), "/widgets/api/")))
```

- [ ] **Custom rule** `MinistryPlatform API - Bot Protection Bypass` → **Skip** → ✅ All Super Bot Fight Mode rules. Nothing else.
- [ ] **Managed rules exception** `MinistryPlatform API - Managed Rule Exceptions` → **Skip** → **specific rules only**, never the whole Managed Ruleset. Start with `SQLi - IS NULL`; add others only when Security Events shows them blocking legitimate calls. Our full list:

  `SQLi - IS NULL` · `SQLi - AND LIKE` · `SQLi - LIKE 2` · `SQLi - LIKE 3` · `SQLi - Comparison - Body` · `SQLi - Equation` (×2) · `SQLi - Equation - Body` · `SQLi - AND/OR Digit Operator Digit` (×2) · `SQLi - AND/OR Digit Operator Digit - Body` · `SQLi - WHERE a=a ORDER BY` · `SQLi - String Function` (×2) · `SQLi - Convert Function` · `SQLi - ORD and ASCII` · `SQLi - ORD and ASCII - Body` · `SQLi - SELECT Expression` · `SQLi - SELECT Expression - Body` · `SQLi - Sub Query` (×2) · `SQLi - UNION in MSSQL` · `SQLi - UNION in MSSQL - Body` · `SQLi - UNION - 2` · `SQLi - UNION - 3` · `SQLi - ORDER/GROUP BY` · `SQLi - String Concatenation - Body` (×2) · `SQLi - Common Patterns - Body` · `SQLi - Common Payloads` · `SQLi - Generic` · `SQLi - Keyword + SubExpress + Comment` · `XSS, HTML Injection - Base Tag` (file uploads)

  (×2) means two separate rules share that name. Skip each by ID.
- [ ] **Managed rules exception** `MinistryPlatform API - OWASP Exception` → **Skip** → ✅ Cloudflare OWASP Core Ruleset. Leave Cloudflare Managed Ruleset unchecked. This one covers **all of `/mp/`**, not just `/mp/api/`, or MP reports can fail to load:

  ```
  (http.host eq "your.ministryplatform.host" and (starts_with(lower(http.request.uri.path), "/ministryplatformapi/") or starts_with(lower(http.request.uri.path), "/mp/") or starts_with(lower(http.request.uri.path), "/widgets/api/")))
  ```
- [ ] **Compression rule** (under **Rules → Compression Rules**, not Security) `MinistryPlatform API - Disable Compression` → **Disable compression**. Prevents `invalid character '\x1f'` errors in some integrations (for us, SecureGive).
- [ ] **Configuration rule** (under **Rules**) `MinistryPlatform - Disable Rocket Loader` → expression `(http.host eq "your.ministryplatform.host")` → **Rocket Loader: Off**. Skip this if Rocket Loader is already off for the whole zone.
- [ ] Make sure no **Cache Rule** applies to the MP hostname.

## Phase 3: Cutover (one sitting, in this order) — [docs/04](docs/04-cutover.md)

1. [ ] Set the MP hostname's DNS record to **Proxied** (orange cloud).
2. [ ] Wait a minute, then check the IIS log: new `c-ip` values are Cloudflare addresses and `CF-Connecting-IP` shows real visitors. Load an MP page and a widget page.
3. [ ] IIS Manager → MP site → right-click **widgets** → **Explore**. Open `web.config` in Notepad (**Run as administrator**). Inside `<environmentVariables>`, add:
   ```xml
   <environmentVariable name="ASPNETCORE_FORWARDEDHEADERS_ENABLED" value="true" />
   ```
   Save (the widgets app restarts). Load a widget page.
4. [ ] **Immediately:** on the perimeter firewall, allow inbound 443 (and 80, if used) to the MP server **only** from Cloudflare's ranges: <https://www.cloudflare.com/ips/> (IPv4 and IPv6).
5. [ ] Check the IIS log: only Cloudflare, `127.0.0.1` and internal addresses from here on.

**Rollback, in this order:** restore the old firewall rule → grey-cloud the hostname → restore `widgets\web.config.bak` and remove any IIS URL Rewrite rule for `CF-Connecting-IP`. Grey-clouding first takes MP down.

## Phase 4: Verify — [docs/05](docs/05-verify-and-troubleshoot.md)

**Same day:**
- [ ] **REST API:** get a token, read `/ministryplatformapi/tables/`, filter with `IS NULL` / `AND` / `OR`, use `$select` / `$orderby`, create and update a record, upload a file.
- [ ] **Every integration and scheduled job** runs.
- [ ] **Platform UI:** filtered page views, search, save a record.
- [ ] **Reports**, in a private window: run one, change a parameter, go to page 2, export to PDF.
- [ ] **Website widgets**, anonymous and signed in: event registration, custom form, group inquiry, serve sign-up.
- [ ] Run [`scripts/csrf-idle-test.js`](scripts/csrf-idle-test.js) in the browser console on your MP hostname. Every line should say `ok`.
- [ ] Watch **Security → Events** for blocks on legitimate traffic. Add the narrowest exception for each.

**Next day:**
- [ ] Run [`scripts/iis_csrf_report.py`](scripts/iis_csrf_report.py) on the IIS log: no `DIFFERENT-CF-IP 403` rows, no unexpected client IPs.
- [ ] Widget CSRF errors have stopped in your error monitoring.

## Ongoing — [docs/05](docs/05-verify-and-troubleshoot.md#ongoing)

**After every MP upgrade:** `widgets\web.config` still has `ASPNETCORE_FORWARDEDHEADERS_ENABLED`; the `CF-Connecting-IP` log field is still there; run `csrf-idle-test.js`.

**Every few months:** compare Cloudflare's IP ranges with your firewall rule; review Security Events; trim managed-rule skips you no longer need.

**If the proxy ever changes:** follow the rollback order above.

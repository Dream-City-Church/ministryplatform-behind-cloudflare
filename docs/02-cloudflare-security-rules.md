# 02 – Cloudflare security rules for MinistryPlatform

**Tested with:** Cloudflare **Pro**.
**Goal:** protect MinistryPlatform from known vulnerabilities, malicious requests and automated attacks without breaking legitimate API integrations.

This is the WAF and bot configuration we set up when we first put MP behind Cloudflare. The short version: **keep the Cloudflare Managed Ruleset on everything, and make narrow exceptions for MP's paths.** Most cover only the API paths. The OWASP exception also covers the rest of the Platform UI, because MP's reports need it.

**Build all of this before cutover.** These rules only apply to traffic that goes through Cloudflare, so they have no effect on MP until you turn on the orange cloud in [04](04-cutover.md). If your website is already on Cloudflare in the same zone, the zone-wide settings in step 1 already apply to it.

> Dashboard names move around. Depending on when you read this, rules may be under **Security → WAF** or the newer **Security → Security rules**. Rule names, features and navigation also differ by plan.

---

## Why this matters right now: NemesIIS (CVE-2026-142748)

On December 8, 2026, Microsoft disclosed **CVE-2026-142748 ("NemesIIS")**, a critical (CVSS 9.8) unauthenticated remote code execution flaw in the ASP.NET runtime compilation pipeline of .NET Framework. A crafted URL path can inject code during ASP.NET dynamic compilation. CISA added it to its Known Exploited Vulnerabilities catalog on December 9, and large-scale exploitation attempts were reported within days.

Self-hosted MP runs on IIS and ASP.NET, so this applies to us. Cloudflare's **Managed Ruleset** (and its Free Managed Ruleset) includes a rule for it, *Code Injection - Anomalous URL Path*, that blocks by default.

**Cloudflare is a compensating control, not a fix.** Install Microsoft's December 8 .NET Framework security updates on the MP server and reboot. The Cloudflare rule buys time and adds a layer; it doesn't patch the server.

This is the main reason the Managed Ruleset must stay on for the MP API path, even while other protections are excluded there.

---

## 1. Turn on the protections

| Feature | Setting |
|---|---|
| Cloudflare Managed Ruleset | **Enabled** everywhere, including the API |
| OWASP Core Ruleset | Enabled, **with an exception for the API and Platform UI** (step 4) |
| Super Bot Fight Mode | Enabled, **with an API exception** (step 2) |
| Browser Integrity Check | Enabled, unless testing shows problems |
| DDoS protection | Enabled |
| Rate limiting | Enabled, with thresholds that fit your traffic |

---

## 2. Skip Super Bot Fight Mode for the MP API

MP integrations (sync jobs, Azure Functions and Logic Apps, third-party apps) call the API automatically and can't complete browser challenges.

Create a **custom rule**:

- **Name:** `MinistryPlatform API - Bot Protection Bypass`
- **Expression** (steps 2 and 3 use this one; the OWASP exception in step 4 is wider):
  ```
  (http.host eq "your.ministryplatform.host"
   and (starts_with(lower(http.request.uri.path), "/ministryplatformapi/")
     or starts_with(lower(http.request.uri.path), "/mp/api/")
     or starts_with(lower(http.request.uri.path), "/widgets/api/")))
  ```
- **Action:** Skip
  - ✅ **All Super Bot Fight Mode rules**
  - ❌ All managed rules
  - ❌ All rate limiting rules
  - ❌ All remaining custom rules

Replace `your.ministryplatform.host` with your MP hostname.

**What the three paths are:**

| Path | What calls it | How it's authenticated |
|---|---|---|
| `/ministryplatformapi/` | The MP REST API: integrations, sync jobs, Azure Functions, third-party apps | OAuth bearer token |
| `/mp/api/` | The MP web app itself (the staff Platform UI) calling its own API from the browser | The staff member's sign-in session |
| `/widgets/api/` | The stock MP widgets on your website: event registration, custom forms, group inquiries, serve sign-ups | Mostly **anonymous**; signed-in visitors add a widget token |

All three send SQL-style filters or free-text form data that Cloudflare can mistake for an attack, so all three need the exceptions.

`lower()` makes the match case-insensitive. Without it, a request to `/MinistryPlatformAPI/...` or `/widgets/Api/...` (the casing the stock widgets actually use) would miss the exception.

**Note:** the standard (free) **Bot Fight Mode can't be skipped** with a custom rule. Super Bot Fight Mode, which comes with Pro and up, can. On a Free plan, leave Bot Fight Mode off for a zone that serves MP integrations.

---

## 3. Managed Ruleset exceptions for the MP API

The MP REST API takes SQL-style filter expressions, for example:

```
$filter=Email_Address IS NOT NULL AND Contact_Status_ID = 1
$filter=Display_Name LIKE 'Smith%'
$select=Contact_ID, UPPER(Last_Name) AS Last
```

To the Managed Ruleset that looks like SQL injection, so legitimate integration traffic got blocked. We started with `SQLi - IS NULL` and added rules as blocks showed up in **Security → Events**.

Create **one managed rules exception** scoped to the API path:

- **Name:** `MinistryPlatform API - Managed Rule Exceptions`
- **Expression:** the same three-path expression as step 2
- **Action:** Skip **only the specific rules** listed below. Pick them by rule ID from the blocked requests in Security Events, or search by name in the exception editor.

**Do not** skip or disable the whole Cloudflare Managed Ruleset. The CVE rules (including the NemesIIS rule above) and every rule not listed here must stay active on the API.

### Rules we currently skip on the MP API paths

Cloudflare has several rules with the same name. Usually one checks the URL and query string and another checks the request body (the ones marked *Body*), and some names appear twice as separate rules with different IDs. List each one you skip by ID.

| Group | Rules skipped |
|---|---|
| `IS NULL` / `LIKE` | `SQLi - IS NULL`, `SQLi - AND LIKE`, `SQLi - LIKE 2`, `SQLi - LIKE 3` |
| Comparisons and boolean logic | `SQLi - Comparison - Body`, `SQLi - Equation` (×2), `SQLi - Equation - Body`, `SQLi - AND/OR Digit Operator Digit` (×2), `SQLi - AND/OR Digit Operator Digit - Body`, `SQLi - WHERE a=a ORDER BY` |
| Functions | `SQLi - String Function` (×2), `SQLi - Convert Function`, `SQLi - ORD and ASCII`, `SQLi - ORD and ASCII - Body` |
| `SELECT`, sub-queries, `UNION` | `SQLi - SELECT Expression`, `SQLi - SELECT Expression - Body`, `SQLi - Sub Query` (×2), `SQLi - UNION in MSSQL`, `SQLi - UNION in MSSQL - Body`, `SQLi - UNION - 2`, `SQLi - UNION - 3` |
| Sorting and grouping | `SQLi - ORDER/GROUP BY` |
| String concatenation | `SQLi - String Concatenation - Body` (×2) |
| Generic patterns | `SQLi - Common Patterns - Body`, `SQLi - Common Payloads`, `SQLi - Generic`, `SQLi - Keyword + SubExpress + Comment` |
| File uploads | `XSS, HTML Injection - Base Tag` |

**About this list:**

- **Not every rule here has been proven necessary.** Several caused many blocks early on. Others were added ahead of time because they match patterns that legitimate API calls are likely to contain (`$select` expressions, `$orderby`, `$groupby`, string functions, stored-procedure calls with SQL-like parameters). If you're starting fresh, begin with `SQLi - IS NULL` and add rules only as Security Events shows legitimate calls being blocked.
- **`XSS, HTML Injection - Base Tag`** blocked some legitimate file uploads to MP. It has nothing to do with SQL filters.
- Taken together, this turns off most of Cloudflare's SQL injection checks on these paths. That's a bigger trade-off on some paths than others:
  - `/ministryplatformapi/` needs an OAuth token for nearly everything.
  - `/mp/api/` needs a staff sign-in.
  - `/widgets/api/` takes **anonymous submissions from the public internet**. Form fields hold free text people type ("Tom & Jerry's", "and/or", quotes, numbers), which is probably why SQLi rules fire there, but it also means public form posts reach MP without Cloudflare's SQL injection checks. MP's own input handling is the protection on that path. If you can, test whether the widgets path needs the full list or only a few rules, and give it its own narrower exception.
- Keep the list under review.

### Trimming the list on Cloudflare Pro

On Enterprise you'd override these rules to **Log** for the API path and watch which ones still match. The Log action isn't available on Pro, so:

1. **Check Security Events history** for the API path from before each exception existed. Rules that never fired on legitimate traffic are candidates to remove.
2. **Remove exceptions in small batches** during a quiet window, run the checks in [05](05-verify-and-troubleshoot.md#test-the-mp-api-paths) plus a pass of every integration and sync job, and watch Security Events. Put back any rule that blocks legitimate calls.

### Untested idea: only skip for authenticated REST API calls

Most of the risk on `/ministryplatformapi/` is unauthenticated probing. Legitimate REST API calls carry an `Authorization: Bearer ...` header, so you could split that path into its own exception that also requires the header, keeping the full SQLi ruleset active for anyone without one:

```
(http.host eq "your.ministryplatform.host"
 and starts_with(lower(http.request.uri.path), "/ministryplatformapi/")
 and any(lower(http.request.headers.names[*])[*] == "authorization"))
```

Caveats:

- **This only works for `/ministryplatformapi/`.** Don't add the header condition to `/mp/api/` (the Platform UI authenticates with its session, not that header) or `/widgets/api/` (mostly anonymous). Those two would need their own exception without it.
- It only checks that the header is **present**, not that the token is valid; an attacker can add a fake one. It still filters out casual scanners.
- Make sure your OAuth token request still works. It usually has no `Authorization: Bearer` header (its body shouldn't trip SQLi rules, but confirm in Security Events).

Similarly, the `XSS, HTML Injection - Base Tag` skip could be narrowed to the paths and methods that actually upload files (`POST`/`PUT`) instead of all three API paths.

## 4. Skip the OWASP Core Ruleset for the MP API and Platform UI

### API calls

Legitimate API calls also triggered:

```
949110: Inbound Anomaly Score Exceeded
```

The OWASP ruleset scores each request, and a query with several SQL-like conditions (`IS NULL`, `AND`, `OR`, comparisons) adds up points until it crosses the threshold and gets a Managed Challenge. An API client can't solve a challenge, so the integration fails.

### Reports

We first limited this exception to the three API paths. Later, MP reports stopped loading, with **403** responses in the browser's Network tab. Security Events showed the OWASP anomaly score challenging files the report viewer loads in the background:

- `/mp/Reserved.ReportViewerWebControl.axd` (the report viewer's scripts, styles, icons and exports)
- `/mp/WebResource.axd` (an ASP.NET script)

These are normal parts of ASP.NET and the Microsoft report viewer. A browser can't complete a challenge on a script or image request, so the report never appears.

Adding the first path only moved the problem to the second. Report pages also load `/mp/ScriptResource.axd` and post large encoded forms, so rather than keep adding paths one at a time, we widened the exception to all of `/mp/`.

### The exception

Rather than maintain a long list of individual OWASP exceptions, we excluded the OWASP Core Ruleset from these paths:

- **Name:** `MinistryPlatform API - OWASP Exception`
- **Expression:** like step 2, but with `/mp/` instead of `/mp/api/`:
  ```
  (http.host eq "your.ministryplatform.host"
   and (starts_with(lower(http.request.uri.path), "/ministryplatformapi/")
     or starts_with(lower(http.request.uri.path), "/mp/")
     or starts_with(lower(http.request.uri.path), "/widgets/api/")))
  ```
- **Action:** Skip
  - ✅ **Cloudflare OWASP Core Ruleset**
  - ❌ Cloudflare Managed Ruleset

**Use the wider `/mp/` path only in this exception.** Keep the Super Bot Fight Mode and Managed Ruleset exceptions on `/mp/api/`, so the rest of the Platform UI keeps those protections.

**Result:** integrations and reports run without OWASP challenges, and all of these paths still get the Managed Ruleset's exploit and CVE protection. Cloudflare's own documentation says the OWASP Core Ruleset is prone to false positives and adds only marginal benefit on top of the Managed Ruleset, so the trade-off is small.

If reports still don't load, check [Rocket Loader](03-cloudflare-other-settings.md#turn-off-rocket-loader-for-mp).

---

## 5. Also add the compression and Rocket Loader rules

These aren't security rules, so they're under **Rules** instead. The compression rule uses the expression from step 2; the Rocket Loader rule covers the whole MP hostname. See [03](03-cloudflare-other-settings.md).

---

## Final configuration

| Protection | Website (everything else) | MP API paths (`/ministryplatformapi/`, `/mp/api/`, `/widgets/api/`) | Rest of `/mp/` (Platform UI, reports) |
|---|---|---|---|
| Cloudflare Managed Ruleset | ✅ Enabled | ✅ Enabled | ✅ Enabled |
| CVE rules (e.g. NemesIIS) | ✅ Enabled | ✅ Enabled | ✅ Enabled |
| Specific SQLi rules + `XSS, HTML Injection - Base Tag` ([list](#rules-we-currently-skip-on-the-mp-api-paths)) | ✅ Enabled | ❌ Excluded | ✅ Enabled |
| OWASP Core Ruleset | ✅ Enabled | ❌ Excluded | ❌ Excluded |
| Super Bot Fight Mode | ✅ Enabled | ❌ Excluded | ✅ Enabled |
| DDoS protection | ✅ Enabled | ✅ Enabled | ✅ Enabled |
| Rate limiting | ✅ Enabled | ✅ Enabled | ✅ Enabled |
| Browser Integrity Check | ✅ Enabled | ⚠️ Test and adjust | ✅ Enabled |

## Things to keep in mind

- These exceptions were tested on **one** MP deployment. Your integrations may hit other false positives.
- Keep exceptions scoped to **specific paths**, never the whole hostname. Only the OWASP exception covers all of `/mp/`; the rest of the Platform UI keeps the full Managed Ruleset and Super Bot Fight Mode.
- Review Security Events periodically, especially after Cloudflare publishes managed-rule updates.
- Testing these rules and troubleshooting blocked calls: [05 – Verify and troubleshoot](05-verify-and-troubleshoot.md).

## Suggestions we haven't tested yet

These aren't part of the tested setup above, but are worth considering:

- **Other non-browser MP paths.** Check-in kiosks and the check-in print service (`/checkin/...`) are also automated clients. We haven't seen them challenged, but if Security Events show challenges there, add those paths to the Super Bot Fight Mode skip rule only. The check-in print service in particular is an unattended client.
- **Rate limits.** Set thresholds with your heaviest legitimate traffic in mind: registration rushes when an event opens, and sync jobs that page through large tables.

## Next

[03 – Other Cloudflare settings](03-cloudflare-other-settings.md): compression, Rocket Loader, caching and APO.

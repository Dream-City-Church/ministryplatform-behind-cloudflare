# 05 – Cloudflare security rules for MinistryPlatform

**Tested with:** Cloudflare **Pro**.
**Goal:** protect MinistryPlatform from known vulnerabilities, malicious requests and automated attacks without breaking legitimate API integrations.

This is the WAF and bot configuration we set up when we first put MP behind Cloudflare. The short version: **keep the Cloudflare Managed Ruleset on everything, and make narrow exceptions for the MP API path only.**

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
| OWASP Core Ruleset | Enabled, **with an API exception** (step 4) |
| Super Bot Fight Mode | Enabled, **with an API exception** (step 2) |
| Browser Integrity Check | Enabled, unless testing shows problems |
| DDoS protection | Enabled |
| Rate limiting | Enabled, with thresholds that fit your traffic |

---

## 2. Skip Super Bot Fight Mode for the MP API

MP integrations (sync jobs, Azure Functions and Logic Apps, third-party apps) call the API automatically and can't complete browser challenges.

Create a **custom rule**:

- **Name:** `MinistryPlatform API - Bot Protection Bypass`
- **Expression** (we use the same one for every exception on this page):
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
2. **Remove exceptions in small batches** during a quiet window, run the checks in [section 5](#5-verify) plus a pass of every integration and sync job, and watch Security Events. Put back any rule that blocks legitimate calls.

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

## 4. Skip the OWASP Core Ruleset for the MP API

Legitimate API calls also triggered:

```
949110: Inbound Anomaly Score Exceeded
```

The OWASP ruleset scores each request, and a query with several SQL-like conditions (`IS NULL`, `AND`, `OR`, comparisons) adds up points until it crosses the threshold and gets a Managed Challenge. An API client can't solve a challenge, so the integration fails.

Rather than maintain a long list of individual OWASP exceptions, we excluded the OWASP Core Ruleset from the API path:

- **Name:** `MinistryPlatform API - OWASP Exception`
- **Expression:** the same three-path expression as step 2
- **Action:** Skip
  - ✅ **Cloudflare OWASP Core Ruleset**
  - ❌ Cloudflare Managed Ruleset

**Result:** integrations run their queries without OWASP challenges, and the API still gets the Managed Ruleset's exploit and CVE protection. Cloudflare's own documentation says the OWASP Core Ruleset is prone to false positives and adds only marginal benefit on top of the Managed Ruleset, so the trade-off is small.

---

## 5. Verify

After creating the exceptions, test the common API operations:

- [ ] Authentication and token retrieval (if your install's OAuth endpoint lives outside the three paths, check Security Events for it)
- [ ] Reading records through `/ministryplatformapi/tables/`
- [ ] Filters with `IS NULL` and `IS NOT NULL`
- [ ] Filters with several `AND` / `OR` conditions
- [ ] Creating and updating records
- [ ] File uploads
- [ ] `$select`, `$orderby` and `$groupby` with functions and expressions
- [ ] Each existing third-party integration and scheduled job
- [ ] In the Platform UI: page views with filters, searches, advanced search, and saving records (`/mp/api/`)
- [ ] On the website: an event registration, a custom form, a group inquiry and a serve sign-up, both anonymous and signed in (`/widgets/api/`)

### Troubleshooting

If an API call returns **Cloudflare HTML instead of JSON**:

1. Open **Security → Events**.
2. Find the request by its **Cloudflare Ray ID** (in the response's `cf-ray` header or on the block page).
3. Note which rule and which security feature acted.
4. Decide whether the request was legitimate.
5. If it was, create the **narrowest** exception that fixes it.

| What you see | Likely cause |
|---|---|
| *Sorry, you have been blocked* | WAF managed rule or custom security rule (on a file upload, check `XSS, HTML Injection - Base Tag`) |
| *Just a moment...* | Cloudflare challenge (bot or OWASP) |
| `949110: Inbound Anomaly Score Exceeded` in Events | OWASP anomaly threshold |
| An `SQLi - ...` rule in Events | Managed Ruleset false positive on an API filter |
| Integration error `invalid character '\x1f'` (JSON, not HTML) | Not a security rule: the client can't read compressed responses. See [06](06-cloudflare-other-settings.md#turn-off-compression-for-the-api-paths) |

Avoid blanket bypasses just to make an integration work.

---

## 6. Protect the origin

Cloudflare can't protect traffic that doesn't go through it. See [03 – Lock the origin to Cloudflare](03-origin-lockdown.md). Also:

- Restrict admin access (RDP, management ports) to VPN or trusted networks.
- Make sure no other DNS record (old `A` records, `mail.`, `ftp.`, `direct.`) exposes the origin IP.
- Consider **Authenticated Origin Pulls** (mTLS from Cloudflare to your origin).
- Keep Windows Server, IIS and .NET Framework patched.

---

## Final configuration

| Protection | Website (everything else) | MP API paths (`/ministryplatformapi/`, `/mp/api/`, `/widgets/api/`) |
|---|---|---|
| Cloudflare Managed Ruleset | ✅ Enabled | ✅ Enabled |
| CVE rules (e.g. NemesIIS) | ✅ Enabled | ✅ Enabled |
| Specific SQLi rules + `XSS, HTML Injection - Base Tag` ([list](#rules-we-currently-skip-on-the-mp-api-paths)) | ✅ Enabled | ❌ Excluded |
| OWASP Core Ruleset | ✅ Enabled | ❌ Excluded |
| Super Bot Fight Mode | ✅ Enabled | ❌ Excluded |
| DDoS protection | ✅ Enabled | ✅ Enabled |
| Rate limiting | ✅ Enabled | ✅ Enabled |
| Browser Integrity Check | ✅ Enabled | ⚠️ Test and adjust |

## Things to keep in mind

- These exceptions were tested on **one** MP deployment. Your integrations may hit other false positives.
- Keep exceptions scoped to the **API paths**, never the whole hostname. Note that this leaves the MP sign-in pages, static files and the rest of the Platform UI fully protected.
- Review Security Events periodically, especially after Cloudflare publishes managed-rule updates.

## Suggestions we haven't tested yet

These aren't part of the tested setup above, but are worth considering:

- **Other non-browser MP paths.** Check-in kiosks and the check-in print service (`/checkin/...`) are also automated clients. We haven't seen them challenged, but if Security Events show challenges there, add those paths to the Super Bot Fight Mode skip rule only. The check-in print service in particular is an unattended client.
- **Rate limits.** Set thresholds with your heaviest legitimate traffic in mind: registration rushes when an event opens, and sync jobs that page through large tables.

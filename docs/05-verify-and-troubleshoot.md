# 05 – Verify and troubleshoot

Start right after cutover. Some checks need a day of real traffic.

## Same day

### Test the MP API paths

**REST API (`/ministryplatformapi/`)**, from a tool like Postman or one of your own integrations:

- [ ] Authentication and token retrieval (if your install's OAuth endpoint lives outside the three paths in [02](02-cloudflare-security-rules.md#2-skip-super-bot-fight-mode-for-the-mp-api), check Security Events for it)
- [ ] Reading records through `/ministryplatformapi/tables/`
- [ ] Filters with `IS NULL` and `IS NOT NULL`
- [ ] Filters with several `AND` / `OR` conditions
- [ ] `$select`, `$orderby` and `$groupby` with functions and expressions
- [ ] Creating and updating records
- [ ] File uploads

**Integrations:**

- [ ] Every third-party integration and scheduled sync job runs. Ask their owners to watch for errors over the next day.

**Platform UI (`/mp/api/`):**

- [ ] Page views with filters, searches, advanced search, and saving a record

**Reports (`/mp/`)**, in a private window so you aren't testing with cached scripts:

- [ ] Run a report, change a parameter, go to page 2, and export to PDF

**Website widgets (`/widgets/api/`)**, both anonymous and signed in:

- [ ] An event registration, a custom form, a group inquiry and a serve sign-up

### Run the widget CSRF test

[`scripts/csrf-idle-test.js`](../scripts/csrf-idle-test.js) holds one widget security token for about 5 minutes through idle gaps, the pattern that fails without the [04](04-cutover.md#step-3-fix-the-widgets-apps-view-of-the-visitor-ip) fix.

1. In your browser, open any page on your MP hostname, for example `https://your.ministryplatform.host/widgets/Home/CSRFToken`.
2. Open the developer tools console, paste the script, and press Enter.
3. After about 5 minutes it prints a summary. Every line should say `ok`. Any `CSRF` means the widgets fix isn't working.

It only makes read-only, signed-out calls and changes no data.

A short test can stay on a single Cloudflare IP the whole time and prove nothing (that fooled us once). Check the IIS log for your test's time window: your test POSTs should arrive through **more than one** `c-ip`.

### Watch Cloudflare Security Events

For the first few hours, keep **Security → Events** open, filtered to the MP hostname. Look for blocks or challenges on legitimate traffic and add the narrowest exception that fixes each (see [troubleshooting](#troubleshooting) below).

## Next day

### Run the IIS log report

[`scripts/iis_csrf_report.py`](../scripts/iis_csrf_report.py) reads a day's IIS log and counts widget POSTs by whether the visitor's token and their form submit came through the same Cloudflare IP or different ones.

```
python iis_csrf_report.py u_ex261218.log --list-403
```

Look for:

- **No `DIFFERENT-CF-IP 403` rows.** That line is the widgets bug. If it appears, the [04](04-cutover.md#step-3-fix-the-widgets-apps-view-of-the-visitor-ip) fix isn't in effect.
- **No unexpected client IPs** in the "not a Cloudflare address" section. Only `127.0.0.1` and your internal addresses should appear.

It needs Python 3.8 or later and the `CF-Connecting-IP` log field. It never prints query strings, because some MP services put credentials in them (see [07](07-open-questions.md#secrets-in-iis-logs)).

### Check your error monitoring

If you use front-end error monitoring (we use GlitchTip), widget errors with `SecondaryStatusCode: "CSRF"` should stop.

---

## Troubleshooting

### An API call returns Cloudflare HTML instead of JSON

1. Open **Security → Events**.
2. Find the request by its **Cloudflare Ray ID** (the response's `cf-ray` header, or shown on the block page).
3. Note which rule and which security feature acted.
4. Decide whether the request was legitimate.
5. If it was, create the **narrowest** exception that fixes it. Avoid blanket bypasses.

| What you see | Likely cause |
|---|---|
| *Sorry, you have been blocked* | WAF managed rule or custom security rule (on a file upload, check `XSS, HTML Injection - Base Tag`) |
| *Just a moment...* | Cloudflare challenge (bot or OWASP) |
| `949110: Inbound Anomaly Score Exceeded` in Events | OWASP anomaly threshold; check the OWASP exception in [02](02-cloudflare-security-rules.md#4-skip-the-owasp-core-ruleset-for-the-mp-api-and-platform-ui) |
| An `SQLi - ...` rule in Events | Managed Ruleset false positive on an API filter; see the skip list in [02](02-cloudflare-security-rules.md#3-managed-ruleset-exceptions-for-the-mp-api) |

### MP reports don't load

Open the browser's **Network** tab and run the report again.

| What you see | Fix |
|---|---|
| **403** on `/mp/Reserved.ReportViewerWebControl.axd`, `/mp/WebResource.axd` or another `/mp/` file, with a *Just a moment...* response | Confirm OWASP is the cause in Security Events, then check that the OWASP exception covers `/mp/`, not just `/mp/api/` ([02](02-cloudflare-security-rules.md#4-skip-the-owasp-core-ruleset-for-the-mp-api-and-platform-ui)) |
| `rocket-loader.min.js` errors in the console | Turn off Rocket Loader for the MP hostname ([03](03-cloudflare-other-settings.md#turn-off-rocket-loader-for-mp)), then look for a 403 underneath |

### An integration fails with `invalid character '\x1f'`

This isn't a Cloudflare block: the client can't read compressed responses. Check that the compression rule in [03](03-cloudflare-other-settings.md#turn-off-compression-for-the-api-paths) is deployed and that the integration's path matches it.

### Widget forms fail with "There was an error creating your registration"

Check the browser's Network tab or your error monitoring for a 403 with `SecondaryStatusCode: "CSRF"`:

- **Right after a restart or app pool recycle:** expected for people mid-form; a reload fixes it (see [07](07-open-questions.md#app-restarts-invalidate-in-progress-tokens)).
- **Ongoing:** the widgets fix isn't in effect. Check that `ASPNETCORE_FORWARDEDHEADERS_ENABLED` is still in `widgets\web.config`; an MP upgrade can overwrite it.

If the response is a Cloudflare page instead, it's a WAF or bot rule; see the first section.

### Something stopped working right after the firewall lockdown

It's probably connecting to the server's IP directly instead of through Cloudflare. Find it in the IIS log (a `c-ip` that isn't Cloudflare, just before the lockdown), then point it at the hostname. If you need MP back immediately, restore the old firewall rule; see [rollback](04-cutover.md#rollback).

### Handy checks

- `https://your.ministryplatform.host/cdn-cgi/trace` shows which Cloudflare data center (`colo`) served you and whether you connected over IPv4 or IPv6.
- In the browser's Network tab, `cf-cache-status` on MP requests should never be `HIT`, and `cf-ray` gives you the Ray ID for Security Events.

---

## Ongoing

**After every MP upgrade:**

- [ ] `widgets\web.config` still has `ASPNETCORE_FORWARDEDHEADERS_ENABLED` = `true`
- [ ] The `CF-Connecting-IP` log field is still there
- [ ] Run `scripts/csrf-idle-test.js`

**Every few months:**

- [ ] Compare Cloudflare's IP ranges with your firewall rule
- [ ] Review Security Events for the MP hostname, especially after Cloudflare managed-rule updates
- [ ] Trim managed-rule skips you no longer need ([02](02-cloudflare-security-rules.md#trimming-the-list-on-cloudflare-pro))

**If you ever change or remove the proxy:** follow the [rollback order](04-cutover.md#rollback).

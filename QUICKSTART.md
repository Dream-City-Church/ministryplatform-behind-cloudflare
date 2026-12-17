# Quickstart: self-hosted MinistryPlatform behind Cloudflare

Just the steps. For the reasons behind each one, see the [docs](README.md#contents).

Tested with Cloudflare **Pro**, self-hosted MP on a single IIS server. Do the server changes at a quiet time.

---

## 1. Patch the server

- [ ] Install current Windows Server and .NET Framework security updates on the MP server, including the Dec 8, 2026 fix for **CVE-2026-142748 (NemesIIS)**. Reboot.

## 2. Proxy MP through Cloudflare

- [ ] Set the MP hostname's DNS record to **Proxied** (orange cloud).
- [ ] **SSL/TLS** mode: **Full (strict)**.
- [ ] Remove or grey-cloud any other DNS record that points at the MP server's IP.
- [ ] Make sure no **Cache Rule** applies to the MP hostname. Spot-check MP requests in the browser's Network tab: `cf-cache-status` should never be `HIT`.

## 3. Turn on protections

- [ ] Cloudflare Managed Ruleset: **on**
- [ ] OWASP Core Ruleset: **on**
- [ ] Super Bot Fight Mode: **on**
- [ ] Browser Integrity Check: **on**
- [ ] DDoS protection: **on**
- [ ] Rate limiting: **on**, with thresholds that fit your traffic

## 4. Add rules for MP's API paths

All four use this expression. Replace the hostname with yours.

```
(http.host eq "your.ministryplatform.host" and (starts_with(lower(http.request.uri.path), "/ministryplatformapi/") or starts_with(lower(http.request.uri.path), "/mp/api/") or starts_with(lower(http.request.uri.path), "/widgets/api/")))
```

**4a. Custom rule:** `MinistryPlatform API - Bot Protection Bypass`
- Action: **Skip** → ✅ All Super Bot Fight Mode rules. Leave everything else unchecked.

**4b. Managed rules exception:** `MinistryPlatform API - Managed Rule Exceptions`
- Action: **Skip** → **specific rules only**. Never the whole Managed Ruleset.
- Start with `SQLi - IS NULL`. Add others only when Security Events shows them blocking legitimate calls. Our full list:

  `SQLi - IS NULL` · `SQLi - AND LIKE` · `SQLi - LIKE 2` · `SQLi - LIKE 3` · `SQLi - Comparison - Body` · `SQLi - Equation` (×2) · `SQLi - Equation - Body` · `SQLi - AND/OR Digit Operator Digit` (×2) · `SQLi - AND/OR Digit Operator Digit - Body` · `SQLi - WHERE a=a ORDER BY` · `SQLi - String Function` (×2) · `SQLi - Convert Function` · `SQLi - ORD and ASCII` · `SQLi - ORD and ASCII - Body` · `SQLi - SELECT Expression` · `SQLi - SELECT Expression - Body` · `SQLi - Sub Query` (×2) · `SQLi - UNION in MSSQL` · `SQLi - UNION in MSSQL - Body` · `SQLi - UNION - 2` · `SQLi - UNION - 3` · `SQLi - ORDER/GROUP BY` · `SQLi - String Concatenation - Body` (×2) · `SQLi - Common Patterns - Body` · `SQLi - Common Payloads` · `SQLi - Generic` · `SQLi - Keyword + SubExpress + Comment` · `XSS, HTML Injection - Base Tag` (file uploads)

  (×2) means two separate rules share that name. Skip each by ID.

**4c. Managed rules exception:** `MinistryPlatform API - OWASP Exception`
- Action: **Skip** → ✅ Cloudflare OWASP Core Ruleset. Leave Cloudflare Managed Ruleset unchecked.

**4d. Compression rule** (under **Rules → Compression Rules**, not Security): `MinistryPlatform API - Disable Compression`
- Action: **Disable compression**. Fixes integrations that fail with `invalid character '\x1f'` (for us, SecureGive).

## 5. Log the real visitor IP in IIS

- [ ] IIS Manager → your **MP site** → **Logging** → **Select Fields…** → **Add Field…**
  - Field name: `CF-Connecting-IP` · Source type: **Request Header** · Source: `CF-Connecting-IP`
- [ ] **OK** → **OK** → **Apply**

## 6. Fix widget CSRF errors

- [ ] IIS Manager → MP site → right-click **widgets** → **Explore**.
- [ ] Copy `web.config` to `web.config.bak`.
- [ ] Open `web.config` in Notepad (**Run as administrator**). Inside `<environmentVariables>`, add:
  ```xml
  <environmentVariable name="ASPNETCORE_FORWARDEDHEADERS_ENABLED" value="true" />
  ```
- [ ] Save. The widgets app restarts, so widget pages error for a few seconds.
- [ ] Load a widget page and confirm it works.

**Do step 7 now too.** Step 6 is only safe once the firewall blocks everything except Cloudflare.

## 7. Lock the origin to Cloudflare

- [ ] Check a day of IIS logs for anything that reaches the server without Cloudflare (integrations by IP, off-site kiosks). Move them to the hostname first.
- [ ] On the perimeter firewall, allow inbound 443 (and 80, if used) to the MP server **only** from Cloudflare's ranges: <https://www.cloudflare.com/ips/> (IPv4 and IPv6).
- [ ] Keep RDP and management access on VPN or internal networks only.

## 8. Verify

- [ ] **REST API:** sign in for a token, read through `/ministryplatformapi/tables/`, filter with `IS NULL` / `AND` / `OR`, use `$select` / `$orderby`, create and update a record, upload a file.
- [ ] **Every integration and scheduled job** runs.
- [ ] **Platform UI:** filtered page views, search, save a record.
- [ ] **Website widgets**, anonymous and signed in: event registration, custom form, group inquiry, serve sign-up.
- [ ] Run [`scripts/csrf-idle-test.js`](scripts/csrf-idle-test.js) in the browser console on your MP hostname. Everything should say `ok`.
- [ ] Next day: run [`scripts/iis_csrf_report.py`](scripts/iis_csrf_report.py) on the IIS log. No `DIFFERENT-CF-IP 403` rows, and no non-Cloudflare client IPs except `127.0.0.1` and your internal addresses.

**If an API call returns Cloudflare HTML instead of JSON:** Security → Events → find the Ray ID → see which rule fired → add the narrowest exception.

**If an integration fails with `invalid character '\x1f'`:** check that the compression rule (4d) is deployed and matches the path the integration calls.

## After every MP upgrade

- [ ] `widgets\web.config` still has `ASPNETCORE_FORWARDEDHEADERS_ENABLED` = `true`.
- [ ] The `CF-Connecting-IP` log field is still there.
- [ ] Run `scripts/csrf-idle-test.js`.

## If you ever change or remove the proxy

- [ ] Remove or update any IIS URL Rewrite rule that sets `REMOTE_ADDR` from `CF-Connecting-IP`, and re-evaluate the step 6 `web.config` line. Both trust forwarded headers, which is only safe while nothing but your proxy can reach the server.

## Every few months

- [ ] Compare Cloudflare's IP ranges with your firewall rule.
- [ ] Review Security Events for the MP hostname. Remove managed-rule skips you no longer need.

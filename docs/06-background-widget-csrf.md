# 06 – Background: why the widgets fix is needed

You don't need this page to deploy; the fix is step 3 of [04 – Cutover](04-cutover.md). This is how we found the problem, why the fix works, and what we tried first. It's here for anyone searching for the same error, and for understanding the fix well enough to troubleshoot it.

**In one paragraph:** the MP widgets app ties its CSRF security token to the visitor's IP. Behind Cloudflare, IIS sees a Cloudflare IP instead of the visitor's. Cloudflare reuses a connection for quick bursts of requests, but after an idle gap (like someone filling out a form) it may connect from a different Cloudflare IP. The token was issued to IP A, the form is submitted from IP B, and MP rejects it.

## What people saw

Within a week of turning on the Cloudflare proxy for the MP hostname:

- Event registrations failing at **Complete Registration** with *"There was an error creating your registration"*.
- Generic *"Something went wrong"* on custom forms, group inquiries and serve sign-ups.
- It was intermittent. The same person could succeed on a reload, and staff testing quickly could rarely reproduce it.

Front-end error monitoring (GlitchTip) showed the real error: widget API calls such as `HouseholdApi/GetHousehold` returning **403** with this in the response body:

```json
{ "SecondaryStatusCode": "CSRF" }
```

Before Cloudflare, that error appeared about once a month. In the first week behind Cloudflare it appeared several times a day.

## How the widget CSRF flow works

Useful to know when you're reading logs:

1. On page load the widget calls `GET /widgets/Home/CSRFToken`, which returns `{ token, expiresAfterUtc }`. The expiry is about 30 minutes out.
2. The widget keeps that token in `sessionStorage` (key `mpp-widgets_CSRFToken`) and reuses it until it expires.
3. Every widget POST to `/widgets/Api/...` sends it in an `x-csrf-token` header.
4. If the token is rejected you get a 403 with `SecondaryStatusCode: "CSRF"`.

The widget only fetches a new token when its stored copy *expires*, so a token that the server stops accepting partway through its 30 minutes keeps failing until the visitor reloads.

**Handy test endpoint:** an *unauthenticated* POST to `/widgets/Api/HouseholdApi/GetHousehold` with a valid token returns **401** (CSRF passed, you're just not signed in). With a rejected token it returns **403 / CSRF**. It's read-only, so it's a safe way to test.

## Theories we ruled out

| Theory | Why it was ruled out |
|---|---|
| Cloudflare caching the token or API responses | `cf-cache-status` showed nothing cached on the MP hostname |
| Cloudflare WAF / bot challenge blocking POSTs | No blocks or challenges in Cloudflare's events for these requests; the 403 body came from MP, not Cloudflare |
| Token simply expiring | Tokens failed 30 seconds to 2 minutes after being issued, well inside their 30-minute expiry, and then sometimes started passing again |
| Tied to the signed-in user | Failures happened the same way signed in and anonymous |
| Multiple MP servers behind a load balancer | We self-host on one server and one IP |
| Multiple IIS worker processes for the widgets app pool | Worth checking (*Advanced Settings → Maximum Worker Processes* should be 1), but it wouldn't explain why the problem started the day Cloudflare went on |

## The pattern that gave it away

Testing in a signed-in browser with one held token:

- **40 POSTs in quick succession all passed.**
- The same token **failed after an idle gap** of 30 seconds to a couple of minutes.
- A fresh token fetched at that moment passed immediately.
- After failing, the held token sometimes **started passing again** a minute later.

A token that is valid, then invalid, then valid again, and that only fails after a pause, points to the request arriving from somewhere different each time.

## Confirming it in the IIS log

Add the real visitor IP to your IIS log first (see [01](01-before-you-start.md#5-log-the-real-visitor-ip)), so you can group requests by visitor even though `c-ip` is a Cloudflare address.

Then, for each visitor (`CF-Connecting-IP`), compare the `c-ip` of their `CSRFToken` GET with the `c-ip` of each later widget POST:

| Time (UTC) | Request | `c-ip` (Cloudflare) | Status |
|---|---|---|---|
| 20:01:27 | Token fetched | 104.23.x.x | 200 |
| 20:02:48–53 | POSTs with that token | 104.23.x.x | **200** ×8 |
| 20:05:00–06 | Same token after idle gap | 172.69.x.x | **403** ×13 |
| 20:05:18 | Fresh token fetched | 172.69.x.x | 200 |
| +30s | POST | **104.23.x.x** | **403** |
| +60s → +150s | POSTs | 172.69.x.x | 200 ×6 |

Every success came through the Cloudflare IP that issued the token. Every failure came through a different one. That's the whole bug.

[`scripts/iis_csrf_report.py`](../scripts/iis_csrf_report.py) does this comparison for a whole log file.

## Why idle gaps matter

Cloudflare keeps connections to your origin open and reuses them for bursts of requests, so a quick sequence of requests usually comes from one Cloudflare IP. After a pause, Cloudflare may use or open a connection from a different edge IP. People filling out a registration form pause before clicking submit, so they hit this far more often than anyone testing quickly.

## Why the fix works

The widgets app (`PortalComponents.dll`) is **ASP.NET Core hosted in-process** in IIS. It reads the client IP straight from the connection, which behind Cloudflare is a Cloudflare IP.

ASP.NET Core has a built-in switch for apps behind a proxy: the environment variable `ASPNETCORE_FORWARDEDHEADERS_ENABLED`. When it's `true`, the app:

- reads the client IP from `X-Forwarded-For` and the scheme from `X-Forwarded-Proto` (Cloudflare sends both), and
- clears the default "known proxies" lists, so it accepts those headers whatever IP the request came from. Microsoft documents this for cloud setups where the proxy's IPs change over time, which is exactly the Cloudflare situation.

It uses the **last** address in `X-Forwarded-For`. Cloudflare appends the address it received the request from, so even if a visitor sends a fake `X-Forwarded-For`, the last entry is the real one, as long as Cloudflare is the only way in. That's why the firewall lockdown has to go with it.

After the change, the CSRF check sees the same visitor IP no matter which Cloudflare IP the request arrives on.

### What we saw after the fix

On the day we diagnosed it, before the fix, one IIS log showed (excluding our own testing):

| Endpoint | 200 | 403 |
|---|---|---|
| `CustomFormApi/PostFormData` | 105 | **187** |
| `GroupsApi/Inquire` | 2 | **8** |
| `EventsApi/CheckAvailability` (runs before registration) | 4 | **7** |
| `OpportunitiesApi/Respond` | 1 | **3** |
| `HouseholdApi/GetHousehold` | 6 | 2 |

After the fix, a held token was accepted across a Cloudflare IP change every time (73 of 73 test POSTs passed CSRF, including 4 that deliberately crossed IPs), and real visitors completed paid registrations with tokens issued through one Cloudflare IP and submitted through another. The only failures afterward were in the ~30 seconds after the app restarted (see [07](07-open-questions.md#app-restarts-invalidate-in-progress-tokens)).

## What didn't fix it

### IIS URL Rewrite: set `REMOTE_ADDR` from `CF-Connecting-IP`

This is the standard advice for IIS behind Cloudflare, and we tried it first (the rule is in [04](04-cutover.md#optional-the-iis-url-rewrite-rule)).

**Result:** no effect on the widgets CSRF failures. About 20 minutes after we applied it, a real visitor failed in exactly the same way: token through one Cloudflare IP, submit through another, 403.

**Why:** the widgets app is ASP.NET Core running **in-process** (`hostingModel="InProcess"`). It gets the client IP from the connection, not from the `REMOTE_ADDR` server variable that URL Rewrite changes. Classic ASP.NET (`System.Web`) apps on the same server may well respect the rule, but the widgets app doesn't.

**Lesson:** our first quick browser test after this change "passed" because every request happened to go through one Cloudflare IP. Always confirm in the IIS log that a test actually crossed Cloudflare IPs before you call something fixed.

We left the rule in place. It's harmless, but it has to be removed or updated if the proxy ever changes (see [rollback](04-cutover.md#rollback)).

### Cloudflare session affinity ("sticky sessions")

Cloudflare Load Balancing has session affinity (cookie, or IP-based cookie), but it chooses among **origins you define in a pool**. With one origin server there's nothing to choose between, and it doesn't control which Cloudflare edge IP connects to your origin. It doesn't help here, and it's a paid add-on.

### Grey-clouding the MP hostname

Setting the MP DNS record to *DNS only* makes the problem go away because Cloudflare is no longer in the path. If Cloudflare is protecting your IIS server from known vulnerabilities, that isn't an option.

### A client-side workaround (not needed)

Before the server fix, we considered a small script on event and form pages that shortens the widget's stored token lifetime (so it fetches a fresh one right before submit), plus a fetch wrapper that retries once on a CSRF 403. It would work without touching the server, but it's fragile, has to be on every page with a widget, and doesn't help the other MP apps. We didn't need it once the server fix worked.

# 01 – Symptoms and diagnosis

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

Add the real visitor IP to your IIS log first (see [03](03-origin-lockdown.md#log-the-real-visitor-ip)), so you can group requests by visitor even though `c-ip` is a Cloudflare address.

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

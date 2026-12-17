# 07 – Open questions and gotchas

Things we noticed along the way that aren't resolved yet. If you know the answers for self-hosted MP, please open an issue.

## App restarts invalidate in-progress tokens

Right after the widgets app restarted (from the cutover `web.config` change), anyone holding a token issued **before** the restart got one CSRF 403 until they reloaded the page. Three real requests failed this way in the first 30 seconds.

That means **every restart or app pool recycle** causes a short burst of failures for people mid-form. IIS recycles app pools every 1,740 minutes (29 hours) by default, so this can happen at random times of day.

What we know and don't:

- It suggests the keys the widgets app uses to sign its tokens don't survive a restart. ASP.NET Core keeps its Data Protection keys in memory only, unless they're persisted somewhere (for IIS, usually by enabling the app pool's **Load User Profile** setting or by configuring a key store). **We haven't confirmed how MP's widgets app handles this.**
- **Question for MP support:** how should self-hosted installs keep the widgets app's keys across restarts?
- **Meanwhile:** consider scheduling app pool recycles for a quiet time (e.g. 3 am) instead of the default fixed interval.

## `ASPNETCORE_ENVIRONMENT=Development` in production

Our `widgets\web.config` shipped with:

```xml
<environmentVariable name="ASPNETCORE_ENVIRONMENT" value="Development" />
<environmentVariable name="COMPLUS_ForceENC" value="1" />
```

In `Development`, ASP.NET Core apps usually show detailed error pages with stack traces, which is information disclosure on a public server. A malformed token got a 500 response during our testing, which might be related.

**We have not changed it.** The app may load an `appsettings.Development.json` from the same folder, and switching to `Production` could change behavior. **Question for MP support:** is `Production` the supported value for self-hosted installs? Check whether yours has the same setting.

## Secrets in IIS logs

The MP check-in print service polls a URL with its **password in the query string** (`/checkin/PrintService/GetQueueItem?...password=...`). IIS writes the full query string to every log line, so that password is in plain text in every day's log.

- Treat IIS log files as sensitive. Remove the query string or the password before sharing logs with anyone, including vendors and AI tools.
- Consider whether that print service account has more access than it needs.

## IIS changes are easy to lose

The widgets fix lives in a file MP owns, and an upgrade can overwrite it. See the after-upgrade checks in [05](05-verify-and-troubleshoot.md#ongoing). It's worth asking MP support whether there's a supported place for `ASPNETCORE_FORWARDEDHEADERS_ENABLED` that survives upgrades.

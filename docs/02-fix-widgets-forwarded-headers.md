# 02 – The fix: forwarded headers for the widgets app

> **Do [03 – Lock the origin to Cloudflare](03-origin-lockdown.md) as part of this change, not later.** This setting makes the widgets app believe whatever client IP the `X-Forwarded-For` header says. That's only safe when every request to the server has come through Cloudflare.

## Why this works

The widgets app (`PortalComponents.dll`) is **ASP.NET Core hosted in-process** in IIS. It reads the client IP straight from the connection, which behind Cloudflare is a Cloudflare IP.

ASP.NET Core has a built-in switch for apps behind a proxy: the environment variable `ASPNETCORE_FORWARDEDHEADERS_ENABLED`. When it's `true`, the app:

- reads the client IP from `X-Forwarded-For` and the scheme from `X-Forwarded-Proto` (Cloudflare sends both), and
- clears the default "known proxies" lists, so it accepts those headers whatever IP the request came from. Microsoft documents this for cloud setups where the proxy's IPs change over time, which is exactly the Cloudflare situation.

It uses the **last** address in `X-Forwarded-For`. Cloudflare appends the address it received the request from, so even if a visitor sends a fake `X-Forwarded-For`, the last entry is the real one, as long as Cloudflare is the only way in.

After the change, the CSRF check sees the same visitor IP no matter which Cloudflare IP the request arrives on.

## Steps

Plan on about 10 minutes, at a quiet time. **Saving the file restarts the widgets app**, so widget pages throw errors for a few seconds and anyone mid-form will need to reload (see [07](07-open-questions.md#app-restarts-invalidate-in-progress-tokens)).

1. **RDP to the MP server.**
2. **Find the widgets folder.** In IIS Manager, expand your MP site, right-click the **widgets** application, and choose **Explore**.
3. **Back up the config.** Copy `web.config` to `web.config.bak` in the same folder.
4. **Confirm this is the right kind of app.** Open `web.config` and look for:
   ```xml
   <aspNetCore processPath="dotnet" arguments=".\PortalComponents.dll" ... hostingModel="InProcess" ...>
   ```
   If you see `hostingModel="InProcess"` (or no `hostingModel` attribute, which defaults to in-process on current ASP.NET Core), this fix applies.
5. **Edit as Administrator.** Open Notepad with *Run as administrator*, then open `web.config`.
6. **Add one line** inside `<environmentVariables>`, next to the existing `ASPNETCORE_*` entries:
   ```xml
   <environmentVariable name="ASPNETCORE_FORWARDEDHEADERS_ENABLED" value="true" />
   ```
   See [`config/widgets-web.config.example`](../config/widgets-web.config.example) for the full context.
7. **Save.** The widgets app restarts on its own.
8. **Check a widget page** (an event registration page is a good one) and make sure it loads.

**To undo:** copy `web.config.bak` back over `web.config`.

## Verify

- **In the browser:** run [`scripts/csrf-idle-test.js`](../scripts/csrf-idle-test.js) from the browser console on your MP hostname. It holds one token for about 5 minutes through idle gaps. Before the fix it fails within a couple of minutes. After the fix every attempt should pass.
  - A short browser test can stay on a single Cloudflare IP the whole time and prove nothing (that fooled us once). Confirm with the IIS log that your test POSTs arrived through **more than one** `c-ip`.
- **In the IIS log:** after some real traffic, run [`scripts/iis_csrf_report.py`](../scripts/iis_csrf_report.py). Requests where the token and the POST came through **different** Cloudflare IPs should now return 200/401, not 403.
- **In your error monitoring:** `SecondaryStatusCode: "CSRF"` 403s should stop.

## This change can be lost in an MP upgrade

MP upgrades can replace the widgets folder, including `web.config`. Add this line to your post-upgrade checklist (see [CHECKLIST.md](../CHECKLIST.md)). It's also worth asking MP support whether there's a supported place for this setting that survives upgrades.

## Alternatives we considered

- **Client-side workaround:** a small script on your event and form pages that shortens the widget's stored token lifetime (so it fetches a fresh one right before submit), plus a fetch wrapper that retries once on a CSRF 403. This would work without touching the server, but it's fragile, has to be on every page with a widget, and doesn't help the other MP apps. We didn't need it once the server fix worked.
- **Grey-clouding the MP hostname** (DNS only). It fixes the problem by removing Cloudflare, which defeats the purpose if Cloudflare is your protection for IIS.

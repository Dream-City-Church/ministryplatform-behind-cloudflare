# 04 – Cutover

The only part of the project that changes live traffic. Do it in one sitting, in this order, during the window you planned in [01](01-before-you-start.md#7-plan-the-cutover-window). Plan on about an hour, including watching afterward.

**Before you begin:** [01 – Before you start](01-before-you-start.md) is done, and the rules in [02](02-cloudflare-security-rules.md) and [03](03-cloudflare-other-settings.md) are built.

| Step | What | Why it's in this order |
|---|---|---|
| 1 | Turn on the orange cloud | Starts sending traffic through Cloudflare |
| 2 | Confirm traffic arrives from Cloudflare | Don't change anything else until this is true |
| 3 | Widgets `web.config` fix | Earlier, direct visitors could fake their IP. Later, widget forms fail in the meantime |
| 4 | Lock the firewall to Cloudflare | Last, because it's the step most likely to cut something off |

---

## Step 1: Turn on the orange cloud

In Cloudflare **DNS**, set the MP hostname's record to **Proxied** (orange cloud).

## Step 2: Confirm traffic arrives from Cloudflare

Wait a minute or two, then open today's IIS log on the MP server:

- New requests should have **Cloudflare addresses** in the `c-ip` column (they start with `104.`, `172.64`–`172.71`, `162.158`, `141.101`, `108.162`, `173.245`, `188.114` and so on; the full list is at <https://www.cloudflare.com/ips/>).
- The `CF-Connecting-IP` column you added in [01](01-before-you-start.md#5-log-the-real-visitor-ip) should now show real visitor addresses instead of `-`.
- Load an MP page and a widget page yourself to make sure they work.

If requests still come straight from visitors, DNS hasn't caught up yet. Wait before going on.

## Step 3: Fix the widgets app's view of the visitor IP

**Why:** without this, MP's website widgets (event registration, custom forms, group inquiries, serve sign-ups) intermittently fail with *"There was an error creating your registration"* or *"Something went wrong"*. The widgets app ties its security token to the visitor's IP. Behind Cloudflare it sees Cloudflare's IP instead, and that changes partway through filling out a form. The full story is in [06](06-background-widget-csrf.md).

The widgets app is ASP.NET Core, and one environment variable tells it to read the real visitor IP from the `X-Forwarded-For` header that Cloudflare sends.

1. IIS Manager → MP site → right-click **widgets** → **Explore**. (You backed up `web.config` in [01](01-before-you-start.md#4-back-up).)
2. Open `web.config` and confirm it's an in-process ASP.NET Core app: look for `hostingModel="InProcess"` on the `<aspNetCore … arguments=".\PortalComponents.dll" …>` line. (No `hostingModel` attribute also means in-process.)
3. Open Notepad with **Run as administrator**, then open `web.config`.
4. Inside `<environmentVariables>`, next to the existing `ASPNETCORE_*` lines, add:
   ```xml
   <environmentVariable name="ASPNETCORE_FORWARDEDHEADERS_ENABLED" value="true" />
   ```
   See [`config/widgets-web.config.example`](../config/widgets-web.config.example) for the full context.
5. Save. **The widgets app restarts**, so widget pages error for a few seconds, and anyone mid-form will need to reload once (see [07](07-open-questions.md#app-restarts-invalidate-in-progress-tokens)).
6. Load a widget page and make sure it works.

**Why step 4 must follow immediately:** this setting makes the widgets app believe whatever client IP `X-Forwarded-For` says. It uses the last address in that header, which is the one Cloudflare adds, so it's accurate as long as every request comes through Cloudflare. Until the firewall is locked, someone connecting directly could fake their IP.

## Step 4: Lock the firewall to Cloudflare

1. Get Cloudflare's current ranges: IPv4 <https://www.cloudflare.com/ips-v4>, IPv6 <https://www.cloudflare.com/ips-v6>.
2. On your **perimeter firewall**, change the rule that allows inbound TCP 443 (and 80, if you allow it) to the MP server so the **source** is only those ranges. Most firewalls let you build an address group for this.
3. If the server has a public IPv6 address with inbound 443 allowed, restrict that rule to the Cloudflare IPv6 ranges too, or close it.
4. Optional extra layer: restrict the same ranges in **Windows Defender Firewall** on the server, so a perimeter mistake doesn't expose IIS.

Then check the IIS log again. From now on, every `c-ip` should be a Cloudflare address, `127.0.0.1` / `::1` (the server calling itself, which is normal), or one of your internal addresses. Anything else is either something you missed in the inventory or a sign the firewall rule isn't doing what you expect.

Cloudflare changes its IP ranges occasionally. Put a reminder on the calendar to compare them with your firewall rule every few months.

## Optional: the IIS URL Rewrite rule

Many guides for IIS behind Cloudflare say to add a URL Rewrite rule that copies `CF-Connecting-IP` into `REMOTE_ADDR`. **It doesn't fix the widgets problem** (we tried it first; see [06](06-background-widget-csrf.md#what-didnt-fix-it)), so step 3 is still required. It's harmless to have, and classic ASP.NET parts of the server may use the real visitor IP because of it. We kept ours.

If you add it, it trusts `CF-Connecting-IP` from whoever sends it, so it depends on the step 4 lockdown just like the widgets fix does. Remember it's there if the proxy ever changes (see rollback below).

<details>
<summary>The rule, if you want it</summary>

Allow the `REMOTE_ADDR` server variable at the server level (IIS Manager → server → **URL Rewrite** → **View Server Variables…** → **Add…** → `REMOTE_ADDR`), then add this server-level inbound rule:

```xml
<rule name="Restore Cloudflare visitor IP" stopProcessing="false">
  <match url=".*" />
  <conditions>
    <add input="{HTTP_CF_CONNECTING_IP}" pattern=".+" />
  </conditions>
  <serverVariables>
    <set name="REMOTE_ADDR" value="{HTTP_CF_CONNECTING_IP}" replace="true" />
  </serverVariables>
  <action type="None" />
</rule>
```
</details>

---

## Rollback

**Order matters.** Once the firewall only allows Cloudflare, grey-clouding the hostname first would send visitors straight to a server that blocks them, and MP would go down for everyone.

To back out:

1. **Restore the firewall rule** you saved in [01](01-before-you-start.md#4-back-up), so the server accepts direct connections again.
2. **Grey-cloud** the MP hostname (DNS only).
3. **Restore `widgets\web.config.bak`** (or remove the `ASPNETCORE_FORWARDEDHEADERS_ENABLED` line), and **remove the URL Rewrite rule** if you added one. With the firewall open, both would let anyone fake their IP.

The same applies if you ever move to a different proxy or CDN, or open the firewall to other sources later: revisit steps 3 and 4 and the URL Rewrite rule at the same time.

## Next

[05 – Verify and troubleshoot](05-verify-and-troubleshoot.md), starting now.

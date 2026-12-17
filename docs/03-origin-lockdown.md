# 03 – Lock the origin to Cloudflare

Two reasons to do this:

1. **It makes the forwarded-headers fix safe.** With `ASPNETCORE_FORWARDEDHEADERS_ENABLED`, anyone who can reach IIS directly can send their own `X-Forwarded-For` and pretend to be any IP.
2. **It's the point of using Cloudflare.** If your server's public IP is reachable on 443, attackers (and scanners, which we saw in our logs within minutes) skip Cloudflare's protection entirely.

## Before you change the firewall

Check for anything that reaches the MP server **without** going through Cloudflare. Otherwise it breaks when you lock down.

- **Staff on your LAN.** If internal DNS points your MP hostname straight at the server's private IP, that's internal traffic and a WAN rule won't affect it. Confirm that's how yours is set up.
- **Integrations and vendors that connect by IP** instead of hostname: sync jobs, Azure Functions / Logic Apps, payment or texting callbacks, third-party apps. Look through a day of IIS logs for `c-ip` values that aren't Cloudflare ranges.
- **Check-in print services and kiosks** off-site. In our case these already went through Cloudflare by hostname.
- **Your own remote admin.** RDP and other management should be on VPN or internal only, never on the public IP anyway.

## The change

1. Get Cloudflare's current ranges:
   - IPv4: <https://www.cloudflare.com/ips-v4>
   - IPv6: <https://www.cloudflare.com/ips-v6>
   - Both: <https://www.cloudflare.com/ips/>
2. On your **perimeter firewall**, change the rule that forwards/allows TCP 443 (and 80, if you allow it) to the MP server so the **source** is only those ranges. Most firewalls let you build an address group or object for this.
3. If the server has a public IPv6 address with inbound 443 allowed, restrict that rule to the Cloudflare IPv6 ranges too, or close it.
4. Cloudflare changes these lists occasionally. Put a reminder on the calendar to compare them every few months.

Optional extra layer: restrict the same ranges in **Windows Defender Firewall** on the server itself, so a perimeter mistake doesn't expose IIS.

## Verify

After the lockdown, every `c-ip` in the IIS log should be a Cloudflare address, except `127.0.0.1` / `::1` (the server calling itself, which is normal) and any internal addresses you expect. `scripts/iis_csrf_report.py` lists non-Cloudflare client IPs it finds.

## Log the real visitor IP

With Cloudflare in front, the IIS `c-ip` column only ever shows Cloudflare. Add a custom field so you can still trace a single visitor. This is what made the diagnosis possible.

1. In IIS Manager, click your **MP site**, then double-click **Logging**.
2. Click **Select Fields…** → **Add Field…**
3. Field name: `CF-Connecting-IP`. Source type: **Request Header**. Source: `CF-Connecting-IP`.
4. **OK** → **OK** → **Apply** in the Actions pane.

The new column appears at the end of each log line, and its name appears in the log's `#Fields:` header.

## A note on the URL Rewrite approach

Many guides for IIS behind Cloudflare say to add a URL Rewrite rule that copies `CF-Connecting-IP` into `REMOTE_ADDR`. That works for classic ASP.NET apps, but **it doesn't fix the MP widgets app**; you still need [02](02-fix-widgets-forwarded-headers.md). Having the rule in place doesn't hurt (we kept ours), but like the widgets change it trusts a header that only Cloudflare should be able to send, so it depends on this firewall lockdown. See [04](04-what-didnt-work.md#iis-url-rewrite-set-remote_addr-from-cf-connecting-ip).

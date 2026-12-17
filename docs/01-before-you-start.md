# 01 – Before you start

Everything on this page can be done days ahead of the switch. None of it changes how live traffic reaches MinistryPlatform.

**The order of the whole project:**

1. **Before you start** (this page): patch, inventory, back up, prepare.
2. **Build the Cloudflare rules** ([02](02-cloudflare-security-rules.md), [03](03-cloudflare-other-settings.md)). They only apply to proxied traffic, so they do nothing until the switch. All the WAF work happens before cutover.
3. **Cutover** ([04](04-cutover.md)): turn on the orange cloud, apply the widgets fix, lock the firewall. One short window.
4. **Verify** ([05](05-verify-and-troubleshoot.md)): same day, then the next day.

---

## 1. Patch the server

Install current Windows Server and .NET Framework security updates on the MP server and reboot. That includes Microsoft's December 8, 2026 fix for **CVE-2026-142748 (NemesIIS)**, a critical, actively exploited remote code execution flaw in ASP.NET on .NET Framework. Cloudflare's rules help (see [02](02-cloudflare-security-rules.md#why-this-matters-right-now-nemesiis-cve-2026-142748)), but they're a second layer, not a patch.

## 2. Inventory everything that connects to MP

The firewall lockdown at cutover blocks anything that doesn't come through Cloudflare. Find those things now, while it's harmless.

- **Integrations and vendors.** Giving platforms (SecureGive, in our case), sync jobs, Azure Functions and Logic Apps, texting and payment callbacks, third-party apps. Each should call MP **by hostname**, not by IP address. Anything that uses the IP will be blocked.
- **Check-in kiosks and the check-in print service**, especially off-site ones.
- **Staff on your LAN.** If internal DNS points the MP hostname at the server's private IP, staff traffic stays internal and the WAN firewall rule won't touch it. Confirm whether that's how yours is set up. If internal DNS points at the public IP instead, staff traffic goes out and back through Cloudflare like everyone else's.
- **Your own admin access.** RDP and management should already be VPN or internal only, never on the public IP.
- **A day of IIS logs.** List the distinct client IPs (`c-ip`) that hit the server. After cutover, everything should be Cloudflare, your internal addresses, or `127.0.0.1`. Any other regular visitor is something to track down now.

## 3. Find anything else that exposes the origin IP

Cloudflare hides your server's IP only if nothing else gives it away. Check your DNS for other records that point at the same IP: old `A` records, `direct.`, `ftp.`, `mail.`, `vpn.`, test hostnames. Remove them, grey-cloud only ones that must stay, or move those services elsewhere.

## 4. Back up

- **IIS configuration.** In an administrator Command Prompt:
  ```
  %windir%\system32\inetsrv\appcmd add backup "before-cloudflare"
  ```
  To roll back: `appcmd restore backup "before-cloudflare"`.
- **The widgets config.** IIS Manager → MP site → right-click **widgets** → **Explore**. Copy `web.config` to `web.config.bak`.
- **Your firewall rule** for inbound 443/80 to the MP server. Note or export its current settings so you can put it back.

## 5. Log the real visitor IP

Once traffic goes through Cloudflare, the IIS `c-ip` column only ever shows Cloudflare addresses. Add the visitor's real IP as its own column. You'll need it to verify the cutover and to troubleshoot anything later.

1. In IIS Manager, click your **MP site**, then double-click **Logging**.
2. Click **Select Fields…** → **Add Field…**
3. Field name: `CF-Connecting-IP`. Source type: **Request Header**. Source: `CF-Connecting-IP`.
4. **OK** → **OK** → **Apply**.

Until cutover the column just logs `-`. Its name appears in the log's `#Fields:` header line.

## 6. Confirm the certificate and set SSL mode

- Make sure the MP server has a valid, publicly trusted certificate for the MP hostname, and that it isn't close to expiring.
- In Cloudflare, set **SSL/TLS** encryption mode to **Full (strict)**. Cloudflare then checks the origin's certificate on every connection.
- Don't switch the server to a Cloudflare Origin CA certificate yet. Only Cloudflare trusts those, so visitors connecting directly before cutover would get certificate errors. If you want one, install it after the firewall lockdown.

## 7. Plan the cutover window

- **When:** a quiet time when you can watch for an hour or so afterward. Not right before weekend services or a big registration opening.
- **Who:** whoever can change DNS in Cloudflare, edit files on the MP server, and change the perimeter firewall. Ideally one person can do all three.
- **DNS:** if the MP hostname's DNS is already on Cloudflare, switching the record to proxied takes effect almost immediately. If your DNS is hosted elsewhere, moving it to Cloudflare is its own project; do that first, grey-clouded, and lower the record's TTL ahead of time.
- **Tell your integrations' owners** when it's happening, so a failure gets reported to you quickly.

## Next

Build the Cloudflare rules: [02 – Cloudflare security rules](02-cloudflare-security-rules.md).

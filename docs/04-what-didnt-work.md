# 04 – What didn't work

Saving you some time.

## IIS URL Rewrite: set `REMOTE_ADDR` from `CF-Connecting-IP`

This is the standard advice for IIS behind Cloudflare, and we tried it first. Allow the `REMOTE_ADDR` server variable at the server level, then add a server-level inbound rule:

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

**Result:** no effect on the widgets CSRF failures. About 20 minutes after we applied it, a real visitor failed in exactly the same way: token through one Cloudflare IP, submit through another, 403.

**Why:** the widgets app is ASP.NET Core running **in-process** (`hostingModel="InProcess"`). It gets the client IP from the connection, not from the `REMOTE_ADDR` server variable that URL Rewrite changes. Classic ASP.NET (`System.Web`) apps on the same server may well respect the rule, but the widgets app doesn't.

**Lesson:** our first quick browser test after this change "passed" because every request happened to go through one Cloudflare IP. Always confirm in the IIS log that a test actually crossed Cloudflare IPs before you call something fixed.

**We left the rule in place.** It doesn't hurt anything, and classic ASP.NET parts of the server may use the real visitor IP because of it. It just doesn't fix the widgets, which is why you also need the change in [02](02-fix-widgets-forwarded-headers.md).

**If you keep it, remember it's there whenever the proxy changes.** The rule trusts the `CF-Connecting-IP` header from whoever sends it. That's only safe while the firewall lets nothing but Cloudflare reach the server. If you ever grey-cloud the MP hostname, move to a different proxy or CDN, or open the firewall to other sources, remove or update the rule at the same time. Otherwise anyone could send their own `CF-Connecting-IP` header and appear to come from any IP. (The same goes for `ASPNETCORE_FORWARDEDHEADERS_ENABLED`.)

To remove it: IIS Manager → server → URL Rewrite → select the rule → Remove.

## Cloudflare session affinity ("sticky sessions")

Cloudflare Load Balancing has session affinity (cookie, or IP-based cookie), but it chooses among **origins you define in a pool**. With one origin server there's nothing to choose between, and it doesn't control which Cloudflare edge IP connects to your origin. It doesn't help here, and it's a paid add-on.

## Grey-clouding the MP hostname

Setting the MP DNS record to *DNS only* makes the problem go away because Cloudflare is no longer in the path. If Cloudflare is protecting your IIS server from known vulnerabilities, that isn't an option.

## Things that weren't the problem

See the table in [01 – Symptoms and diagnosis](01-symptoms-and-diagnosis.md#theories-we-ruled-out): caching, WAF challenges, token expiry, sign-in, and multiple servers were all ruled out.

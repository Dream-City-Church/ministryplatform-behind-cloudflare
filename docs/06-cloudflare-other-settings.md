# 06 – Other Cloudflare settings to check

Settings outside the WAF that we found or checked on the MP hostname. None of them caused the CSRF problem, but they're worth reviewing when MP shares a Cloudflare zone with your website. For WAF, bot and OWASP rules, see [05 – Cloudflare security rules](05-cloudflare-security-rules.md).

## APO (if your website is WordPress)

**Automatic Platform Optimization (APO)** is Cloudflare's WordPress caching feature. With APO on for the zone, responses from our MP hostname carried a `cf-apo-via: origin,host` header, meaning APO looked at MP traffic too. It **passed every MP request through to the origin and cached nothing**, so it caused no problems and **you don't need to do anything** if you see the same.

There's no per-hostname APO switch in the dashboard. The hostnames APO runs on come from the Cloudflare WordPress plugin: the APO card lists the hostnames where the plugin enabled it.

If APO ever does start caching MP responses (`cf-cache-status: HIT` on MP pages or API calls), APO skips caching for any response that carries a `cf-edge-cache: no-cache` header. You can add that header to every MP response in IIS: **MP site → HTTP Response Headers → Add…**, name `cf-edge-cache`, value `no-cache`. We haven't needed to, so this is untested.

To check, open your browser's dev tools, go to the **Network** tab, and look at `cf-apo-via` and `cf-cache-status` on a few MP requests.

## Don't cache MP

MP pages and widget API responses are per-user and should never be cached by Cloudflare. Ours showed nothing cached (`cf-cache-status` was `DYNAMIC` or absent). If you use Cache Rules with broad patterns, make sure they exclude the MP hostname, or add a rule that bypasses cache for it.

## SSL/TLS mode

Use **Full (strict)** with a valid certificate on the origin (a public cert, or a Cloudflare Origin CA cert if the origin is only ever reached through Cloudflare).

## Debugging tip

`https://<your-mp-hostname>/cdn-cgi/trace` shows which Cloudflare data center (`colo`) served you and whether you connected over IPv4 or IPv6. Handy during testing.

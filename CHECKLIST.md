# Checklist

## Putting self-hosted MP behind Cloudflare

- [ ] Back up IIS config: `%windir%\system32\inetsrv\appcmd add backup "before-cloudflare"`
- [ ] Add the `CF-Connecting-IP` custom field to the MP site's IIS logging ([03](docs/03-origin-lockdown.md#log-the-real-visitor-ip))
- [ ] Look through a day of IIS logs for anything connecting by IP rather than hostname ([03](docs/03-origin-lockdown.md#before-you-change-the-firewall))
- [ ] Install current Windows and .NET Framework security updates on the MP server (including the Dec 8, 2026 NemesIIS fix)
- [ ] Turn on the Cloudflare proxy for the MP hostname, SSL mode **Full (strict)**
- [ ] Enable Managed Ruleset, OWASP, Super Bot Fight Mode, Browser Integrity Check, rate limiting ([05](docs/05-cloudflare-security-rules.md#1-turn-on-the-protections))
- [ ] Add the exceptions for `/ministryplatformapi/`, `/mp/api/` and `/widgets/api/`: Super Bot Fight Mode skip, specific Managed Ruleset rule skips, OWASP skip ([05](docs/05-cloudflare-security-rules.md))
- [ ] Add a Compression Rule for the same paths, set to Disable compression ([06](docs/06-cloudflare-other-settings.md#turn-off-compression-for-the-api-paths))
- [ ] Test API auth, reads, `IS NULL` filters, writes, every integration, the Platform UI and website widget forms ([05](docs/05-cloudflare-security-rules.md#5-verify))
- [ ] Make sure nothing caches MP responses (Cache Rules, APO); `cf-cache-status` should never be `HIT` on MP ([06](docs/06-cloudflare-other-settings.md))
- [ ] Add `ASPNETCORE_FORWARDEDHEADERS_ENABLED=true` to `widgets\web.config` ([02](docs/02-fix-widgets-forwarded-headers.md))
- [ ] Restrict inbound 443/80 on the perimeter firewall to Cloudflare's IPv4 and IPv6 ranges ([03](docs/03-origin-lockdown.md#the-change))
- [ ] Run `scripts/csrf-idle-test.js`, then confirm in the IIS log that the test crossed more than one Cloudflare `c-ip`
- [ ] Next day: run `scripts/iis_csrf_report.py` on the full log; widget POST 403s should be near zero
- [ ] Watch your error monitoring for `SecondaryStatusCode: "CSRF"` for a week

## After every MP upgrade

- [ ] `widgets\web.config` still contains `ASPNETCORE_FORWARDEDHEADERS_ENABLED` = `true`
- [ ] Run `scripts/csrf-idle-test.js` once
- [ ] The `CF-Connecting-IP` logging field is still there

## If you ever change or remove the proxy

Grey-clouding the MP hostname, switching to another proxy or CDN, or opening the firewall to non-Cloudflare sources:

- [ ] Remove or update the IIS URL Rewrite rule that sets `REMOTE_ADDR` from `CF-Connecting-IP`, if you have one ([04](docs/04-what-didnt-work.md#iis-url-rewrite-set-remote_addr-from-cf-connecting-ip))
- [ ] Re-evaluate `ASPNETCORE_FORWARDEDHEADERS_ENABLED` in `widgets\web.config` ([02](docs/02-fix-widgets-forwarded-headers.md))
- [ ] Both trust forwarded headers, so they're only safe while nothing but your proxy can reach the server

## Every few months

- [ ] Compare Cloudflare's published IP ranges with your firewall rule
- [ ] Review Cloudflare Security Events for the MP hostname, especially after managed-rule updates
- [ ] Trim the managed-rule skip list where Security Events show a rule is no longer needed ([05](docs/05-cloudflare-security-rules.md#trimming-the-list-on-cloudflare-pro))
- [ ] Recheck the open questions in [07](docs/07-open-questions.md)

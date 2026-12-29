# 03 – Other Cloudflare settings

Settings outside the WAF for the MP hostname. Like the security rules in [02](02-cloudflare-security-rules.md), **set these up before cutover**; they only apply once traffic goes through Cloudflare.

## Turn off compression for the API paths

**Symptom:** most integrations work, but some fail with an error like `invalid character '\x1f'` (or another "can't parse JSON" error) on every API response.

**Our case:** the **SecureGive** integration worked until we turned on the Cloudflare proxy, then reported `invalid character '\x1f'` until we disabled compression on the API paths. It has worked since.

**Cause:** `\x1f` is the first byte of a gzip-compressed response. Cloudflare compresses responses for any client that says it accepts compression. Some HTTP clients send `Accept-Encoding: gzip` but don't decompress the response, so they try to read gzip data as JSON. Integrations like this work fine before Cloudflare, most likely because IIS wasn't compressing the API's dynamic responses, so they never received a compressed body.

**Fix:** a **Compression Rule**. It's under the domain's **Rules** section, not Security.

1. **Rules → Compression Rules → Create rule**
2. **Name:** `MinistryPlatform API - Disable Compression`
3. **Expression:** the same three-path expression as the bot and managed rules exceptions in [02](02-cloudflare-security-rules.md#2-skip-super-bot-fight-mode-for-the-mp-api):
   ```
   (http.host eq "your.ministryplatform.host" and (starts_with(lower(http.request.uri.path), "/ministryplatformapi/") or starts_with(lower(http.request.uri.path), "/mp/api/") or starts_with(lower(http.request.uri.path), "/widgets/api/")))
   ```
4. **Action:** **Disable compression**
5. Deploy.

Most integrations handle compression fine, so the only cost is somewhat larger API responses. The website and the rest of the Platform UI keep compression.

## Turn off Rocket Loader for MP

**Rocket Loader** speeds up pages by delaying their JavaScript. To do that, it changes every script tag and click handler on the page. MP's report viewer is built on older ASP.NET scripts that depend on each other and on load order, so it's a poor fit.

**Our case:** while reports weren't loading, the browser console showed:

```
rocket-loader.min.js:1 Refused to execute script from '.../mp/WebResource.axd?...'
because its MIME type ('text/html') is not executable
```

The underlying problem was an OWASP challenge: Cloudflare returned a challenge page instead of the script. Rocket Loader made that harder to see, and with it off the console showed the real 403. Reports loaded once we also widened the [OWASP exception](02-cloudflare-security-rules.md#4-skip-the-owasp-core-ruleset-for-the-mp-api-and-platform-ui). We haven't tested reports with that exception in place and Rocket Loader back on, but we recommend leaving it off for MP.

**Fix:** a **Configuration Rule**, which leaves Rocket Loader on for the rest of your website.

1. **Rules → Create rule → Configuration Rule**
2. **Name:** `MinistryPlatform - Disable Rocket Loader`
3. **Expression:**
   ```
   (http.host eq "your.ministryplatform.host")
   ```
4. Add the **Rocket Loader** setting and turn it **Off**.
5. Deploy.

If you don't use Rocket Loader anywhere in the zone, there's nothing to do.

**To check:** open a report in a private window and view the page source. `rocket-loader.min.js` shouldn't be there.

## Don't cache MP

MP pages and widget API responses are per-user and should never be cached by Cloudflare. Ours showed nothing cached (`cf-cache-status` was `DYNAMIC` or absent). If you use Cache Rules with broad patterns, make sure they exclude the MP hostname, or add a rule that bypasses cache for it.

## APO (if your website is WordPress)

**Automatic Platform Optimization (APO)** is Cloudflare's WordPress caching feature. With APO on for the zone, responses from our MP hostname carried a `cf-apo-via: origin,host` header, meaning APO looked at MP traffic too. It **passed every MP request through to the origin and cached nothing**, so it caused no problems and **you don't need to do anything** if you see the same.

There's no per-hostname APO switch in the dashboard. The hostnames APO runs on come from the Cloudflare WordPress plugin: the APO card lists the hostnames where the plugin enabled it.

If APO ever does start caching MP responses (`cf-cache-status: HIT` on MP pages or API calls), APO skips caching for any response that carries a `cf-edge-cache: no-cache` header. You can add that header to every MP response in IIS: **MP site → HTTP Response Headers → Add…**, name `cf-edge-cache`, value `no-cache`. We haven't needed to, so this is untested.

After cutover you can check in your browser's dev tools: open the **Network** tab and look at `cf-apo-via` and `cf-cache-status` on a few MP requests.

## SSL/TLS mode

**Full (strict)**, with a valid certificate on the origin. See [01](01-before-you-start.md#6-confirm-the-certificate-and-set-ssl-mode).

## Next

[04 – Cutover](04-cutover.md).

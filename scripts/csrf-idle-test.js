/*
 * MinistryPlatform widgets CSRF idle test
 * ---------------------------------------
 * Paste into the browser DevTools console while on any page of your MP hostname,
 * for example https://my.yourchurch.org/widgets/Home/CSRFToken
 * (it must be the same origin as /widgets so the requests aren't cross-site).
 *
 * What it does:
 *   - Fetches one CSRF token and HOLDS it for ~5 minutes.
 *   - Sends it with idle gaps (15-30s) and short bursts, the pattern that broke behind Cloudflare.
 *   - Fetches a fresh token every 75s and tests that too, as a control.
 *
 * It only calls POST /widgets/Api/HouseholdApi/GetHousehold WITHOUT signing in:
 *   401 = CSRF passed (you're just not signed in)     -> "ok"
 *   403 + SecondaryStatusCode "CSRF" = token rejected -> "CSRF"
 * Read-only. Changes no data.
 *
 * Before the fix, the held token usually fails within 30s-2min.
 * After the fix, everything should be "ok".
 *
 * IMPORTANT: the browser can't see which Cloudflare IP each request used. Afterwards,
 * check the IIS log for this time window and make sure the POSTs arrived through more
 * than one c-ip. Otherwise the test didn't actually exercise the bug.
 */
(async () => {
  const DURATION_MS = 5 * 60 * 1000;
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const getToken = async () =>
    (await (await fetch('/widgets/Home/CSRFToken', { cache: 'no-store' })).json()).token;

  const post = async (token) => {
    const r = await fetch('/widgets/Api/HouseholdApi/GetHousehold', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'x-csrf-token': token },
      body: '{}',
    });
    let secondary = '';
    try { secondary = (await r.clone().json()).SecondaryStatusCode || ''; } catch (e) {}
    if (r.status === 401) return 'ok';
    if (r.status === 403 && secondary === 'CSRF') return 'CSRF';
    return `${r.status}${secondary ? '/' + secondary : ''}`;
  };

  const results = [];
  const log = (kind, outcome) => {
    const row = { t: new Date().toISOString().slice(11, 19) + 'Z', kind, outcome };
    results.push(row);
    console.log(`${row.t}  ${kind.padEnd(6)} ${outcome}`);
  };

  const start = Date.now();
  const held = await getToken();
  console.log(`Holding one token for ${DURATION_MS / 60000} minutes. Started ${new Date(start).toISOString()}`);

  let lastFresh = 0;
  while (Date.now() - start < DURATION_MS) {
    log('held', await post(held));

    // short burst, like a quick double-click
    if (Math.random() < 0.3) {
      for (let i = 0; i < 2; i++) log('held', await post(held));
    }

    // control: fresh token every 75s
    if (Date.now() - lastFresh > 75000) {
      const fresh = await getToken();
      log('fresh', await post(fresh));
      lastFresh = Date.now();
    }

    await sleep(15000 + Math.random() * 15000); // idle gap 15-30s
  }

  const summary = results.reduce((acc, r) => {
    const k = `${r.kind}:${r.outcome}`;
    acc[k] = (acc[k] || 0) + 1;
    return acc;
  }, {});
  console.log('Done. Finished', new Date().toISOString());
  console.table(summary);
  window.__mpCsrfTest = results;
})();

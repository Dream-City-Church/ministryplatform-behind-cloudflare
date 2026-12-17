#!/usr/bin/env python3
"""
iis_csrf_report.py - check MP widget CSRF outcomes behind Cloudflare in an IIS W3C log.

For each visitor (the CF-Connecting-IP custom log field), remembers which Cloudflare
c-ip their last /widgets/Home/CSRFToken request came through, then classifies every
later POST to /widgets/Api/* as "same" or "different" Cloudflare IP and counts statuses.

Before the fix:  "different" rows are mostly 403.
After the fix:   "different" rows are 200/401 like everything else.

Requirements: Python 3.8+, standard library only.
Needs the CF-Connecting-IP custom field in your IIS logging (see docs/01).

Usage:
  python iis_csrf_report.py u_ex261214.log
  python iis_csrf_report.py u_ex261214.log --after 21:11:00 --before 23:59:59
  python iis_csrf_report.py u_ex*.log --field CF-Connecting-IP --list-403

Note: IIS log times are UTC.

The script prints only counts, endpoints and times. It never prints query strings,
because some MP services put credentials in them (see docs/07).
"""
import argparse
import ipaddress
import sys
from collections import Counter, defaultdict

# Cloudflare ranges as published at https://www.cloudflare.com/ips/
# Used only for the "non-Cloudflare client IPs" section. Update if Cloudflare changes them.
CLOUDFLARE_RANGES = [ipaddress.ip_network(n) for n in """
173.245.48.0/20 103.21.244.0/22 103.22.200.0/22 103.31.4.0/22 141.101.64.0/18
108.162.192.0/18 190.93.240.0/20 188.114.96.0/20 197.234.240.0/22 198.41.128.0/17
162.158.0.0/15 104.16.0.0/13 104.24.0.0/14 172.64.0.0/13 131.0.72.0/22
2400:cb00::/32 2606:4700::/32 2803:f800::/32 2405:b500::/32 2405:8100::/32
2a06:98c0::/29 2c0f:f248::/32
""".split()]

TOKEN_PATH = "/widgets/home/csrftoken"
API_PREFIX = "/widgets/api/"


def is_cloudflare(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(addr in net for net in CLOUDFLARE_RANGES)


def parse(paths, visitor_field):
    """Yield dicts per log line, using each file's #Fields header."""
    for path in paths:
        fields = None
        with open(path, encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.rstrip("\r\n")
                if line.startswith("#Fields:"):
                    fields = line[len("#Fields:"):].split()
                    continue
                if not line or line.startswith("#") or fields is None:
                    continue
                parts = line.split(" ")
                if len(parts) != len(fields):
                    continue
                row = dict(zip(fields, parts))
                yield {
                    "time": row.get("time", ""),
                    "method": row.get("cs-method", ""),
                    "uri": row.get("cs-uri-stem", ""),
                    "cip": row.get("c-ip", ""),
                    "status": row.get("sc-status", ""),
                    "visitor": row.get(visitor_field, "-"),
                }


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("logs", nargs="+", help="IIS W3C log file(s)")
    ap.add_argument("--field", default="CF-Connecting-IP", help="name of the custom visitor-IP field in #Fields")
    ap.add_argument("--after", default="00:00:00", help="only count POSTs at or after this UTC time (HH:MM:SS)")
    ap.add_argument("--before", default="23:59:59", help="only count POSTs at or before this UTC time (HH:MM:SS)")
    ap.add_argument("--list-403", action="store_true", help="list every widget API POST that returned 403")
    args = ap.parse_args()

    token_cip = {}                      # visitor -> Cloudflare c-ip that issued their latest token
    outcomes = Counter()                # (match, status) -> count
    by_endpoint = defaultdict(Counter)  # endpoint -> status -> count
    non_cf = Counter()
    forbidden = []
    saw_field = False

    for r in parse(args.logs, args.field):
        if r["visitor"] not in ("-", ""):
            saw_field = True
        if r["cip"] and not is_cloudflare(r["cip"]):
            non_cf[r["cip"]] += 1

        uri = r["uri"].lower()
        v = r["visitor"]
        if uri == TOKEN_PATH and r["method"] == "GET":
            if v not in ("-", ""):
                token_cip[v] = r["cip"]
            continue
        if r["method"] != "POST" or not uri.startswith(API_PREFIX):
            continue
        if not (args.after <= r["time"] <= args.before):
            continue

        if v in ("-", "") or v not in token_cip:
            match = "no-token-seen"
        else:
            match = "same-CF-IP" if token_cip[v] == r["cip"] else "DIFFERENT-CF-IP"
        outcomes[(match, r["status"])] += 1
        endpoint = r["uri"][len(API_PREFIX):] if r["uri"].lower().startswith(API_PREFIX) else r["uri"]
        by_endpoint[endpoint][r["status"]] += 1
        if r["status"] == "403":
            forbidden.append((r["time"], endpoint, match))

    if not saw_field:
        print(f"WARNING: no values found for field '{args.field}'. Add it to IIS logging (docs/01) "
              f"or pass --field with the exact name from the #Fields line.\n", file=sys.stderr)

    print(f"Widget API POSTs between {args.after} and {args.before} UTC\n")
    print("By whether the token and the POST came through the same Cloudflare IP:")
    print(f"  {'match':<18}{'status':>8}{'count':>8}")
    for (match, status), n in sorted(outcomes.items()):
        flag = "   <-- the bug" if match == "DIFFERENT-CF-IP" and status == "403" else ""
        print(f"  {match:<18}{status:>8}{n:>8}{flag}")

    print("\nBy endpoint:")
    for ep, counts in sorted(by_endpoint.items(), key=lambda kv: -sum(kv[1].values())):
        print(f"  {ep:<45} " + "  ".join(f"{s}:{n}" for s, n in sorted(counts.items())))

    if args.list_403 and forbidden:
        print("\n403s:")
        for t, ep, m in forbidden:
            print(f"  {t}  {ep:<45} {m}")

    local = {ip: n for ip, n in non_cf.items() if ip in ("127.0.0.1", "::1")}
    other = {ip: n for ip, n in non_cf.items() if ip not in local}
    print("\nRequests whose c-ip is not a Cloudflare address (whole log, all URLs):")
    if not non_cf:
        print("  none")
    for ip, n in sorted(local.items()):
        print(f"  {ip:<40}{n:>8}  (server calling itself; normal)")
    for ip, n in sorted(other.items(), key=lambda kv: -kv[1])[:20]:
        print(f"  {ip:<40}{n:>8}")
    if other:
        print("  If the firewall is locked to Cloudflare, anything above other than your own")
        print("  internal addresses deserves a look.")


if __name__ == "__main__":
    main()

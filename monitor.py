"""
Watches your site twice a second and measures any outage.
Usage:  python monitor.py http://YOUR-ALB-DNS
Leave it running, break something in the console, then press Ctrl+C for the summary.
"""
import json, sys, time, urllib.request

base = sys.argv[1].rstrip("/")
if base.endswith("/api"):
    base = base[:-4]
url = base + "/api"
total = failed = db_down = 0
outage_start = longest = None
longest = 0.0
db_outage_start, db_longest = None, 0.0
servers = set()
print(f"Watching {url}  (Ctrl+C to stop)\n")
try:
    while True:
        now = time.time()
        stamp = time.strftime("%H:%M:%S")
        total += 1
        try:
            with urllib.request.urlopen(url, timeout=2) as r:
                d = json.loads(r.read())
            servers.add(f"{d['instance']} ({d['az']})")
            if outage_start:
                gap = now - outage_start
                longest = max(longest, gap)
                print(f"{stamp}  RECOVERED after {gap:.1f} s")
                outage_start = None
            if d["db"] != "ok":
                db_down += 1
                db_outage_start = db_outage_start or now
                print(f"{stamp}  site OK, DATABASE {d['db']}  ({d['az']})")
            else:
                if db_outage_start:
                    gap = now - db_outage_start
                    db_longest = max(db_longest, gap)
                    print(f"{stamp}  DATABASE RECOVERED after {gap:.1f} s")
                    db_outage_start = None
                print(f"{stamp}  OK   {d['instance']}  {d['az']}  visits={d['visits']}")
        except Exception as e:
            failed += 1
            outage_start = outage_start or now
            print(f"{stamp}  FAIL {type(e).__name__}: {str(e)[:60]}")
        time.sleep(max(0, 0.5 - (time.time() - now)))
except KeyboardInterrupt:
    pass
print("\n========== SUMMARY ==========")
print(f"Requests sent:            {total}")
print(f"Failed requests:          {failed}  ({(failed/total*100 if total else 0):.1f}%)")
print(f"Longest site outage:      {longest:.1f} s" + ("  (still down when stopped)" if outage_start else ""))
print(f"Requests with DB down:    {db_down}")
print(f"Longest database outage:  {db_longest:.1f} s" + ("  (still down when stopped)" if db_outage_start else ""))
print("Servers that answered:    " + ", ".join(sorted(servers)))

"""
Compares speed: going straight to the load balancer vs through CloudFront.
Usage:  python latency.py http://YOUR-ALB-DNS https://YOUR-CLOUDFRONT-DOMAIN
"""
import sys, time, urllib.request, statistics

def measure(base, n=30):
    url = base.rstrip("/") + "/static/info"
    times, hits = [], 0
    for _ in range(n):
        t = time.time()
        with urllib.request.urlopen(url, timeout=10) as r:
            r.read()
            if "Hit" in (r.headers.get("X-Cache") or ""):
                hits += 1
        times.append((time.time() - t) * 1000)
    return statistics.median(times), sorted(times)[int(n*0.95)-1], hits

alb, cf = sys.argv[1], sys.argv[2]
measure(cf, 3)  # warm the CloudFront cache first
a50, a95, _ = measure(alb)
c50, c95, hits = measure(cf)
print(f"Load balancer direct: median {a50:.0f} ms   p95 {a95:.0f} ms")
print(f"Through CloudFront:   median {c50:.0f} ms   p95 {c95:.0f} ms   cache hits {hits}/30")
print(f"CloudFront is {a50/c50:.1f}x faster (median)" if c50 < a50 else "CloudFront was not faster this run")

"""
Sends lots of traffic to make the servers busy, so Auto Scaling adds more.
Usage:  python loadtest.py http://YOUR-ALB-DNS 15
(the number is how many minutes to run; default 15). Press Ctrl+C to stop early.
"""
import sys, threading, time, urllib.request

url = sys.argv[1].rstrip("/") + "/work"
minutes = float(sys.argv[2]) if len(sys.argv) > 2 else 15
THREADS = 25
stop = time.time() + minutes * 60
lock = threading.Lock()
ok = err = 0
lat = []
servers = set()

def worker():
    global ok, err
    while time.time() < stop:
        t = time.time()
        try:
            with urllib.request.urlopen(url, timeout=10) as r:
                body = r.read().decode()
            with lock:
                ok += 1
                lat.append(time.time() - t)
                servers.add(body.split('"instance":"')[1].split('"')[0] if '"instance":"' in body else "?")
        except Exception:
            with lock:
                err += 1

print(f"Load test on {url} with {THREADS} parallel users for {minutes:g} min (Ctrl+C to stop)\n")
start = time.time()
for _ in range(THREADS):
    threading.Thread(target=worker, daemon=True).start()
try:
    last_ok = 0
    while time.time() < stop:
        time.sleep(30)
        with lock:
            window = sorted(lat); lat.clear()
            done, n_servers = ok, len(servers)
            servers.clear()
        p50 = window[len(window)//2] if window else 0
        p95 = window[int(len(window)*0.95)] if window else 0
        print(f"{time.strftime('%H:%M:%S')}  +{(time.time()-start)/60:4.1f} min  "
              f"{(done-last_ok)/30:5.1f} req/s  p50 {p50:.2f}s  p95 {p95:.2f}s  "
              f"errors {err}  servers answering: {n_servers}")
        last_ok = done
except KeyboardInterrupt:
    stop = 0
print(f"\nDone. {ok} requests OK, {err} errors.")

#!/bin/bash
# Runs once when each server starts. Installs a small Python web app on port 80.
# BEFORE PASTING: replace the two PASTE_ values below.
dnf install -y python3-pip
pip3 install flask gunicorn pymysql cryptography boto3
mkdir -p /opt/app
cat > /opt/app/config.json <<'EOF'
{"db_host": "PASTE_DB_ENDPOINT_HERE", "secret_arn": "PASTE_SECRET_ARN_HERE", "db_name": "appdb"}
EOF
cat > /opt/app/app.py <<'EOF'
import json, time, hashlib, urllib.request
import boto3, pymysql
from flask import Flask, jsonify

app = Flask(__name__)
CFG = json.load(open("/opt/app/config.json"))

def imds(path):
    tok = urllib.request.urlopen(urllib.request.Request(
        "http://169.254.169.254/latest/api/token", method="PUT",
        headers={"X-aws-ec2-metadata-token-ttl-seconds": "60"}), timeout=2).read().decode()
    return urllib.request.urlopen(urllib.request.Request(
        "http://169.254.169.254/latest/meta-data/" + path,
        headers={"X-aws-ec2-metadata-token": tok}), timeout=2).read().decode()

INSTANCE = imds("instance-id")
AZ = imds("placement/availability-zone")
_creds = None

def db():
    global _creds
    if _creds is None:
        sm = boto3.client("secretsmanager", region_name=AZ[:-1])
        _creds = json.loads(sm.get_secret_value(SecretId=CFG["secret_arn"])["SecretString"])
    conn = pymysql.connect(host=CFG["db_host"], user=_creds["username"], password=_creds["password"],
                           database=CFG["db_name"], connect_timeout=2, read_timeout=3, write_timeout=3,
                           autocommit=True)
    with conn.cursor() as c:
        c.execute("CREATE TABLE IF NOT EXISTS visits (id INT AUTO_INCREMENT PRIMARY KEY, "
                  "az VARCHAR(32), ts TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
    return conn

@app.route("/health")
def health():
    return "ok"

@app.route("/api")
def api():
    try:
        conn = db()
        with conn.cursor() as c:
            c.execute("INSERT INTO visits (az) VALUES (%s)", (AZ,))
            c.execute("SELECT COUNT(*) FROM visits")
            visits = c.fetchone()[0]
        conn.close()
        status = "ok"
    except Exception as e:
        visits, status = None, "down: " + type(e).__name__
    return jsonify(instance=INSTANCE, az=AZ, db=status, visits=visits, time=time.time())

@app.route("/")
def home():
    d = api().get_json()
    return (f"<h1>Well-Architected Demo</h1><p>Served by <b>{d['instance']}</b> in <b>{d['az']}</b></p>"
            f"<p>Database: {d['db']} | Total visits: {d['visits']}</p><p>Refresh to see the load balancer switch servers.</p>")

@app.route("/work")
def work():
    # Burns CPU for about 0.2 s so the load test can trigger Auto Scaling
    end, h = time.time() + 0.2, b"x"
    while time.time() < end:
        h = hashlib.sha256(h).digest()
    return jsonify(instance=INSTANCE, az=AZ)

@app.route("/static/info")
def static_info():
    resp = app.response_class("Static page: safe for CloudFront to cache.\n" * 50, mimetype="text/plain")
    resp.headers["Cache-Control"] = "public, max-age=300"
    return resp
EOF
cat > /etc/systemd/system/webapp.service <<'EOF'
[Unit]
Description=Well-Architected demo app
After=network-online.target
[Service]
WorkingDirectory=/opt/app
ExecStart=/usr/local/bin/gunicorn -w 4 -b 0.0.0.0:80 app:app
Restart=always
[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable --now webapp

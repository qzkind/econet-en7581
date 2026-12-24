#!/usr/bin/env python3
"""Watch a GitHub Actions run and download its artifacts locally.
Token is read from GITHUB_TOKEN env var only; never written to disk.
"""
import os, sys, json, time, hashlib, zipfile, subprocess, urllib.request, urllib.error
from pathlib import Path

REPO = "qzkind/econet-en7581"
RUN_ID = sys.argv[1] if len(sys.argv) > 1 else None
TOKEN = os.environ.get("GITHUB_TOKEN", "")
BASE = "https://api.github.com"
OUT = Path(__file__).resolve().parent / "artifacts"
OUT.mkdir(exist_ok=True)
LOG = OUT / "watch_run.log"

def log(msg):
    line = time.strftime("%H:%M:%S ") + msg
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")

def api(path, raw=False):
    req = urllib.request.Request(BASE + path, headers={
        "Authorization": "Bearer " + TOKEN,
        "Accept": "application/octet-stream" if raw else "application/vnd.github+json",
        "User-Agent": "econet-watch",
    })
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
            return data if raw else json.loads(data)
    except urllib.error.HTTPError as e:
        if e.code == 302 or e.code == 301:
            return e.headers.get("Location")
        raise

def latest_run():
    d = api(f"/repos/{REPO}/actions/runs?per_page=5")
    return d["workflow_runs"][0]["id"]

def run_info():
    return api(f"/repos/{REPO}/actions/runs/{RUN_ID}")

def jobs_info():
    return api(f"/repos/{REPO}/actions/runs/{RUN_ID}/jobs?per_page=50")["jobs"]

def download(url, dst):
    # Use curl -L so GitHub S3 redirects work cleanly
    subprocess.run(["curl", "-sS", "-L", "-m", "900",
                    "-H", "Authorization: Bearer " + TOKEN,
                    "-o", str(dst), url], check=True)

def fetch_logs(jobs):
    logdir = OUT / "logs"
    logdir.mkdir(exist_ok=True)
    for j in jobs:
        for s in j.get("steps", []):
            if s.get("conclusion") == "failure":
                name = f"{j['name']}__{s['number']}_{s['name']}".replace("/", "_").replace(" ", "_")
                safe = "".join(c for c in name if c.isalnum() or c in "_-.")[:120]
                try:
                    data = api(f"/repos/{REPO}/actions/jobs/{j['id']}/logs", raw=True)
                    p = logdir / (safe + ".log")
                    p.write_bytes(data)
                    log(f"FAILED STEP LOG: {p} ({len(data)} bytes)")
                    txt = data.decode("utf-8", "replace").splitlines()
                    tail = [l for l in txt[-80:] if not l.startswith("2026-")]
                    for l in tail[-25:]:
                        log("  " + l[:220])
                except Exception as e:
                    log(f"log fetch failed for job {j['id']}: {e}")

def download_artifacts():
    arts = api(f"/repos/{REPO}/actions/runs/{RUN_ID}/artifacts?per_page=50")["artifacts"]
    log(f"artifacts: {len(arts)}")
    sums = []
    for a in arts:
        zpath = OUT / (a["name"] + ".zip")
        log(f"downloading {a['name']} ({a['size_in_bytes']} bytes)...")
        download(a["archive_download_url"], zpath)
        dest = OUT / a["name"]
        dest.mkdir(exist_ok=True)
        with zipfile.ZipFile(zpath) as zf:
            zf.extractall(dest)
        zpath.unlink()
        for p in sorted(dest.rglob("*")):
            if p.is_file():
                h = hashlib.sha256(p.read_bytes()).hexdigest()
                sums.append(f"{h}  {p.relative_to(OUT).as_posix()}")
                log(f"  {round(p.stat().st_size/1048576,2)} MB  {p.relative_to(OUT)}  {h[:16]}")
    (OUT / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
    log("wrote SHA256SUMS.txt")

LAST_JOB = {}

def main():
    global RUN_ID
    if not TOKEN:
        log("ERROR: GITHUB_TOKEN not set")
        sys.exit(2)
    RUN_ID = RUN_ID or latest_run()
    log(f"watching {REPO} run {RUN_ID}")
    last_status = None
    deadline = time.time() + 4 * 3600
    while time.time() < deadline:
        try:
            r = run_info()
            status = r["status"]
            conclusion = r.get("conclusion")
            if status != last_status:
                log(f"status: {status} conclusion: {conclusion} url: {r['html_url']}")
                last_status = status
            jobs = jobs_info()
            for j in jobs:
                st = j["status"] + "/" + str(j.get("conclusion"))
                if st != LAST_JOB.get(j["id"]):
                    log(f"  job [{j['name']}]: {st}")
                    LAST_JOB[j["id"]] = st
            if status == "completed":
                log(f"COMPLETED conclusion={conclusion}")
                if conclusion != "success":
                    fetch_logs(jobs)
                download_artifacts()
                return 0 if conclusion == "success" else 1
        except Exception as e:
            log(f"poll error: {e}")
        time.sleep(60)
    log("TIMEOUT after 4h")
    return 3

if __name__ == "__main__":
    sys.exit(main())

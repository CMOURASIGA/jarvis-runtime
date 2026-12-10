"""Persistent daily counters only; no prompts or secrets."""
from datetime import datetime, timezone
from hashlib import sha256
import sqlite3
from contextlib import contextmanager
from openjarvis.core.paths import get_data_dir

DAILY_LIMIT = 8000.0
MAX_ATTEMPTS = 100
RESERVE = 100.0

def utc_day():
    return datetime.now(timezone.utc).date().isoformat()

@contextmanager
def db():
    root = get_data_dir()
    root.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(root / "kaizen-cloud-usage.sqlite3", timeout=5)
    try:
        conn.execute("CREATE TABLE IF NOT EXISTS daily (account TEXT, day TEXT, attempts INTEGER NOT NULL, reported REAL NOT NULL, reserved REAL NOT NULL, PRIMARY KEY(account, day))")
        conn.commit()
        yield conn
        conn.commit()
    finally:
        conn.close()

def key(account):
    return sha256(account.lower().encode()).hexdigest()

def read(account):
    day = utc_day()
    with db() as conn:
        row = conn.execute("SELECT attempts, reported, reserved FROM daily WHERE account=? AND day=?", (key(account), day)).fetchone()
    a, n, r = row or (0, 0., 0.)
    return {"day_utc": day, "daily_attempts": a, "daily_attempt_limit": MAX_ATTEMPTS,
            "daily_neurons_reported": round(n, 4), "daily_neurons_reserved": round(r, 4),
            "daily_internal_limit": DAILY_LIMIT, "daily_estimated_remaining": max(0., round(DAILY_LIMIT-n-r, 4))}

def reserve(account):
    day = utc_day()
    k = key(account)
    with db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute("INSERT OR IGNORE INTO daily VALUES (?, ?, 0, 0, 0)", (k, day))
        a, n, r = conn.execute("SELECT attempts, reported, reserved FROM daily WHERE account=? AND day=?", (k, day)).fetchone()
        if a >= MAX_ATTEMPTS or n+r+RESERVE > DAILY_LIMIT:
            return None
        conn.execute("UPDATE daily SET attempts=attempts+1, reserved=reserved+? WHERE account=? AND day=?", (RESERVE,k,day))
    return day

def settle(account, day, neurons):
    with db() as conn:
        conn.execute("UPDATE daily SET reported=reported+?, reserved=MAX(0,reserved-?) WHERE account=? AND day=?", (neurons,RESERVE,key(account),day))

def history(account):
    from datetime import timedelta
    today = datetime.now(timezone.utc).date()
    start = (today - timedelta(days=29)).isoformat()
    month = today.replace(day=1).isoformat()
    with db() as conn:
        rows = conn.execute("SELECT day, attempts, reported FROM daily WHERE account=? AND day>=? AND day<=? ORDER BY day DESC",(key(account),start,today.isoformat())).fetchall()
        totals = conn.execute("SELECT COALESCE(SUM(attempts),0),COALESCE(SUM(reported),0) FROM daily WHERE account=? AND day>=? AND day<=?",(key(account),month,today.isoformat())).fetchone()
    return {"daily_history":[{"day":d,"attempts":a,"neurons":round(n,4)} for d,a,n in rows],
            "month_utc":month[:7],"month_attempts":totals[0],"month_neurons":round(totals[1],4)}

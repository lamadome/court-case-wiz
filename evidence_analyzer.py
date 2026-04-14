#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════════╗
║     INTELLIGENT EVIDENCE COLLECTOR & ANALYSER                   ║
║     Spanish Labour Court — Jona Apelbaum                        ║
║     Powered by Anthropic Claude SDK                             ║
╚══════════════════════════════════════════════════════════════════╝

Collects every available source of digital work-activity evidence
on macOS, then sends it to Claude for deep legal analysis against
Spanish labour law (Estatuto de los Trabajadores).

Outputs
-------
  ~/Desktop/EVIDENCE_<timestamp>/
    ├── 01_screenshots/
    ├── 02_system_identity/
    ├── 03_work_activity/      ← Screen Time DB, login history, etc.
    ├── 04_file_timestamps/
    ├── 05_network_history/
    ├── 06_app_screenshots/    ← Outlook, Slack, Gmail, Calendar
    ├── 07_calendar_export/
    ├── 08_integrity_hashes/
    ├── 09_ai_analysis/        ← Claude's legal analysis (NEW)
    └── COURT_REPORT.html      ← Full interactive report (NEW)

Requirements
------------
  pip install anthropic
  export ANTHROPIC_API_KEY="sk-ant-..."

Run
---
  python3 evidence_analyzer.py
"""

# ── stdlib ────────────────────────────────────────────────────────────────────
import csv
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import textwrap
import time
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Optional

# ── third-party ───────────────────────────────────────────────────────────────
def _ensure_anthropic():
    try:
        import anthropic
        return anthropic
    except ImportError:
        print("  Installing anthropic SDK …")
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "anthropic", "--quiet"],
            check=True,
        )
        import anthropic
        return anthropic

anthropic = _ensure_anthropic()

# ── API key ───────────────────────────────────────────────────────────────────
API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
if not API_KEY:
    print("\n⚠  ANTHROPIC_API_KEY is not set.")
    print("   export ANTHROPIC_API_KEY='sk-ant-...'")
    print("   Get a key at: https://console.anthropic.com/\n")
    sys.exit(1)

client = anthropic.Anthropic(api_key=API_KEY)

# ═════════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═════════════════════════════════════════════════════════════════════════════

APPLICANT = "Jona Apelbaum"
TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S")
HOME = Path.home()
BASE_DIR = HOME / "Desktop" / f"EVIDENCE_{TIMESTAMP}"

DIRS = {
    "screenshots": BASE_DIR / "01_screenshots",
    "system":      BASE_DIR / "02_system_identity",
    "activity":    BASE_DIR / "03_work_activity",
    "files":       BASE_DIR / "04_file_timestamps",
    "network":     BASE_DIR / "05_network_history",
    "app_shots":   BASE_DIR / "06_app_screenshots",
    "calendar":    BASE_DIR / "07_calendar_export",
    "hashes":      BASE_DIR / "08_integrity_hashes",
    "ai":          BASE_DIR / "09_ai_analysis",
}

LOG_FILE   = BASE_DIR / "COLLECTION_LOG.txt"
MANIFEST   = BASE_DIR / "MASTER_MANIFEST.txt"
HTML_REPORT = BASE_DIR / "COURT_REPORT.html"

KNOWLEDGE_DB = HOME / "Library/Application Support/Knowledge/knowledgeC.db"

# Work-doc extensions to scan
WORK_EXTENSIONS = {
    ".docx", ".doc", ".xlsx", ".xls", ".pdf", ".pptx", ".ppt",
    ".pages", ".numbers", ".key", ".txt", ".md", ".csv",
    ".py", ".js", ".ts", ".sql", ".html",
}

# ═════════════════════════════════════════════════════════════════════════════
# UTILITIES
# ═════════════════════════════════════════════════════════════════════════════

def _mkdir():
    for d in DIRS.values():
        d.mkdir(parents=True, exist_ok=True)

def _log(msg: str):
    ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}"
    print(line)
    with open(LOG_FILE, "a") as f:
        f.write(line + "\n")

def _ok(msg: str):  print(f"  \033[32m✓\033[0m  {msg}"); _log(f"OK: {msg}")
def _warn(msg: str): print(f"  \033[33m⚠\033[0m  {msg}"); _log(f"WARN: {msg}")
def _section(title: str):
    bar = "─" * 60
    print(f"\n\033[36m\033[1m▶ {title}\033[0m\n  {bar}")
    _log(f"=== {title} ===")

def _run(cmd: list[str], capture=True) -> str:
    """Run a shell command; return stdout or '' on failure."""
    try:
        r = subprocess.run(
            cmd, capture_output=capture, text=True, timeout=30
        )
        return r.stdout or ""
    except Exception:
        return ""

def _applescript(script: str) -> str:
    return _run(["osascript", "-e", script])

def _screenshot(name: str, folder_key="screenshots") -> Path:
    ts = datetime.now().strftime("%H%M%S")
    path = DIRS[folder_key] / f"{name}_{ts}.png"
    _run(["screencapture", "-x", str(path)])
    if path.exists():
        _ok(f"Screenshot: {name}")
    else:
        _warn(f"Screenshot failed: {name}")
    return path

def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return "ERROR"

def _write_text(path: Path, content: str):
    path.write_text(content, encoding="utf-8")

def _write_csv(path: Path, rows: list[dict]):
    if not rows:
        path.write_text("No data\n")
        return
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)

# ═════════════════════════════════════════════════════════════════════════════
# SECTION 1 — DESKTOP SCREENSHOTS (bookend with clock)
# ═════════════════════════════════════════════════════════════════════════════

def collect_desktop_screenshots():
    _section("1 · Opening Desktop Screenshots")
    _screenshot("01_desktop_opening")
    # Open Date & Time preferences to show clock clearly
    _applescript('tell application "System Settings" to activate')
    time.sleep(2)
    _screenshot("02_system_clock")

# ═════════════════════════════════════════════════════════════════════════════
# SECTION 2 — SYSTEM IDENTITY
# ═════════════════════════════════════════════════════════════════════════════

def collect_system_identity() -> dict:
    _section("2 · System Identity")

    hw   = _run(["system_profiler", "SPHardwareDataType"])
    sw   = _run(["sw_vers"])
    who  = _run(["whoami"]).strip()
    host = _run(["hostname"]).strip()

    serial = ""
    for line in hw.splitlines():
        if "Serial Number" in line:
            serial = line.split(":")[-1].strip()
            break

    macos_ver = ""
    for line in sw.splitlines():
        if "ProductVersion" in line:
            macos_ver = line.split(":")[-1].strip()
            break

    identity = {
        "collector":  who,
        "hostname":   host,
        "serial":     serial,
        "macos":      macos_ver,
        "collected":  datetime.now().isoformat(),
        "applicant":  APPLICANT,
    }

    _write_text(
        DIRS["system"] / "system_identity.txt",
        f"=== SYSTEM IDENTITY ===\n"
        f"Generated : {datetime.now()}\n\n"
        f"{hw}\n{sw}\n"
        f"Whoami    : {who}\n"
        f"Hostname  : {host}\n"
    )
    _write_text(
        DIRS["system"] / "identity_summary.json",
        json.dumps(identity, indent=2)
    )
    _ok(f"Identity: {who}@{host} | macOS {macos_ver} | S/N {serial}")
    return identity

# ═════════════════════════════════════════════════════════════════════════════
# SECTION 3 — LOGIN & SESSION HISTORY
# ═════════════════════════════════════════════════════════════════════════════

def collect_login_history():
    _section("3 · Login & Session History")

    last_out = _run(["last", "-500"])
    _write_text(
        DIRS["activity"] / "login_history.txt",
        f"=== LOGIN HISTORY ===\nGenerated: {datetime.now()}\n\n{last_out}"
    )
    _ok("Login history exported")

    wake_cmd = [
        "log", "show",
        "--predicate",
        'eventMessage CONTAINS "Wake reason" OR eventMessage CONTAINS "Sleep" '
        'OR eventMessage CONTAINS "Wake"',
        "--style", "syslog",
        "--last", "365d",
    ]
    wake_out = _run(wake_cmd)
    _write_text(
        DIRS["activity"] / "wake_sleep_events.txt",
        f"=== WAKE/SLEEP EVENTS ===\nGenerated: {datetime.now()}\n\n{wake_out[:500_000]}"
    )
    _ok("Wake/sleep events exported")

# ═════════════════════════════════════════════════════════════════════════════
# SECTION 4 — SCREEN TIME DATABASE  (knowledgeC.db)
# ═════════════════════════════════════════════════════════════════════════════

_EPOCH_OFFSET = 978307200  # CoreData → Unix epoch

def _query_db(db_path: Path, sql: str) -> list[tuple]:
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
        cur = con.cursor()
        cur.execute(sql)
        rows = cur.fetchall()
        con.close()
        return rows
    except Exception as e:
        _warn(f"DB query failed: {e}")
        return []

def collect_screen_time() -> dict:
    """
    Returns a dict with summary stats for Claude to analyse.
    """
    _section("4 · Screen Time Database (knowledgeC.db)")

    if not KNOWLEDGE_DB.exists():
        _warn("knowledgeC.db not found — Screen Time may be off")
        return {}

    # Copy raw DB (forensic original)
    shutil.copy2(KNOWLEDGE_DB, DIRS["activity"] / "knowledgeC_raw.db")
    _ok("Raw DB copied")

    # ── App usage (all events) ────────────────────────────────────────────────
    usage_sql = """
        SELECT
            datetime(ZSTARTDATE + {e}, 'unixepoch', 'localtime') AS start_time,
            datetime(ZENDDATE   + {e}, 'unixepoch', 'localtime') AS end_time,
            CAST((ZENDDATE - ZSTARTDATE) AS INTEGER)              AS duration_seconds,
            ROUND((ZENDDATE - ZSTARTDATE)/60.0, 2)               AS duration_minutes,
            ZVALUESTRING                                           AS app_bundle_id,
            ZSTREAMNAME                                            AS event_type
        FROM ZOBJECT
        WHERE ZSTREAMNAME IN ('/app/usage', '/app/inFocus')
          AND ZVALUESTRING IS NOT NULL
        ORDER BY ZSTARTDATE DESC
    """.format(e=_EPOCH_OFFSET)

    usage_rows = _query_db(KNOWLEDGE_DB, usage_sql)
    usage_dicts = [
        {
            "start_time":    r[0],
            "end_time":      r[1],
            "duration_sec":  r[2],
            "duration_min":  r[3],
            "app":           r[4],
            "event_type":    r[5],
        }
        for r in usage_rows
    ]
    _write_csv(DIRS["activity"] / "app_usage_all.csv", usage_dicts)
    _ok(f"App usage events: {len(usage_dicts):,}")

    # ── Daily hours summary ───────────────────────────────────────────────────
    daily_sql = """
        SELECT
            date(ZSTARTDATE + {e}, 'unixepoch', 'localtime') AS work_date,
            ROUND(SUM(ZENDDATE - ZSTARTDATE)/3600.0, 2)      AS total_hours,
            COUNT(DISTINCT ZVALUESTRING)                       AS distinct_apps
        FROM ZOBJECT
        WHERE ZSTREAMNAME = '/app/inFocus'
          AND ZVALUESTRING IS NOT NULL
        GROUP BY work_date
        ORDER BY work_date DESC
    """.format(e=_EPOCH_OFFSET)

    daily_rows = _query_db(KNOWLEDGE_DB, daily_sql)
    daily_dicts = [
        {"date": r[0], "hours_active": r[1], "distinct_apps": r[2]}
        for r in daily_rows
    ]
    _write_csv(DIRS["activity"] / "daily_hours_summary.csv", daily_dicts)
    _ok(f"Daily summaries: {len(daily_dicts)} days")

    # ── Per-app daily breakdown ───────────────────────────────────────────────
    app_daily_sql = """
        SELECT
            date(ZSTARTDATE + {e}, 'unixepoch', 'localtime') AS work_date,
            ZVALUESTRING                                        AS app,
            ROUND(SUM(ZENDDATE - ZSTARTDATE)/3600.0, 2)       AS hours
        FROM ZOBJECT
        WHERE ZSTREAMNAME = '/app/inFocus'
          AND ZVALUESTRING IS NOT NULL
        GROUP BY work_date, app
        ORDER BY work_date DESC, hours DESC
    """.format(e=_EPOCH_OFFSET)

    app_daily_rows = _query_db(KNOWLEDGE_DB, app_daily_sql)
    app_daily_dicts = [
        {"date": r[0], "app": r[1], "hours": r[2]}
        for r in app_daily_rows
    ]
    _write_csv(DIRS["activity"] / "app_focus_by_day.csv", app_daily_dicts)
    _ok("Per-app daily focus exported")

    # ── Input events (proves active use, not idle) ────────────────────────────
    input_sql = """
        SELECT
            datetime(ZSTARTDATE + {e}, 'unixepoch', 'localtime') AS input_time,
            datetime(ZENDDATE   + {e}, 'unixepoch', 'localtime') AS end_time,
            ZVALUESTRING                                            AS context
        FROM ZOBJECT
        WHERE ZSTREAMNAME LIKE '/user/input%'
        ORDER BY ZSTARTDATE DESC
        LIMIT 10000
    """.format(e=_EPOCH_OFFSET)

    input_rows = _query_db(KNOWLEDGE_DB, input_sql)
    input_dicts = [
        {"input_time": r[0], "end_time": r[1], "context": r[2]}
        for r in input_rows
    ]
    _write_csv(DIRS["activity"] / "user_input_events.csv", input_dicts)
    _ok(f"Input events: {len(input_dicts):,}")

    # Screenshot Screen Time UI
    _applescript('tell application "System Settings" to activate')
    time.sleep(2)
    _screenshot("03_screen_time_ui")

    return {
        "daily_rows":      daily_dicts,
        "total_app_events": len(usage_dicts),
        "total_input_events": len(input_dicts),
    }

# ═════════════════════════════════════════════════════════════════════════════
# SECTION 5 — FILE TIMESTAMPS
# ═════════════════════════════════════════════════════════════════════════════

def collect_file_timestamps() -> list[dict]:
    _section("5 · Work File Timestamps")

    results = []
    cutoff = datetime.now() - timedelta(days=365)

    skip_dirs = {
        ".Trash", "Library/Caches", "Library/Logs",
        "Library/Application Support", "node_modules", ".git",
    }

    def _should_skip(p: Path) -> bool:
        for part in p.parts:
            if part.startswith(".") or part in skip_dirs:
                return True
        return False

    count = 0
    for root, dirs, files in os.walk(HOME):
        rp = Path(root)
        if _should_skip(rp):
            dirs.clear()
            continue
        dirs[:] = [d for d in dirs if not d.startswith(".")]
        for fname in files:
            fp = rp / fname
            if fp.suffix.lower() not in WORK_EXTENSIONS:
                continue
            try:
                mtime = datetime.fromtimestamp(fp.stat().st_mtime)
                ctime = datetime.fromtimestamp(fp.stat().st_ctime)
                if mtime < cutoff and ctime < cutoff:
                    continue
                results.append({
                    "path":     str(fp),
                    "modified": mtime.isoformat(timespec="seconds"),
                    "created":  ctime.isoformat(timespec="seconds"),
                    "size_kb":  round(fp.stat().st_size / 1024, 1),
                })
                count += 1
                if count >= 2000:
                    break
            except Exception:
                continue
        if count >= 2000:
            break

    results.sort(key=lambda x: x["modified"], reverse=True)
    _write_csv(DIRS["files"] / "work_file_timestamps.csv", results)
    _ok(f"Work files found: {len(results):,}")

    # Finder recents
    recents = _run(["defaults", "read", "com.apple.recentitems"])
    _write_text(
        DIRS["files"] / "finder_recents.txt",
        f"=== FINDER RECENTS ===\nGenerated: {datetime.now()}\n\n{recents}"
    )
    _ok("Finder recents exported")

    _applescript('tell application "Finder" to activate')
    time.sleep(1)
    _screenshot("04_finder_recents")

    return results

# ═════════════════════════════════════════════════════════════════════════════
# SECTION 6 — NETWORK / VPN HISTORY
# ═════════════════════════════════════════════════════════════════════════════

def collect_network_history():
    _section("6 · Network & VPN History")

    wifi_log = _run([
        "log", "show",
        "--predicate", 'subsystem == "com.apple.airport"',
        "--style", "syslog", "--last", "365d",
    ])
    _write_text(
        DIRS["network"] / "wifi_log.txt",
        f"=== WIFI LOG ===\nGenerated: {datetime.now()}\n\n{wifi_log[:500_000]}"
    )
    _ok("WiFi log exported")

    vpn_log = _run([
        "log", "show",
        "--predicate", 'subsystem CONTAINS "vpn" OR subsystem CONTAINS "NEVPNManager"',
        "--style", "syslog", "--last", "365d",
    ])
    _write_text(
        DIRS["network"] / "vpn_log.txt",
        f"=== VPN LOG ===\nGenerated: {datetime.now()}\n\n{vpn_log[:300_000]}"
    )
    _ok("VPN log exported")

    networks = _run(["networksetup", "-listpreferredwirelessnetworks", "en0"])
    if not networks.strip():
        networks = _run(["networksetup", "-listpreferredwirelessnetworks", "en1"])
    _write_text(
        DIRS["network"] / "known_networks.txt",
        f"=== KNOWN WIFI NETWORKS ===\nGenerated: {datetime.now()}\n\n{networks}"
    )
    _ok("Known networks listed")

# ═════════════════════════════════════════════════════════════════════════════
# SECTION 7 — APP SCREENSHOTS
# ═════════════════════════════════════════════════════════════════════════════

def _app_exists(name: str) -> bool:
    return Path(f"/Applications/{name}.app").exists()

def collect_app_screenshots():
    _section("7 · Work App Screenshots")

    # ── Outlook ───────────────────────────────────────────────────────────────
    if _app_exists("Microsoft Outlook"):
        _applescript('tell application "Microsoft Outlook" to activate')
        time.sleep(3)
        _screenshot("outlook_inbox", "app_shots")
        _ok("Outlook screenshot taken")
    else:
        _warn("Microsoft Outlook not found")

    # ── Slack ─────────────────────────────────────────────────────────────────
    if _app_exists("Slack"):
        _applescript('tell application "Slack" to activate')
        time.sleep(3)
        _screenshot("slack_main", "app_shots")
        _ok("Slack screenshot taken")
    else:
        _warn("Slack not installed — may be web")

    # ── Chrome → Google Calendar → Gmail ─────────────────────────────────────
    chrome_name = None
    for name in ["Google Chrome", "Chrome"]:
        if _app_exists(name):
            chrome_name = name
            break

    if chrome_name:
        # Google Calendar
        _applescript(f'''
            tell application "{chrome_name}"
                activate
                open location "https://calendar.google.com"
            end tell
        ''')
        time.sleep(5)
        _screenshot("google_calendar", "app_shots")
        _ok("Google Calendar screenshot taken")

        time.sleep(1)

        # Gmail
        _applescript(f'''
            tell application "{chrome_name}"
                activate
                open location "https://mail.google.com"
            end tell
        ''')
        time.sleep(5)
        _screenshot("gmail", "app_shots")
        _ok("Gmail screenshot taken")
    else:
        _warn("Google Chrome not found")

# ═════════════════════════════════════════════════════════════════════════════
# SECTION 8 — CALENDAR EXPORT
# ═════════════════════════════════════════════════════════════════════════════

def collect_calendar():
    _section("8 · Calendar")

    _applescript('tell application "Calendar" to activate')
    time.sleep(2)
    _screenshot("05_calendar", "screenshots")

    cal_list = _applescript('''
        tell application "Calendar"
            set out to ""
            repeat with c in calendars
                set out to out & name of c & " | " & name of account of c & linefeed
            end repeat
            return out
        end tell
    ''')
    _write_text(
        DIRS["calendar"] / "calendar_list.txt",
        f"=== CALENDARS ===\nGenerated: {datetime.now()}\n\n{cal_list}"
    )
    _write_text(
        DIRS["calendar"] / "EXPORT_INSTRUCTIONS.txt",
        "To export your full calendar for court submission:\n"
        "  1. Open Calendar.app\n"
        "  2. Right-click each calendar in the sidebar\n"
        "  3. Select 'Export…' → save .ics files to this folder\n\n"
        f"  Destination: {DIRS['calendar']}\n\n"
        "ICS files contain timestamped meeting invites / acceptances.\n"
    )
    _ok("Calendar list exported")

# ═════════════════════════════════════════════════════════════════════════════
# SECTION 9 — SHA-256 INTEGRITY HASHES
# ═════════════════════════════════════════════════════════════════════════════

def generate_hashes() -> dict[str, str]:
    _section("9 · SHA-256 Integrity Hashes")
    hashes: dict[str, str] = {}
    for p in sorted(BASE_DIR.rglob("*")):
        if p.is_file() and p.parent != DIRS["hashes"]:
            rel = str(p.relative_to(BASE_DIR))
            hashes[rel] = _sha256(p)

    lines = [
        "=== SHA-256 INTEGRITY MANIFEST ===",
        f"Generated  : {datetime.now()}",
        f"Collector  : {_run(['whoami']).strip()}",
        f"Machine    : {_run(['hostname']).strip()}",
        "",
        "These hashes allow a court or forensic expert to verify",
        "that no file was modified after the moment of collection.",
        "",
    ]
    for rel, h in hashes.items():
        lines.append(f"{h}  {rel}")

    hash_file = DIRS["hashes"] / "sha256_manifest.txt"
    _write_text(hash_file, "\n".join(lines))

    # Hash the manifest itself
    manifest_hash = _sha256(hash_file)
    _write_text(
        DIRS["hashes"] / "sha256_of_manifest.txt",
        f"{manifest_hash}  sha256_manifest.txt\n"
        f"Generated: {datetime.now()}\n"
    )
    _ok(f"Hashed {len(hashes):,} files")
    return hashes

# ═════════════════════════════════════════════════════════════════════════════
# SECTION 10 — CLAUDE AI ANALYSIS
# ═════════════════════════════════════════════════════════════════════════════

def _format_daily_csv(daily_rows: list[dict]) -> str:
    """Return a compact string representation for the prompt."""
    if not daily_rows:
        return "No daily data available."
    lines = ["date,hours_active,distinct_apps"]
    for r in daily_rows[:365]:          # Cap at 1 year
        lines.append(f"{r['date']},{r['hours_active']},{r['distinct_apps']}")
    return "\n".join(lines)

def _format_login_sample(login_file: Path) -> str:
    try:
        text = login_file.read_text(encoding="utf-8", errors="ignore")
        return text[:4000]
    except Exception:
        return "Login data not available."

def run_ai_analysis(
    screen_time_data: dict,
    system_identity: dict,
    file_count: int,
) -> str:
    """
    Send collected evidence to Claude for deep legal analysis.
    Returns the full analysis text.
    """
    _section("10 · Claude AI Legal Analysis")
    print("  \033[36mStreaming analysis from Claude …\033[0m\n")

    daily_csv    = _format_daily_csv(screen_time_data.get("daily_rows", []))
    login_sample = _format_login_sample(DIRS["activity"] / "login_history.txt")
    total_events = screen_time_data.get("total_app_events", 0)
    input_events = screen_time_data.get("total_input_events", 0)

    system_prompt = textwrap.dedent("""
        You are a senior Spanish labour law specialist with 20 years of litigation
        experience in the Juzgados de lo Social. You assist employees in building
        evidence bundles for unfair dismissal, unpaid overtime, and breach of
        working-time regulations.

        Relevant legal framework:
        - Estatuto de los Trabajadores (Real Decreto Legislativo 2/2015)
        - Art. 34 ET: ordinary working time ≤ 40 hours/week (annual average)
        - Art. 35 ET: overtime — must be paid or compensated; capped at 80 h/year
        - Art. 20 bis ET: right to digital disconnection outside working hours
        - RD 1561/1995 on special working-time regulations
        - Ley Orgánica 3/2018 (LOPD-GDD) — digital rights in the workplace
        - EU Working Time Directive 2003/88/EC (transposed via RD 1561/1995)

        When you receive evidence, you must:
        1. Quantify total hours, weekly averages, and overtime precisely.
        2. Identify statutory violations with the specific article breached.
        3. Flag the strongest evidence records (specific dates and hours).
        4. Assess overall evidentiary strength (Alta / Media / Baja).
        5. Write a formal court narrative in Spanish (Exposición de Hechos)
           suitable for inclusion in a demanda laboral.
        6. List any gaps in the evidence and how to remedy them.
        7. Provide tactical advice for the hearing.

        Be precise. Cite articles. Use exact numbers from the data provided.
    """).strip()

    user_message = textwrap.dedent(f"""
        CASO: Reclamación laboral — {APPLICANT}
        FECHA DE ANÁLISIS: {datetime.now().strftime("%d/%m/%Y")}
        TRIBUNAL DESTINO: Juzgado de lo Social

        ═══════════════════════════════════════
        DATOS DE ACTIVIDAD DIARIA (Screen Time)
        ═══════════════════════════════════════
        Source: macOS knowledgeC.db (/app/inFocus stream)
        Total app-usage events collected: {total_events:,}
        Total keyboard/mouse input events: {input_events:,}
        Work files modified in last 365 days: {file_count:,}

        Daily active hours (CSV):
        {daily_csv}

        ═══════════════════════════════════════
        IDENTIDAD DEL SISTEMA
        ═══════════════════════════════════════
        Machine  : {system_identity.get('hostname', 'unknown')}
        Serial   : {system_identity.get('serial', 'unknown')}
        macOS    : {system_identity.get('macos', 'unknown')}
        User     : {system_identity.get('collector', 'unknown')}
        Collected: {system_identity.get('collected', 'unknown')}

        ═══════════════════════════════════════
        HISTORIAL DE SESIONES (last / login)
        ═══════════════════════════════════════
        {login_sample}

        ═══════════════════════════════════════
        INSTRUCCIÓN
        ═══════════════════════════════════════
        Analiza todos los datos anteriores y proporciona:

        1. RESUMEN CUANTITATIVO
           - Período cubierto (fecha inicio → fecha fin)
           - Total de días con actividad registrada
           - Horas diarias promedio
           - Semanas que superan 40 horas (Art. 34 ET)
           - Horas de overtime identificadas (Art. 35 ET)
           - Trabajo en fin de semana / festivos
           - Trabajo fuera del horario laboral estándar (antes 8h / después 20h)

        2. VIOLACIONES LEGALES IDENTIFICADAS
           Por cada violación: artículo infringido, fecha(s), magnitud

        3. EVIDENCIAS MÁS SÓLIDAS
           Lista las 10 fechas/períodos con la prueba más contundente

        4. VALORACIÓN DE LA PRUEBA
           - Solidez global: Alta / Media / Baja
           - Admisibilidad: comentarios
           - Fuentes más fiables vs más débiles

        5. EXPOSICIÓN DE HECHOS (en español, estilo demanda laboral)
           Redacta los hechos probados listos para copiar en la demanda

        6. LAGUNAS EN LA PRUEBA
           Qué falta y cómo obtenerlo (registros IT, correos, etc.)

        7. RECOMENDACIONES TÁCTICAS
           Consejos para la vista oral y la estrategia procesal
    """).strip()

    full_analysis = ""
    with client.messages.stream(
        model="claude-opus-4-5",
        max_tokens=8192,
        system=system_prompt,
        messages=[{"role": "user", "content": user_message}],
    ) as stream:
        for text in stream.text_stream:
            print(text, end="", flush=True)
            full_analysis += text

    print("\n")
    _ok("AI analysis complete")

    # Save raw text
    _write_text(
        DIRS["ai"] / "legal_analysis_full.txt",
        f"=== CLAUDE AI LEGAL ANALYSIS ===\n"
        f"Model    : claude-opus-4-5\n"
        f"Generated: {datetime.now()}\n"
        f"Case     : {APPLICANT}\n\n"
        + full_analysis
    )

    return full_analysis

# ═════════════════════════════════════════════════════════════════════════════
# SECTION 11 — HTML COURT REPORT
# ═════════════════════════════════════════════════════════════════════════════

def _daily_to_chart_data(daily_rows: list[dict]) -> tuple[str, str]:
    """Return JS arrays for Chart.js (last 90 days)."""
    rows = sorted(daily_rows, key=lambda x: x["date"])[-90:]
    labels = json.dumps([r["date"] for r in rows])
    values = json.dumps([float(r["hours_active"]) for r in rows])
    return labels, values

def generate_html_report(
    system_identity: dict,
    screen_time_data: dict,
    ai_analysis: str,
    file_count: int,
    total_files_collected: int,
):
    _section("11 · HTML Court Report")

    daily_rows   = screen_time_data.get("daily_rows", [])
    total_events = screen_time_data.get("total_app_events", 0)
    input_events = screen_time_data.get("total_input_events", 0)

    labels_js, values_js = _daily_to_chart_data(daily_rows)

    # Stats for summary cards
    if daily_rows:
        hours_list   = [float(r["hours_active"]) for r in daily_rows if r["hours_active"]]
        avg_hours    = round(sum(hours_list) / len(hours_list), 1) if hours_list else 0
        max_hours    = round(max(hours_list), 1) if hours_list else 0
        overtime_days = sum(1 for h in hours_list if h > 9)
        total_hours  = round(sum(hours_list), 1)
    else:
        avg_hours = max_hours = overtime_days = total_hours = 0

    # Convert AI markdown-ish text to basic HTML paragraphs
    def _to_html(text: str) -> str:
        text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        # Bold **text**
        text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
        # Headers ### and ##
        text = re.sub(r"(?m)^### (.+)$", r"<h4>\1</h4>", text)
        text = re.sub(r"(?m)^## (.+)$",  r"<h3>\1</h3>", text)
        text = re.sub(r"(?m)^# (.+)$",   r"<h2>\1</h2>", text)
        # Line breaks to paragraphs
        paras = re.split(r"\n{2,}", text)
        return "\n".join(
            f"<p>{p.replace(chr(10), '<br>')}</p>" for p in paras if p.strip()
        )

    ai_html = _to_html(ai_analysis)

    now_str  = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
    serial   = system_identity.get("serial", "—")
    hostname = system_identity.get("hostname", "—")
    macos    = system_identity.get("macos", "—")

    html = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Prueba Laboral — {APPLICANT}</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
<style>
  :root {{
    --blue:   #1a56db;
    --green:  #057a55;
    --amber:  #c27803;
    --red:    #c81e1e;
    --bg:     #f9fafb;
    --card:   #ffffff;
    --border: #e5e7eb;
    --text:   #111827;
    --muted:  #6b7280;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: 'Segoe UI', system-ui, sans-serif; background: var(--bg);
          color: var(--text); line-height: 1.6; }}
  .banner {{
    background: linear-gradient(135deg, #1e3a5f 0%, #1a56db 100%);
    color: #fff; padding: 2.5rem 3rem;
  }}
  .banner h1 {{ font-size: 1.75rem; font-weight: 700; margin-bottom: .4rem; }}
  .banner p  {{ opacity: .85; font-size: .95rem; }}
  .badge {{
    display: inline-block; padding: .25rem .75rem; border-radius: 999px;
    font-size: .75rem; font-weight: 600; text-transform: uppercase;
    background: rgba(255,255,255,.15); color: #fff; margin-top: .75rem;
  }}
  main {{ max-width: 1100px; margin: 2rem auto; padding: 0 1.5rem; }}
  .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
             gap: 1rem; margin-bottom: 2rem; }}
  .card {{
    background: var(--card); border: 1px solid var(--border);
    border-radius: 12px; padding: 1.25rem; text-align: center;
    box-shadow: 0 1px 3px rgba(0,0,0,.07);
  }}
  .card .value {{ font-size: 2.2rem; font-weight: 700; line-height: 1.1; }}
  .card .label {{ font-size: .8rem; color: var(--muted); margin-top: .3rem; }}
  .card.blue   .value {{ color: var(--blue);  }}
  .card.green  .value {{ color: var(--green); }}
  .card.amber  .value {{ color: var(--amber); }}
  .card.red    .value {{ color: var(--red);   }}
  section {{
    background: var(--card); border: 1px solid var(--border);
    border-radius: 12px; padding: 1.75rem 2rem; margin-bottom: 1.5rem;
    box-shadow: 0 1px 3px rgba(0,0,0,.07);
  }}
  section h2 {{
    font-size: 1.15rem; font-weight: 600; margin-bottom: 1.25rem;
    padding-bottom: .6rem; border-bottom: 2px solid var(--border);
    display: flex; align-items: center; gap: .5rem;
  }}
  section h2 .icon {{ font-size: 1.3rem; }}
  .meta-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: .5rem 2rem; }}
  .meta-row {{ display: flex; justify-content: space-between;
               padding: .4rem 0; border-bottom: 1px solid var(--border); }}
  .meta-row .k {{ color: var(--muted); font-size: .85rem; }}
  .meta-row .v {{ font-weight: 500; font-size: .85rem; font-family: monospace; }}
  .chart-wrap {{ position: relative; height: 280px; }}
  .ai-analysis {{ line-height: 1.8; }}
  .ai-analysis h2 {{ color: var(--blue); border-bottom-color: var(--blue); }}
  .ai-analysis h3, .ai-analysis h4 {{
    margin: 1.2rem 0 .5rem; color: #1e3a5f;
  }}
  .ai-analysis p  {{ margin-bottom: .9rem; }}
  .ai-analysis strong {{ color: var(--blue); }}
  .file-tree {{
    background: #f3f4f6; border-radius: 8px; padding: 1rem 1.25rem;
    font-size: .82rem; font-family: monospace; line-height: 1.8;
  }}
  .hash-box {{
    background: #111; color: #a3e635; border-radius: 8px;
    padding: 1rem 1.25rem; font-family: monospace; font-size: .78rem;
    line-height: 1.8; max-height: 220px; overflow-y: auto;
  }}
  footer {{
    text-align: center; padding: 2rem; color: var(--muted); font-size: .82rem;
  }}
  @media print {{
    .banner {{ print-color-adjust: exact; -webkit-print-color-adjust: exact; }}
    section  {{ break-inside: avoid; }}
  }}
</style>
</head>
<body>

<div class="banner">
  <h1>⚖️ Expediente de Prueba Laboral</h1>
  <p>Trabajador: <strong>{APPLICANT}</strong> &nbsp;·&nbsp;
     Juzgado de lo Social &nbsp;·&nbsp; España</p>
  <p style="margin-top:.5rem">
     Máquina: <code style="opacity:.8">{hostname}</code> &nbsp;|&nbsp;
     Nº Serie: <code style="opacity:.8">{serial}</code> &nbsp;|&nbsp;
     macOS {macos}
  </p>
  <span class="badge">Generado: {now_str}</span>
  <span class="badge" style="background:rgba(255,255,255,.25)">
    Análisis IA: Claude Opus
  </span>
</div>

<main>

  <!-- Summary cards -->
  <div class="cards" style="margin-top:1.75rem">
    <div class="card blue">
      <div class="value">{total_hours:.0f}h</div>
      <div class="label">Horas totales registradas</div>
    </div>
    <div class="card {'red' if avg_hours > 9 else 'amber' if avg_hours > 8 else 'green'}">
      <div class="value">{avg_hours}h</div>
      <div class="label">Promedio horas/día</div>
    </div>
    <div class="card {'red' if overtime_days > 20 else 'amber'}">
      <div class="value">{overtime_days}</div>
      <div class="label">Días >9 horas</div>
    </div>
    <div class="card blue">
      <div class="value">{len(daily_rows)}</div>
      <div class="label">Días con actividad</div>
    </div>
    <div class="card green">
      <div class="value">{total_events:,}</div>
      <div class="label">Eventos de app (Screen Time)</div>
    </div>
    <div class="card green">
      <div class="value">{input_events:,}</div>
      <div class="label">Eventos de teclado/ratón</div>
    </div>
    <div class="card green">
      <div class="value">{file_count:,}</div>
      <div class="label">Archivos de trabajo (365 días)</div>
    </div>
    <div class="card blue">
      <div class="value">{total_files_collected:,}</div>
      <div class="label">Archivos en bundle</div>
    </div>
  </div>

  <!-- Activity chart -->
  <section>
    <h2><span class="icon">📊</span> Actividad Diaria — Últimos 90 Días</h2>
    <div class="chart-wrap">
      <canvas id="activityChart"></canvas>
    </div>
  </section>

  <!-- AI Analysis -->
  <section class="ai-analysis">
    <h2><span class="icon">🤖</span> Análisis Legal — Claude AI (Opus)</h2>
    {ai_html}
  </section>

  <!-- System identity -->
  <section>
    <h2><span class="icon">🖥️</span> Identidad del Sistema</h2>
    <div class="meta-grid">
      <div>
        <div class="meta-row"><span class="k">Trabajador</span>
          <span class="v">{APPLICANT}</span></div>
        <div class="meta-row"><span class="k">Usuario macOS</span>
          <span class="v">{system_identity.get('collector','—')}</span></div>
        <div class="meta-row"><span class="k">Hostname</span>
          <span class="v">{hostname}</span></div>
        <div class="meta-row"><span class="k">Nº Serie</span>
          <span class="v">{serial}</span></div>
      </div>
      <div>
        <div class="meta-row"><span class="k">macOS</span>
          <span class="v">{macos}</span></div>
        <div class="meta-row"><span class="k">Fecha de recogida</span>
          <span class="v">{now_str}</span></div>
        <div class="meta-row"><span class="k">Archivos en bundle</span>
          <span class="v">{total_files_collected:,}</span></div>
      </div>
    </div>
  </section>

  <!-- Evidence tree -->
  <section>
    <h2><span class="icon">📁</span> Estructura del Bundle de Pruebas</h2>
    <div class="file-tree">
EVIDENCE_{TIMESTAMP}/<br>
├── 01_screenshots/          ← Capturas con reloj del sistema<br>
├── 02_system_identity/      ← Nº serie, macOS, usuario<br>
├── 03_work_activity/        ← Screen Time DB, login, wake/sleep<br>
│   ├── app_usage_all.csv<br>
│   ├── daily_hours_summary.csv<br>
│   ├── app_focus_by_day.csv<br>
│   └── user_input_events.csv<br>
├── 04_file_timestamps/      ← Fechas de archivos de trabajo<br>
├── 05_network_history/      ← WiFi &amp; VPN<br>
├── 06_app_screenshots/      ← Outlook, Slack, Gmail, Calendar<br>
├── 07_calendar_export/      ← Lista de calendarios + instrucciones ICS<br>
├── 08_integrity_hashes/     ← SHA-256 de todos los archivos<br>
├── 09_ai_analysis/          ← Análisis completo de Claude<br>
└── COURT_REPORT.html        ← Este informe
    </div>
  </section>

  <!-- Integrity -->
  <section>
    <h2><span class="icon">🔐</span> Integridad Forense (SHA-256)</h2>
    <p style="font-size:.9rem;color:var(--muted);margin-bottom:1rem">
      Cada archivo del bundle tiene un hash SHA-256 registrado en el momento
      de la recogida. Cualquier modificación posterior invalidaría el hash,
      lo que permite a un perito forense certificar la autenticidad de la prueba.
    </p>
    <div class="hash-box" id="hashBox">
      Cargando hashes… (ver 08_integrity_hashes/sha256_manifest.txt)
    </div>
    <p style="font-size:.8rem;color:var(--muted);margin-top:.75rem">
      Para verificar: <code>shasum -a 256 -c 08_integrity_hashes/sha256_manifest.txt</code>
    </p>
  </section>

</main>

<footer>
  Generado por Evidence Collector &amp; Analyser · Anthropic Claude Opus ·
  {now_str} · Para uso en procedimiento laboral español
</footer>

<script>
const ctx = document.getElementById('activityChart').getContext('2d');
new Chart(ctx, {{
  type: 'bar',
  data: {{
    labels: {labels_js},
    datasets: [{{
      label: 'Horas activas',
      data: {values_js},
      backgroundColor: function(ctx) {{
        const v = ctx.raw;
        if (v > 10) return 'rgba(200,30,30,0.75)';
        if (v > 9)  return 'rgba(194,120,3,0.75)';
        return 'rgba(26,86,219,0.65)';
      }},
      borderRadius: 4,
    }}]
  }},
  options: {{
    responsive: true,
    maintainAspectRatio: false,
    plugins: {{
      legend: {{ display: false }},
      tooltip: {{
        callbacks: {{
          label: ctx => `${{ctx.raw}}h activas`
        }}
      }}
    }},
    scales: {{
      y: {{
        beginAtZero: true,
        max: 16,
        ticks: {{ callback: v => v + 'h' }},
        grid: {{ color: '#f0f0f0' }}
      }},
      x: {{
        ticks: {{
          maxRotation: 45,
          font: {{ size: 10 }}
        }}
      }}
    }}
  }}
}});
</script>
</body>
</html>"""

    _write_text(HTML_REPORT, html)
    _ok(f"HTML report: {HTML_REPORT}")

# ═════════════════════════════════════════════════════════════════════════════
# MASTER MANIFEST
# ═════════════════════════════════════════════════════════════════════════════

def write_manifest(system_identity: dict, total_files: int):
    lines = [
        "╔══════════════════════════════════════════════════════════╗",
        "║   EVIDENCE BUNDLE — SPANISH LABOUR COURT                ║",
        "╚══════════════════════════════════════════════════════════╝",
        "",
        f"Applicant : {APPLICANT}",
        f"Collected : {datetime.now()}",
        f"Machine   : {system_identity.get('hostname','—')}",
        f"Serial    : {system_identity.get('serial','—')}",
        f"macOS     : {system_identity.get('macos','—')}",
        f"User      : {system_identity.get('collector','—')}",
        f"Files     : {total_files:,}",
        "",
        "── Key Evidence Files ──────────────────────────────────────",
        "  03_work_activity/daily_hours_summary.csv   Daily work hours",
        "  03_work_activity/app_usage_all.csv         Every app with timestamps",
        "  03_work_activity/user_input_events.csv     Active keyboard/mouse use",
        "  03_work_activity/login_history.txt         Login/logout records",
        "  09_ai_analysis/legal_analysis_full.txt     Claude's legal analysis",
        "  COURT_REPORT.html                          Full interactive report",
        "",
        "── Forensic Integrity ──────────────────────────────────────",
        "  08_integrity_hashes/sha256_manifest.txt",
        "  Verify: shasum -a 256 -c 08_integrity_hashes/sha256_manifest.txt",
        "",
        "═══════════════════════════════════════════════════════════",
    ]
    _write_text(MANIFEST, "\n".join(lines))

# ═════════════════════════════════════════════════════════════════════════════
# MAIN
# ═════════════════════════════════════════════════════════════════════════════

def main():
    import platform
    if platform.system() != "Darwin":
        print("⚠  This script is designed for macOS.")
        sys.exit(1)

    # Banner
    print("\033[1m\033[36m")
    print("╔══════════════════════════════════════════════════════════════╗")
    print("║   INTELLIGENT EVIDENCE COLLECTOR — SPANISH LABOUR COURT     ║")
    print("║   Powered by Anthropic Claude SDK                           ║")
    print("╚══════════════════════════════════════════════════════════════╝")
    print("\033[0m")
    print(f"  Output  : {BASE_DIR}")
    print(f"  Started : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  Model   : claude-opus-4-5")
    print()
    print("  \033[33mDo not touch the mouse while screenshots are taken.\033[0m\n")

    _mkdir()

    # ── Collection ────────────────────────────────────────────────────────────
    collect_desktop_screenshots()
    system_identity = collect_system_identity()
    collect_login_history()
    screen_time_data = collect_screen_time()
    file_records     = collect_file_timestamps()
    collect_network_history()
    collect_app_screenshots()
    collect_calendar()

    # ── AI Analysis ───────────────────────────────────────────────────────────
    ai_analysis = run_ai_analysis(
        screen_time_data=screen_time_data,
        system_identity=system_identity,
        file_count=len(file_records),
    )

    # ── HTML report (needs AI analysis) ──────────────────────────────────────
    generate_html_report(
        system_identity=system_identity,
        screen_time_data=screen_time_data,
        ai_analysis=ai_analysis,
        file_count=len(file_records),
        total_files_collected=sum(
            1 for _ in BASE_DIR.rglob("*") if _.is_file()
        ),
    )

    # ── Hashes (must be last) ─────────────────────────────────────────────────
    hashes = generate_hashes()

    # ── Manifest ─────────────────────────────────────────────────────────────
    total_files = sum(1 for _ in BASE_DIR.rglob("*") if _.is_file())
    write_manifest(system_identity, total_files)

    # ── Closing screenshots ───────────────────────────────────────────────────
    _section("12 · Closing Screenshots")
    subprocess.run(["open", str(BASE_DIR)])
    time.sleep(1)
    _screenshot("99_final_desktop")

    # ── Done ──────────────────────────────────────────────────────────────────
    print()
    print("\033[32m\033[1m")
    print("╔══════════════════════════════════════════════════════════════╗")
    print("║                  COLLECTION COMPLETE ✓                      ║")
    print("╚══════════════════════════════════════════════════════════════╝")
    print("\033[0m")
    print(f"  📁  Evidence folder : {BASE_DIR}")
    print(f"  📄  Court report    : {HTML_REPORT}")
    print(f"  📊  Files collected : {total_files:,}")
    print(f"  🔐  SHA-256 hashes  : {len(hashes):,} files hashed")
    print()
    print("  \033[33mNEXT STEPS:\033[0m")
    print("  1. Open COURT_REPORT.html in your browser — share this with your lawyer")
    print("  2. Export your calendar ICS files to 07_calendar_export/")
    print("  3. Request VPN/IT logs from your company's IT department")
    print("  4. Keep one read-only copy — never modify (the hashes prove integrity)")
    print()

    # Open HTML report
    subprocess.run(["open", str(HTML_REPORT)])


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
╔══════════════════════════════════════════════════════════════════════════════╗
║           WIZ CASE EVIDENCE ANALYSIS TOOL  v2.0                            ║
║           Powered by Anthropic Claude SDK                                   ║
╠══════════════════════════════════════════════════════════════════════════════╣
║  Applicant : D. Jona Apelbaum  (NIE Y2237309K)                             ║
║  Case type : Art. 50 ET + Cesión Ilegal + Tutela DDFF                      ║
║  Jurisdiction: SMAC – Comunidad de Madrid                                   ║
╚══════════════════════════════════════════════════════════════════════════════╝

WHAT THIS PROGRAM DOES
──────────────────────
1.  Parses your 2.1 GB email archive (mbox) → overtime statistics, identifies
    communications from known harassers, flags out-of-hours messages.
2.  Reads every screenshot (WhatsApp, Google Meet, macOS) with Claude Vision →
    extracts mobbing incidents, timestamps, emotional distress evidence.
3.  Analyses git commit history → proves after-hours and nocturnal work.
4.  Queries macOS Screen Time database (knowledgeC.db) → per-app daily hours.
5.  Reads system login/logout logs → corroborates work sessions.
6.  Calls Claude with all aggregated evidence → generates legal narratives
    (Spanish + English) for each claim.
7.  Produces a single, self-contained HTML report ready for your lawyer.

HOW TO RUN
──────────
    # Install dependency (once)
    pip install anthropic

    # Set your Anthropic API key
    export ANTHROPIC_API_KEY="sk-ant-..."

    # Run — point to your Wiz evidence folder
    python3 analyze_wiz_evidence.py --wiz-folder "/path/to/Wiz"

    # Or run from this file's directory (auto-detects)
    python3 analyze_wiz_evidence.py

OUTPUT
──────
    ~/Desktop/WIZ_REPORT_<timestamp>/
        index.html          ← main report (open in browser)
        evidence.json       ← structured evidence data
        MANIFEST.txt        ← SHA-256 integrity hashes
"""

# ─── stdlib ───────────────────────────────────────────────────────────────────
import os, sys, json, sqlite3, subprocess, hashlib, mailbox, csv, argparse
import re, base64, email.utils, io, textwrap, traceback
from pathlib import Path
from datetime import datetime, timezone, timedelta
from collections import defaultdict, Counter
from typing import Optional, Dict, List, Tuple, Any

# ─── auto-install anthropic ───────────────────────────────────────────────────
try:
    import anthropic
except ImportError:
    print("Installing anthropic SDK…")
    subprocess.check_call([sys.executable, "-m", "pip", "install", "anthropic", "--quiet"])
    import anthropic

# ═════════════════════════════════════════════════════════════════════════════
# CONFIGURATION
# ═════════════════════════════════════════════════════════════════════════════

CASE = {
    "applicant":       "D. Jona Apelbaum",
    "nie":             "Y2237309K",
    "email":           "jona.apelbaum@wiz.io",
    "lawyer":          "D. Jorge Carlos Álvarez Miñano",
    "firm":            "Stambaugh&Álvarez SLP",
    "employer_formal": "LETSDEEL SPAIN S.L.U. (CIF B09984311)",
    "employer_real":   "WIZ, INC. (LEI 6488C2T08TXT755U3P86)",
    "start_date":      "2025-02-05",
    "position":        "Manager, Enterprise Solutions Engineers",
    "salary_annual":   272702.84,
    "salary_fixed":    150000.0,
    "hours_contracted":40,
    "jurisdiction":    "SMAC – Comunidad de Madrid",
    "claims": [
        "Art. 50 ET — Extinción por incumplimiento grave del empresario",
        "Art. 43 ET — Cesión ilegal de trabajadores (Deel → WIZ)",
        "Art. 14 CE — Tutela de derechos fundamentales (igualdad)",
        "Art. 15 CE — Integridad moral y protección de la salud",
        "Indemnización por daños morales",
    ]
}

# Key individuals from the papeleta de conciliación
HARASSERS = {
    "marzuk":    {"name": "D. Yossi Marzuk",     "role": "Head of Field (Outpost)", "severity": "CRITICAL",
                  "description": "Llamadas con gritos, insultos y trato vejatorio. Episodio clave 11/11/2025."},
    "carbonell": {"name": "D. Tomás Carbonell",  "role": "Regional Vice President", "severity": "HIGH",
                  "description": "Presión autoritaria. Exigió email negativo sobre compañero ('porque yo te lo digo'). Calificó negativa como 'red flag'."},
    "rodriguez": {"name": "D. Iago Rodríguez",   "role": "Account Executive",       "severity": "HIGH",
                  "description": "Asignación desproporcionada de reuniones. Generó jornadas nocturnas sistemáticas."},
    "molinos":   {"name": "D. Javier Molinos",   "role": "Sales Manager",           "severity": "MEDIUM",
                  "description": "Supervisor de Iago Rodríguez. Coresponsable del régimen de carga excesiva."},
}

# Spanish labour law limits
LEGAL = {
    "daily_max_hours":         10,      # Art. 34.3 ET
    "weekly_max_hours":        40,      # Art. 34.1 ET
    "annual_overtime_max":     80,      # Art. 35.2 ET
    "min_rest_between_days_h": 12,      # Art. 34.3 ET
    "weekly_rest_days":        1.5,     # Art. 37.1 ET
}

WORK_START = 9    # 09:00 local
WORK_END   = 18   # 18:00 local

# ═════════════════════════════════════════════════════════════════════════════
# UTILITIES
# ═════════════════════════════════════════════════════════════════════════════

CYAN = "\033[36m"; GREEN = "\033[32m"; YELLOW = "\033[33m"
RED  = "\033[31m"; BOLD  = "\033[1m";  NC    = "\033[0m"

def log(msg:str, color:str=NC):     print(f"  {color}{msg}{NC}")
def section(title:str):             print(f"\n{CYAN}{BOLD}▶ {title}{NC}")
def ok(msg:str):                    log(f"✓ {msg}", GREEN)
def warn(msg:str):                  log(f"⚠  {msg}", YELLOW)
def err(msg:str):                   log(f"✗  {msg}", RED)

def sha256(path: Path) -> str:
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
    except Exception:
        return "ERROR"
    return h.hexdigest()

def is_weekend(dt: datetime) -> bool:
    return dt.weekday() >= 5

def is_outside_hours(dt: datetime) -> bool:
    return dt.hour < WORK_START or dt.hour >= WORK_END

def is_nocturnal(dt: datetime) -> bool:
    return dt.hour >= 22 or dt.hour < 7

def encode_image_b64(path: Path) -> Optional[str]:
    try:
        with open(path, "rb") as f:
            return base64.standard_b64encode(f.read()).decode("utf-8")
    except Exception:
        return None

def image_media_type(path: Path) -> str:
    ext = path.suffix.lower()
    return {"jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
            ".gif": "image/gif", ".webp": "image/webp"}.get(ext, "image/png")

# ═════════════════════════════════════════════════════════════════════════════
# 1 · EMAIL ANALYSIS  (mbox)
# ═════════════════════════════════════════════════════════════════════════════

def analyze_emails(mbox_path: Path) -> Dict:
    """
    Stream through the mbox without loading it all into memory.
    Returns statistics + sampled messages for Claude review.
    """
    section("Analysing email archive")
    if not mbox_path.exists():
        warn(f"mbox not found: {mbox_path}")
        return {}

    stats = {
        "total_messages": 0,
        "date_range": {"first": None, "last": None},
        "by_hour":    defaultdict(int),
        "by_weekday": defaultdict(int),
        "by_month":   defaultdict(int),
        "outside_hours": 0,
        "weekends":   0,
        "nocturnal":  0,
        "from_harassers": [],   # sampled full content
        "after_midnight": [],   # sampled full content
        "weekend_samples": [],
        "harasser_domains": Counter(),
        "subjects_late": [],
    }

    harasser_keywords = ["marzuk", "carbonell", "rodriguez", "molinos",
                         "yossi", "tomas", "iago", "javier"]
    wiz_domains = ["@wiz.io", "@wiz.com"]

    log(f"Streaming {mbox_path}  ({mbox_path.stat().st_size // 1_048_576} MB) …")

    try:
        mb = mailbox.mbox(str(mbox_path))
        for msg in mb:
            try:
                date_str = msg.get("Date", "")
                if not date_str:
                    continue
                try:
                    parsed = email.utils.parsedate_to_datetime(date_str)
                    dt = parsed.astimezone(timezone.utc).replace(tzinfo=None)
                except Exception:
                    continue

                stats["total_messages"] += 1
                stats["by_hour"][dt.hour] += 1
                stats["by_weekday"][dt.weekday()] += 1
                stats["by_month"][dt.strftime("%Y-%m")] += 1

                if stats["date_range"]["first"] is None or dt < stats["date_range"]["first"]:
                    stats["date_range"]["first"] = dt
                if stats["date_range"]["last"] is None or dt > stats["date_range"]["last"]:
                    stats["date_range"]["last"] = dt

                if is_outside_hours(dt):
                    stats["outside_hours"] += 1
                if is_weekend(dt):
                    stats["weekends"] += 1
                if is_nocturnal(dt):
                    stats["nocturnal"] += 1

                sender   = str(msg.get("From", "")).lower()
                subject  = str(msg.get("Subject", ""))
                is_harasser_msg = any(k in sender for k in harasser_keywords)
                is_wiz    = any(d in sender for d in wiz_domains)

                # Sample after-midnight messages (max 50)
                if dt.hour < 5 and len(stats["after_midnight"]) < 50:
                    body_sample = _get_body_sample(msg, 400)
                    stats["after_midnight"].append({
                        "date": dt.isoformat(), "from": sender,
                        "subject": subject, "body": body_sample
                    })

                # Sample harasser messages (max 80)
                if is_harasser_msg and len(stats["from_harassers"]) < 80:
                    body_sample = _get_body_sample(msg, 600)
                    stats["from_harassers"].append({
                        "date": dt.isoformat(), "from": sender,
                        "subject": subject, "body": body_sample
                    })
                    if is_wiz:
                        for d in wiz_domains:
                            if d in sender:
                                stats["harasser_domains"][sender] += 1

                # Sample weekend work messages
                if is_weekend(dt) and is_wiz and len(stats["weekend_samples"]) < 30:
                    stats["weekend_samples"].append({
                        "date": dt.isoformat(), "from": sender, "subject": subject
                    })

            except Exception:
                continue

    except Exception as e:
        err(f"mbox error: {e}")

    ok(f"Emails parsed: {stats['total_messages']:,}")
    ok(f"  Outside work hours: {stats['outside_hours']:,}  ({100*stats['outside_hours']//max(1,stats['total_messages'])}%)")
    ok(f"  Weekends: {stats['weekends']:,}")
    ok(f"  Nocturnal (22h-07h): {stats['nocturnal']:,}")
    ok(f"  From known harassers: {len(stats['from_harassers'])}")

    # Convert defaultdict for JSON serialisation
    stats["by_hour"]    = dict(stats["by_hour"])
    stats["by_weekday"] = dict(stats["by_weekday"])
    stats["by_month"]   = dict(stats["by_month"])
    return stats


def _get_body_sample(msg, max_chars: int = 400) -> str:
    """Extract a plain-text sample from a message."""
    try:
        if msg.is_multipart():
            for part in msg.walk():
                ct = part.get_content_type()
                if ct == "text/plain":
                    payload = part.get_payload(decode=True)
                    if payload:
                        return payload.decode("utf-8", errors="replace")[:max_chars]
        else:
            payload = msg.get_payload(decode=True)
            if payload:
                return payload.decode("utf-8", errors="replace")[:max_chars]
    except Exception:
        pass
    return ""


# ═════════════════════════════════════════════════════════════════════════════
# 2 · SCREENSHOT ANALYSIS  (Claude Vision)
# ═════════════════════════════════════════════════════════════════════════════

def analyze_screenshots(screenshot_dir: Path, client: anthropic.Anthropic) -> List[Dict]:
    """
    Send every screenshot to Claude Vision and extract legal evidence.
    """
    section("Analysing screenshots with Claude Vision")
    results = []

    image_files = sorted([
        p for p in screenshot_dir.iterdir()
        if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
        and not p.name.startswith(".")
    ])

    if not image_files:
        warn(f"No images found in {screenshot_dir}")
        return results

    log(f"Found {len(image_files)} screenshots — analysing each with Claude Vision…")

    VISION_PROMPT = """You are a Spanish labour law expert analysing evidence for a court case (SMAC – Madrid).
The worker is Jona Apelbaum, employed as Manager of Enterprise Solutions Engineers at WIZ, INC. via Deel.
The case involves:
  A) Systematic overtime (avg 68.7h/week, legal max 40h)
  B) Mobbing / hostigamiento laboral by Yossi Marzuk (Head of Field), Tomás Carbonell (RVP), Iago Rodríguez (AE)
  C) Art. 50 ET contract termination + fundamental rights violations

For this screenshot, provide a JSON response with:
{
  "description": "1-2 sentence factual description of what is shown",
  "timestamp_visible": "any date/time visible in the image or null",
  "persons_identified": ["names or roles visible"],
  "overtime_evidence": "description of any overtime evidence shown, or null",
  "mobbing_evidence": "description of any harassment/pressure/hostile behaviour, or null",
  "emotional_distress": "evidence of psychological distress or impact, or null",
  "key_quote": "most legally significant text visible verbatim, or null",
  "legal_relevance": "HIGH / MEDIUM / LOW",
  "legal_relevance_reason": "why this is or is not significant for the case",
  "recommended_exhibit_label": "suggested exhibit label e.g. DOC-01"
}
Respond ONLY with valid JSON, no markdown fences."""

    for i, img_path in enumerate(image_files, 1):
        log(f"  [{i}/{len(image_files)}] {img_path.name}")
        b64 = encode_image_b64(img_path)
        if not b64:
            warn(f"  Could not read {img_path.name}")
            continue
        try:
            resp = client.messages.create(
                model="claude-opus-4-6",
                max_tokens=800,
                messages=[{
                    "role": "user",
                    "content": [
                        {"type": "image",
                         "source": {"type": "base64",
                                    "media_type": image_media_type(img_path),
                                    "data": b64}},
                        {"type": "text", "text": VISION_PROMPT}
                    ]
                }]
            )
            raw = resp.content[0].text.strip()
            # strip any accidental fences
            raw = re.sub(r"^```json\s*", "", raw); raw = re.sub(r"\s*```$", "", raw)
            analysis = json.loads(raw)
            analysis["file"] = img_path.name
            analysis["file_path"] = str(img_path)
            results.append(analysis)
            if analysis.get("legal_relevance") == "HIGH":
                ok(f"    ↳ HIGH relevance: {analysis.get('legal_relevance_reason','')[:80]}")
        except json.JSONDecodeError:
            warn(f"  Claude returned non-JSON for {img_path.name} — storing raw")
            results.append({"file": img_path.name, "raw": raw, "legal_relevance": "UNKNOWN"})
        except Exception as e:
            err(f"  Vision API error for {img_path.name}: {e}")

    high = sum(1 for r in results if r.get("legal_relevance") == "HIGH")
    ok(f"Screenshots analysed: {len(results)}  ({high} HIGH relevance)")
    return results


# ═════════════════════════════════════════════════════════════════════════════
# 3 · GIT HISTORY ANALYSIS
# ═════════════════════════════════════════════════════════════════════════════

def analyze_git(repo_path: Path) -> Dict:
    """Parse git log to find after-hours and weekend commits."""
    section("Analysing git commit history")
    if not (repo_path / ".git").exists():
        warn(f"No git repo at {repo_path}")
        return {}

    try:
        result = subprocess.run(
            ["git", "log", "--all", "--format=%H\t%ai\t%s\t%an"],
            cwd=str(repo_path), capture_output=True, text=True, timeout=30
        )
        lines = [l for l in result.stdout.splitlines() if l.strip()]
    except Exception as e:
        err(f"git log failed: {e}")
        return {}

    commits = []
    after_hours = []
    weekend_commits = []
    nocturnal_commits = []

    for line in lines:
        parts = line.split("\t", 3)
        if len(parts) < 3:
            continue
        sha, date_str, subject = parts[0], parts[1], parts[2]
        author = parts[3] if len(parts) > 3 else ""
        try:
            dt = datetime.fromisoformat(date_str.replace(" ", "T"))
        except Exception:
            continue

        entry = {"sha": sha[:8], "date": dt.isoformat(), "subject": subject, "author": author}
        commits.append(entry)

        if is_outside_hours(dt):
            after_hours.append(entry)
        if is_weekend(dt):
            weekend_commits.append(entry)
        if is_nocturnal(dt):
            nocturnal_commits.append(entry)

    ok(f"Commits: {len(commits)}")
    ok(f"  After hours (before {WORK_START}h or after {WORK_END}h): {len(after_hours)}")
    ok(f"  Weekends: {len(weekend_commits)}")
    ok(f"  Nocturnal (22h-07h): {len(nocturnal_commits)}")

    if nocturnal_commits:
        log("  Notable nocturnal commits:")
        for c in sorted(nocturnal_commits, key=lambda x: x["date"])[:8]:
            log(f"    {c['date'][:16]}  {c['subject'][:70]}")

    return {
        "total_commits": len(commits),
        "after_hours_count": len(after_hours),
        "weekend_count": len(weekend_commits),
        "nocturnal_count": len(nocturnal_commits),
        "after_hours_commits": after_hours,
        "nocturnal_commits": nocturnal_commits,
        "repo_path": str(repo_path),
        "all_commits": commits,
    }


# ═════════════════════════════════════════════════════════════════════════════
# 4 · macOS SCREEN TIME (knowledgeC.db)
# ═════════════════════════════════════════════════════════════════════════════

def analyze_screen_time(db_path: Optional[Path] = None) -> Dict:
    """Query the macOS Screen Time database for app usage."""
    section("Analysing macOS Screen Time database")

    if db_path is None:
        db_path = Path.home() / "Library/Application Support/Knowledge/knowledgeC.db"

    if not db_path.exists():
        warn(f"Screen Time DB not found: {db_path}")
        return {"available": False}

    try:
        conn = sqlite3.connect(str(db_path))
        conn.row_factory = sqlite3.Row

        # Daily hours summary
        daily = conn.execute("""
            SELECT
                date(ZOBJECT.ZSTARTDATE + 978307200, 'unixepoch', 'localtime') AS work_date,
                ROUND(SUM(ZOBJECT.ZENDDATE - ZOBJECT.ZSTARTDATE) / 3600.0, 2)  AS total_hours,
                COUNT(DISTINCT ZOBJECT.ZVALUESTRING)                            AS apps_used
            FROM ZOBJECT
            WHERE ZOBJECT.ZSTREAMNAME = '/app/inFocus'
              AND ZOBJECT.ZVALUESTRING IS NOT NULL
            GROUP BY work_date
            ORDER BY work_date DESC
        """).fetchall()

        # Nocturnal app usage
        nocturnal = conn.execute("""
            SELECT
                datetime(ZOBJECT.ZSTARTDATE + 978307200, 'unixepoch', 'localtime') AS start_time,
                ROUND((ZOBJECT.ZENDDATE - ZOBJECT.ZSTARTDATE) / 60.0, 1)           AS duration_min,
                ZOBJECT.ZVALUESTRING                                                 AS app
            FROM ZOBJECT
            WHERE ZOBJECT.ZSTREAMNAME = '/app/inFocus'
              AND (CAST(strftime('%H', datetime(ZOBJECT.ZSTARTDATE + 978307200,'unixepoch','localtime')) AS INTEGER) >= 22
                OR CAST(strftime('%H', datetime(ZOBJECT.ZSTARTDATE + 978307200,'unixepoch','localtime')) AS INTEGER) < 7)
            ORDER BY ZOBJECT.ZSTARTDATE DESC
            LIMIT 500
        """).fetchall()

        conn.close()

        daily_list = [dict(r) for r in daily]
        noc_list   = [dict(r) for r in nocturnal]

        # Stats
        hours_by_day = {r["work_date"]: r["total_hours"] for r in daily_list}
        over_10h = sum(1 for h in hours_by_day.values() if h > 10)
        over_12h = sum(1 for h in hours_by_day.values() if h > 12)
        avg_hours = round(sum(hours_by_day.values()) / max(1, len(hours_by_day)), 1)

        ok(f"Screen Time data loaded: {len(daily_list)} days")
        ok(f"  Average daily hours:    {avg_hours}h")
        ok(f"  Days >10h (legal max):  {over_10h}")
        ok(f"  Days >12h:              {over_12h}")
        ok(f"  Nocturnal sessions:     {len(noc_list)}")

        return {
            "available": True,
            "daily_summary": daily_list,
            "nocturnal_sessions": noc_list,
            "stats": {
                "days_recorded": len(daily_list),
                "average_daily_hours": avg_hours,
                "days_over_10h": over_10h,
                "days_over_12h": over_12h,
                "nocturnal_session_count": len(noc_list),
            }
        }

    except Exception as e:
        err(f"Screen Time error: {e}")
        return {"available": False, "error": str(e)}


# ═════════════════════════════════════════════════════════════════════════════
# 5 · SYSTEM LOGIN / LOGOUT HISTORY  (macOS)
# ═════════════════════════════════════════════════════════════════════════════

def analyze_system_logins() -> Dict:
    section("Analysing system login/logout history")
    result = {"logins": [], "weekends": [], "nocturnal": []}

    try:
        out = subprocess.run(["last", "-F"], capture_output=True, text=True, timeout=15)
        lines = out.stdout.splitlines()
        result["raw_last"] = "\n".join(lines[:200])

        for line in lines:
            if not line.strip() or "wtmp" in line:
                continue
            # Try to extract date from 'last' output
            parts = line.split()
            if len(parts) < 5:
                continue
            try:
                # last -F format: user  tty  host  Day Mon DD HH:MM:SS YYYY
                date_part = " ".join(parts[3:8])
                dt = datetime.strptime(date_part, "%a %b %d %H:%M:%S %Y")
                entry = {"line": line.strip()[:100], "date": dt.isoformat()}
                result["logins"].append(entry)
                if is_weekend(dt):
                    result["weekends"].append(entry)
                if is_nocturnal(dt):
                    result["nocturnal"].append(entry)
            except Exception:
                continue

        ok(f"Login events parsed: {len(result['logins'])}")
        ok(f"  Weekend logins:   {len(result['weekends'])}")
        ok(f"  Nocturnal logins: {len(result['nocturnal'])}")
    except Exception as e:
        warn(f"Login history unavailable: {e}")

    return result


# ═════════════════════════════════════════════════════════════════════════════
# 6 · CLAUDE AI ANALYSIS ENGINE
# ═════════════════════════════════════════════════════════════════════════════

def run_ai_analysis(evidence: Dict, client: anthropic.Anthropic) -> Dict:
    """
    Send aggregated evidence to Claude for legal analysis.
    Returns structured findings for each claim.
    """
    section("Running Claude AI legal analysis")
    findings = {}

    # ── 6a. Overtime analysis ──────────────────────────────────────────────
    log("  Analysing overtime patterns…")
    overtime_prompt = f"""
You are a Spanish labour law specialist preparing evidence for a court case.

CASE: Jona Apelbaum v. LETSDEEL SPAIN S.L.U. + WIZ, INC. (SMAC Madrid)
CLAIMS: Art. 50 ET (extinction by employer breach) + fundamental rights (Art. 14 & 15 CE)
KEY FACTS FROM PAPELETA:
- Contracted: 40h/week from February 5, 2024
- Reality: avg 68.7h/week (approx 30h overtime/week)
- Dec 2024–Dec 2025: 3,000 total hours, 1,859 overtime hours
- 72 weekend days worked
- 119 days with >12h daily (legal max: 10h per Art. 34.3 ET)
- 227 nocturnal activities
- ~800 meetings outside theoretical work hours
- 1,568 professional activities outside work hours
- Led to Incapacidad Temporal (sick leave) for burnout/mental health

EMAIL ARCHIVE STATISTICS (from {evidence.get('emails',{}).get('total_messages',0):,} emails):
- Outside work hours: {evidence.get('emails',{}).get('outside_hours',0):,}
- Weekends: {evidence.get('emails',{}).get('weekends',0):,}
- Nocturnal: {evidence.get('emails',{}).get('nocturnal',0):,}

GIT HISTORY (work repository se-tools-agent @ github.com/wiz-sec):
- After-hours commits: {evidence.get('git',{}).get('after_hours_count',0)}
- Weekend commits: {evidence.get('git',{}).get('weekend_count',0)}
- Nocturnal commits (22h-07h): {evidence.get('git',{}).get('nocturnal_count',0)}
Notable nocturnal commits: {json.dumps(evidence.get('git',{}).get('nocturnal_commits',[])[:5], indent=2)}

SCREEN TIME (macOS): {json.dumps(evidence.get('screen_time',{}).get('stats',{}), indent=2)}

Provide a detailed legal analysis with:
1. Quantified overtime violations (Art. 34.1, 34.3, 35.2 ET)
2. Violations of digital disconnection right (Art. 88 LOPD)
3. Weekly rest violations (Art. 37.1 ET)
4. Health/safety obligations breach (Art. 14 LPRL)
5. Strongest pieces of evidence to highlight
6. A paragraph in SPANISH suitable for the court demanda
7. Compensation estimate basis (hours × applicable rate + LISOS sanctions)

Be specific, cite exact articles, and flag which evidence is most compelling.
"""

    try:
        resp = client.messages.create(
            model="claude-opus-4-6", max_tokens=2000,
            messages=[{"role": "user", "content": overtime_prompt}]
        )
        findings["overtime_analysis"] = resp.content[0].text
        ok("  Overtime analysis complete")
    except Exception as e:
        err(f"  Overtime analysis failed: {e}")
        findings["overtime_analysis"] = f"Error: {e}"

    # ── 6b. Mobbing analysis ───────────────────────────────────────────────
    log("  Analysing mobbing / hostigamiento evidence…")

    # Summarise screenshot findings for prompt
    screenshot_summary = []
    for s in evidence.get("screenshots", []):
        if s.get("legal_relevance") in ("HIGH", "MEDIUM") and s.get("mobbing_evidence"):
            screenshot_summary.append({
                "file": s.get("file"),
                "timestamp": s.get("timestamp_visible"),
                "mobbing_evidence": s.get("mobbing_evidence"),
                "key_quote": s.get("key_quote"),
                "persons": s.get("persons_identified"),
            })

    mobbing_prompt = f"""
You are a Spanish labour law specialist preparing a mobbing (hostigamiento laboral) case.

PERPETRATORS:
- D. Yossi Marzuk (Head of Field, Outpost) — PRINCIPAL: Aggressive phone calls with shouting, insults, humiliation. November 11, 2025 incident: worker had emotional breakdown, was crying, stated he "couldn't take it anymore". Marzuk continued calling even after worker expressed he was unable to respond. Used derogatory language in a different language. Called worker "grosero", ordered him authoritatively to stop. Power abuse (reports directly to CTO/co-founder Ami Luttwak).
- D. Tomás Carbonell (Regional VP) — Demanded worker write negative email about a colleague with no justification, responded "porque yo te lo digo" when asked for reasons, labeled refusal as a "red flag". Directed worker in inappropriate and dismissive terms.
- D. Iago Rodríguez (Account Executive) — Assigned excessive client meetings generating systematic night work. Created exhaustion incompatible with health protection duties.

KEY INCIDENT: November 11, 2025 — Documented in instant messaging. Worker was managing a client escalation (within normal duties). Marzuk responded with hostility, reproached use of communication channels, accused worker of acting "grosely", ordered him to stop. Worker collapsed emotionally. Documented in messages that worker was crying and could not continue. Marzuk continued calls.

SCREENSHOT EVIDENCE:
{json.dumps(screenshot_summary[:15], indent=2)}

FROM HARASSER EMAILS (sampled, {len(evidence.get('emails',{}).get('from_harassers',[]))} total):
{json.dumps(evidence.get('emails',{}).get('from_harassers',[])[:5], indent=2)}

HEALTH OUTCOME: Incapacidad Temporal (sick leave). Medical reports document episodes of self-harm (autolesiones). Burnout/emotional exhaustion. Anxiety. Progressive mental health deterioration.

Provide:
1. Legal classification of conduct (acoso laboral vs hostigamiento vs trato degradante — per ET, LPRL, Ley 15/2022)
2. Assessment against Art. 15 CE (moral integrity) and Art. 10 CE (dignity)
3. Analysis of why these are a "patrón sostenido" not isolated incidents
4. Evidence hierarchy: which evidence is strongest for proving the pattern
5. LISOS infraction classification (Art. 8.11 RDLey 5/2000 — INFRACCIÓN MUY GRAVE)
6. Indemnización basis per Arts. 183-184 LRJS
7. A paragraph in SPANISH for the court narrative
"""

    try:
        resp = client.messages.create(
            model="claude-opus-4-6", max_tokens=2000,
            messages=[{"role": "user", "content": mobbing_prompt}]
        )
        findings["mobbing_analysis"] = resp.content[0].text
        ok("  Mobbing analysis complete")
    except Exception as e:
        err(f"  Mobbing analysis failed: {e}")
        findings["mobbing_analysis"] = f"Error: {e}"

    # ── 6c. Cesión ilegal analysis ─────────────────────────────────────────
    log("  Analysing cesión ilegal (Art. 43 ET)…")
    cession_prompt = """
Analyse the following employment structure for cesión ilegal de trabajadores (Art. 43 ET, Spain):

STRUCTURE:
- Formal employer: LETSDEEL SPAIN S.L.U. (Employer of Record / EOR)
  Functions: only HR administration, payroll processing, Spanish labour law compliance
  NO real employer functions: no task assignment, no performance evaluation, no tools provided

- Real employer: WIZ, INC. (US-based cybersecurity company)
  Functions: ALL real employer functions — sets objectives, assigns projects, evaluates performance,
  controls methodology, provides tools and systems, defines variable compensation

- Worker: Jona Apelbaum — exclusively and continuously integrated into WIZ's organisation
  Reports to: Yossi Marzuk, Tomás Carbonell, Iago Rodríguez (all WIZ employees)
  Uses: WIZ tools, methodologies, corporate channels exclusively

Relevant case law cited in papeleta:
- STS 31/05/2017 (EDJ 2017/96483)
- STSJ Baleares 151/2016 (Rec. 44/2016)
- STSJ Andalucía-Sevilla 2293/2020, Rec. 517/2019
- STSJ Galicia 23/07/2024, Rec. 2847/2024

Provide:
1. Analysis of all four cesión ilegal elements (ajenidad, dependencia jerárquica, poder organización, control efectivo)
2. Assessment of Deel/WIZ structure as "mera interposición empresarial" per Art. 43 ET
3. Effect on Art. 50 ET claim (responsabilidad solidaria of both entities)
4. A paragraph in SPANISH for the court narrative
"""
    try:
        resp = client.messages.create(
            model="claude-opus-4-6", max_tokens=1500,
            messages=[{"role": "user", "content": cession_prompt}]
        )
        findings["cession_analysis"] = resp.content[0].text
        ok("  Cesión ilegal analysis complete")
    except Exception as e:
        err(f"  Cesión analysis failed: {e}")
        findings["cession_analysis"] = f"Error: {e}"

    # ── 6d. Evidence gaps & recommendations ───────────────────────────────
    log("  Generating evidence gap analysis…")
    gaps_prompt = f"""
As a Spanish labour lawyer, review the evidence available for this Art. 50 ET case
and identify what is MISSING and what should be urgently obtained.

EVIDENCE AVAILABLE:
✓ Email archive (mbox, {evidence.get('emails',{}).get('total_messages',0):,} messages)
✓ Screenshots: WhatsApp conversations, Google Meet sessions, VSCode work at night
✓ Git history: commits at 1-2 AM (wiz-sec/se-tools-agent repository)
✓ Legal documents: papeleta de conciliación, SMAC citation
✓ Deel employment documents: employment verification, salary certificate, SPIFFs
✓ Equity grant letter (WIZ Cloud Ltd)
{'✓ macOS Screen Time data' if evidence.get('screen_time',{}).get('available') else '✗ macOS Screen Time (not yet collected from work laptop)'}

KEY CLAIMS REQUIRING PROOF:
A) Overtime hours (1,859h alleged) — needs quantified proof from digital records
B) Mobbing pattern — needs corroboration beyond worker's own testimony
C) Incapacidad Temporal — medical reports
D) Self-harm episodes — medical documentation
E) Phone call recordings with Marzuk — mentioned in papeleta as available

Provide:
1. Evidence gaps by claim (what is missing, urgency HIGH/MEDIUM/LOW)
2. What to request from employer discovery (registro de jornada, etc.)
3. What witness testimony to obtain
4. Digital forensics recommendations
5. Urgent actions before SMAC hearing
"""
    try:
        resp = client.messages.create(
            model="claude-opus-4-6", max_tokens=1500,
            messages=[{"role": "user", "content": gaps_prompt}]
        )
        findings["evidence_gaps"] = resp.content[0].text
        ok("  Evidence gap analysis complete")
    except Exception as e:
        err(f"  Gap analysis failed: {e}")

    return findings


# ═════════════════════════════════════════════════════════════════════════════
# 7 · HTML REPORT GENERATOR
# ═════════════════════════════════════════════════════════════════════════════

def generate_report(evidence: Dict, findings: Dict, output_dir: Path) -> Path:
    section("Generating HTML court report")

    email_stats   = evidence.get("emails", {})
    git_stats     = evidence.get("git", {})
    screen_stats  = evidence.get("screen_time", {})
    screenshots   = evidence.get("screenshots", [])
    login_stats   = evidence.get("logins", {})

    # Prepare chart data
    by_hour     = email_stats.get("by_hour", {})
    hour_labels = json.dumps([f"{h:02d}h" for h in range(24)])
    hour_data   = json.dumps([by_hour.get(str(h), by_hour.get(h, 0)) for h in range(24)])

    by_weekday  = email_stats.get("by_weekday", {})
    day_labels  = json.dumps(["Mon","Tue","Wed","Thu","Fri","SAT","SUN"])
    day_data    = json.dumps([by_weekday.get(str(d), by_weekday.get(d, 0)) for d in range(7)])

    screen_daily = screen_stats.get("daily_summary", [])[:90]  # last 90 days
    sc_dates = json.dumps([r["work_date"] for r in reversed(screen_daily)])
    sc_hours = json.dumps([r["total_hours"] for r in reversed(screen_daily)])

    # Pre-compute screen chart JS to avoid nested f-string (Python < 3.12 limitation)
    screen_chart_js = ""
    if screen_daily:
        screen_chart_js = f"""
new Chart(document.getElementById('screenChart'), {{
  type: 'line',
  data: {{
    labels: {sc_dates},
    datasets: [{{
      label: 'Horas activas',
      data: {sc_hours},
      borderColor: 'rgba(30,58,95,0.8)',
      backgroundColor: 'rgba(30,58,95,0.1)',
      fill: true,
      tension: 0.3,
      pointRadius: 2,
    }}, {{
      label: 'Límite legal (10h)',
      data: Array({len(screen_daily)}).fill(10),
      borderColor: 'rgba(192,57,43,0.7)',
      borderDash: [5,5],
      pointRadius: 0,
    }}]
  }},
  options: {{
    responsive: true,
    plugins: {{ legend: {{ position: 'top' }} }},
    scales: {{ x: {{ ticks: {{ maxTicksLimit: 20, font: {{ size: 10 }} }} }} }}
  }}
}});
"""

    high_screenshots = [s for s in screenshots if s.get("legal_relevance") == "HIGH"]
    med_screenshots  = [s for s in screenshots if s.get("legal_relevance") == "MEDIUM"]

    def findings_html(key: str, title: str, color: str = "#1e3a5f") -> str:
        text = findings.get(key, "Analysis not available.")
        paragraphs = "".join(f"<p>{p.strip()}</p>" for p in text.split("\n\n") if p.strip())
        return f"""
        <div class="analysis-block" style="border-left: 4px solid {color}">
            <h3>{title}</h3>
            <div class="analysis-content">{paragraphs}</div>
        </div>"""

    def screenshot_cards(items: List[Dict]) -> str:
        cards = []
        for s in items:
            quote = s.get("key_quote") or ""
            mob   = s.get("mobbing_evidence") or ""
            ot    = s.get("overtime_evidence") or ""
            ts    = s.get("timestamp_visible") or ""
            persons = ", ".join(s.get("persons_identified") or [])
            level_color = {"HIGH": "#c0392b", "MEDIUM": "#e67e22", "LOW": "#27ae60"}.get(
                s.get("legal_relevance",""), "#888")
            cards.append(f"""
            <div class="screenshot-card">
                <div class="sc-header" style="border-top: 3px solid {level_color}">
                    <span class="badge" style="background:{level_color}">{s.get('legal_relevance','?')}</span>
                    <strong>{s.get('recommended_exhibit_label', s.get('file',''))}</strong>
                    <code style="font-size:11px;color:#888">{s.get('file','')}</code>
                </div>
                <p><strong>Description:</strong> {s.get('description','')}</p>
                {f'<p><strong>Timestamp:</strong> {ts}</p>' if ts else ''}
                {f'<p><strong>Persons:</strong> {persons}</p>' if persons else ''}
                {f'<p class="evidence-text overtime"><strong>⏰ Overtime:</strong> {ot}</p>' if ot else ''}
                {f'<p class="evidence-text mobbing"><strong>⚠ Mobbing:</strong> {mob}</p>' if mob else ''}
                {f'<blockquote class="key-quote">"{quote}"</blockquote>' if quote else ''}
                <p class="relevance-reason"><em>{s.get('legal_relevance_reason','')}</em></p>
            </div>""")
        return "\n".join(cards) if cards else "<p>No items.</p>"

    git_nocturnal_rows = "".join(
        f"<tr><td>{c['date'][:16]}</td><td><code>{c['sha']}</code></td><td>{c['subject'][:80]}</td></tr>"
        for c in git_stats.get("nocturnal_commits", [])[:20]
    )

    harasser_email_rows = ""
    for e in email_stats.get("from_harassers", [])[:15]:
        harasser_email_rows += f"""
        <tr>
            <td>{e.get('date','')[:16]}</td>
            <td><code>{e.get('from','')[:40]}</code></td>
            <td>{e.get('subject','')[:60]}</td>
            <td class="body-preview">{e.get('body','')[:100]}</td>
        </tr>"""

    perpetrator_rows = "".join(
        f"""<tr>
            <td><strong>{v['name']}</strong></td>
            <td>{v['role']}</td>
            <td><span class="badge-severity {v['severity'].lower()}">{v['severity']}</span></td>
            <td>{v['description']}</td>
        </tr>"""
        for v in HARASSERS.values()
    )

    html = f"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>Informe Probatorio — {CASE['applicant']} vs WIZ, INC.</title>
<script src="https://cdnjs.cloudflare.com/ajax/libs/Chart.js/4.4.1/chart.umd.min.js"></script>
<style>
:root {{
  --primary: #1e3a5f; --accent: #c0392b; --warn: #e67e22;
  --ok: #27ae60; --bg: #f8f9fa; --card: #ffffff;
  --border: #dee2e6; --text: #212529; --muted: #6c757d;
}}
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
body {{ font-family: 'Georgia', serif; background: var(--bg); color: var(--text); line-height: 1.6; }}
header {{ background: var(--primary); color: white; padding: 2rem; }}
header h1 {{ font-size: 1.6rem; margin-bottom: 0.3rem; }}
header p {{ opacity: 0.8; font-size: 0.9rem; }}
nav {{ background: #2c3e50; display: flex; gap: 0; overflow-x: auto; }}
nav a {{ color: #ecf0f1; padding: 0.8rem 1.2rem; text-decoration: none; font-size: 0.85rem;
         white-space: nowrap; border-right: 1px solid #34495e; }}
nav a:hover {{ background: var(--accent); }}
.container {{ max-width: 1200px; margin: 0 auto; padding: 1.5rem; }}
.section {{ background: var(--card); border: 1px solid var(--border); border-radius: 8px;
            margin-bottom: 2rem; padding: 1.5rem; }}
.section h2 {{ color: var(--primary); border-bottom: 2px solid var(--accent);
               padding-bottom: 0.5rem; margin-bottom: 1rem; font-size: 1.3rem; }}
.stats-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(160px,1fr)); gap: 1rem; margin-bottom: 1.5rem; }}
.stat-card {{ background: var(--primary); color: white; padding: 1rem; border-radius: 8px; text-align: center; }}
.stat-card .number {{ font-size: 2rem; font-weight: bold; }}
.stat-card .label  {{ font-size: 0.75rem; opacity: 0.8; margin-top: 0.2rem; }}
.stat-card.danger {{ background: var(--accent); }}
.stat-card.warn   {{ background: var(--warn); }}
.chart-row {{ display: grid; grid-template-columns: 1fr 1fr; gap: 1rem; margin-bottom: 1.5rem; }}
.chart-box {{ background: var(--bg); padding: 1rem; border-radius: 6px; }}
.chart-box h4 {{ font-size: 0.9rem; color: var(--muted); margin-bottom: 0.5rem; }}
table {{ width: 100%; border-collapse: collapse; font-size: 0.85rem; }}
th {{ background: var(--primary); color: white; padding: 0.6rem 0.8rem; text-align: left; }}
td {{ padding: 0.5rem 0.8rem; border-bottom: 1px solid var(--border); }}
tr:hover td {{ background: #f1f3f5; }}
.body-preview {{ color: var(--muted); font-style: italic; max-width: 200px; overflow: hidden;
                 text-overflow: ellipsis; white-space: nowrap; }}
.badge {{ display: inline-block; padding: 2px 8px; border-radius: 12px; color: white;
          font-size: 0.75rem; font-weight: bold; }}
.badge-severity.critical {{ background: #7b0000; color: white; padding: 2px 8px; border-radius: 3px; }}
.badge-severity.high     {{ background: var(--accent); color: white; padding: 2px 8px; border-radius: 3px; }}
.badge-severity.medium   {{ background: var(--warn); color: white; padding: 2px 8px; border-radius: 3px; }}
.screenshot-card {{ border: 1px solid var(--border); border-radius: 6px; padding: 1rem;
                    margin-bottom: 1rem; background: var(--card); }}
.sc-header {{ display: flex; align-items: center; gap: 0.5rem; padding-bottom: 0.5rem;
              margin-bottom: 0.5rem; flex-wrap: wrap; }}
.evidence-text {{ padding: 0.4rem 0.6rem; border-radius: 4px; margin: 0.3rem 0; }}
.evidence-text.overtime {{ background: #fff3cd; border-left: 3px solid var(--warn); }}
.evidence-text.mobbing  {{ background: #fde8e8; border-left: 3px solid var(--accent); }}
.key-quote {{ background: #e8f0fe; border-left: 3px solid var(--primary); padding: 0.5rem 1rem;
              font-style: italic; margin: 0.5rem 0; border-radius: 0 4px 4px 0; }}
.relevance-reason {{ color: var(--muted); font-size: 0.85rem; margin-top: 0.3rem; }}
.analysis-block {{ background: #f8f9fa; border-radius: 6px; padding: 1.2rem;
                   margin-bottom: 1rem; }}
.analysis-block h3 {{ color: var(--primary); margin-bottom: 0.8rem; }}
.analysis-content p {{ margin-bottom: 0.6rem; line-height: 1.7; }}
.claims-list {{ list-style: none; }}
.claims-list li {{ padding: 0.4rem 0; border-bottom: 1px solid var(--border); }}
.claims-list li::before {{ content: "⚖ "; color: var(--accent); }}
.harasser-table {{ margin-bottom: 1rem; }}
.toc {{ column-count: 2; column-gap: 2rem; }}
.toc a {{ display: block; padding: 0.2rem 0; color: var(--primary); text-decoration: none; font-size: 0.9rem; }}
.toc a:hover {{ text-decoration: underline; }}
.legal-note {{ background: #fff8e1; border: 1px solid #ffc107; padding: 1rem;
               border-radius: 6px; margin-bottom: 1rem; font-size: 0.9rem; }}
footer {{ background: var(--primary); color: rgba(255,255,255,0.7); padding: 1.5rem;
          text-align: center; font-size: 0.85rem; margin-top: 2rem; }}
@media(max-width:768px) {{ .chart-row {{ grid-template-columns: 1fr; }} }}
</style>
</head>
<body>

<header>
  <h1>Informe Probatorio — Caso Laboral</h1>
  <p>{CASE['applicant']} &nbsp;|&nbsp; {CASE['employer_real']} &nbsp;|&nbsp; {CASE['jurisdiction']}</p>
  <p>Generado: {datetime.now().strftime('%d/%m/%Y %H:%M')} &nbsp;|&nbsp; Abogado: {CASE['lawyer']}, {CASE['firm']}</p>
</header>

<nav>
  <a href="#summary">Resumen</a>
  <a href="#overtime">Horas Extra</a>
  <a href="#mobbing">Mobbing</a>
  <a href="#screenshots">Capturas</a>
  <a href="#git">Git / Código</a>
  <a href="#emails">Emails</a>
  <a href="#screen-time">Screen Time</a>
  <a href="#legal">Análisis Legal</a>
  <a href="#gaps">Pruebas Pendientes</a>
</nav>

<div class="container">

<!-- ══════════════════════════════ SUMMARY ══════════════════════════════════ -->
<div class="section" id="summary">
  <h2>Resumen del Caso</h2>
  <div class="legal-note">
    <strong>⚠ CONFIDENCIAL — PRIVILEGIO ABOGADO-CLIENTE</strong><br>
    Este informe contiene evidencia preparada para procedimiento judicial ante el SMAC de Madrid.
    No compartir sin autorización del letrado.
  </div>
  <table>
    <tr><th>Campo</th><th>Dato</th></tr>
    <tr><td>Demandante</td><td><strong>{CASE['applicant']}</strong> (NIE {CASE['nie']})</td></tr>
    <tr><td>Empleador formal</td><td>{CASE['employer_formal']}</td></tr>
    <tr><td>Empleador real</td><td>{CASE['employer_real']}</td></tr>
    <tr><td>Cargo</td><td>{CASE['position']}</td></tr>
    <tr><td>Inicio relación</td><td>{CASE['start_date']}</td></tr>
    <tr><td>Salario anual</td><td>€{CASE['salary_annual']:,.2f} brutos (fijo €{CASE['salary_fixed']:,.0f})</td></tr>
    <tr><td>Jornada pactada</td><td>{CASE['hours_contracted']}h/semana</td></tr>
    <tr><td>Letrado</td><td>{CASE['lawyer']} — {CASE['firm']}</td></tr>
  </table>
  <br>
  <h3>Acciones ejercitadas</h3>
  <ul class="claims-list">
    {''.join(f'<li>{c}</li>' for c in CASE['claims'])}
  </ul>
</div>

<!-- ══════════════════════════════ OVERTIME STATS ═══════════════════════════ -->
<div class="section" id="overtime">
  <h2>Análisis de Jornada y Horas Extraordinarias</h2>
  <div class="stats-grid">
    <div class="stat-card danger"><div class="number">68.7h</div><div class="label">Media semanal real</div></div>
    <div class="stat-card danger"><div class="number">1,859</div><div class="label">Horas extra (dic24–dic25)</div></div>
    <div class="stat-card warn"><div class="number">72</div><div class="label">Fines de semana trabajados</div></div>
    <div class="stat-card warn"><div class="number">119</div><div class="label">Jornadas >12h diarias</div></div>
    <div class="stat-card warn"><div class="number">227</div><div class="label">Actividades nocturnas</div></div>
    <div class="stat-card"><div class="number">{email_stats.get('total_messages',0):,}</div><div class="label">Emails archivados</div></div>
    <div class="stat-card"><div class="number">{email_stats.get('outside_hours',0):,}</div><div class="label">Emails fuera de horario</div></div>
    <div class="stat-card"><div class="number">{email_stats.get('weekends',0):,}</div><div class="label">Emails en fin de semana</div></div>
    <div class="stat-card danger"><div class="number">{email_stats.get('nocturnal',0):,}</div><div class="label">Emails nocturnos</div></div>
    <div class="stat-card"><div class="number">{git_stats.get('total_commits',0)}</div><div class="label">Commits git totales</div></div>
    <div class="stat-card warn"><div class="number">{git_stats.get('nocturnal_count',0)}</div><div class="label">Commits nocturnos</div></div>
    <div class="stat-card warn"><div class="number">{screen_stats.get('stats',{}).get('days_over_12h',0) or 'N/A'}</div><div class="label">Días >12h (Screen Time)</div></div>
  </div>
  <div class="chart-row">
    <div class="chart-box">
      <h4>Emails por hora del día — identifica patrón de trabajo nocturno</h4>
      <canvas id="hourChart" height="200"></canvas>
    </div>
    <div class="chart-box">
      <h4>Emails por día de la semana — identifica trabajo en fines de semana</h4>
      <canvas id="dayChart" height="200"></canvas>
    </div>
  </div>
  {f'''<div class="chart-row"><div class="chart-box" style="grid-column:1/-1">
    <h4>Horas diarias registradas (Screen Time — últimos 90 días)</h4>
    <canvas id="screenChart" height="120"></canvas>
  </div></div>''' if screen_daily else ''}
</div>

<!-- ══════════════════════════════ MOBBING ══════════════════════════════════ -->
<div class="section" id="mobbing">
  <h2>Mobbing / Hostigamiento Laboral</h2>
  <h3>Responsables identificados</h3>
  <table class="harasser-table">
    <tr><th>Nombre</th><th>Cargo</th><th>Gravedad</th><th>Conducta</th></tr>
    {perpetrator_rows}
  </table>
  <div class="legal-note">
    <strong>Incidente clave — 11 de noviembre de 2025:</strong> El Sr. Marzuk respondió
    con hostilidad a una incidencia de cliente gestionada correctamente por el demandante.
    Le reprochó el uso de canales de comunicación, le acusó de actuar de forma "grosera"
    y le ordenó autoritariamente que parara. El demandante sufrió un colapso emocional
    (documentado en mensajería instantánea: manifestó estar llorando y no poder más).
    El Sr. Marzuk continuó llamando incluso después de que el demandante comunicara su
    incapacidad emocional para atenderlas. Grabaciones telefónicas serán aportadas en
    momento procesal oportuno.
  </div>
</div>

<!-- ══════════════════════════════ SCREENSHOTS ══════════════════════════════ -->
<div class="section" id="screenshots">
  <h2>Capturas de Pantalla — Evidencia Visual</h2>
  <p style="margin-bottom:1rem;color:var(--muted)">
    Analizadas con Claude Vision. Ordenadas por relevancia legal.
    Total: <strong>{len(screenshots)}</strong> capturas
    (<span style="color:var(--accent)">{len(high_screenshots)} ALTA relevancia</span>,
     <span style="color:var(--warn)">{len(med_screenshots)} MEDIA relevancia</span>)
  </p>
  <h3 style="color:var(--accent);margin-bottom:1rem">Alta Relevancia</h3>
  {screenshot_cards(high_screenshots)}
  <h3 style="color:var(--warn);margin-top:1.5rem;margin-bottom:1rem">Media Relevancia</h3>
  {screenshot_cards(med_screenshots[:10])}
</div>

<!-- ══════════════════════════════ GIT HISTORY ══════════════════════════════ -->
<div class="section" id="git">
  <h2>Historial Git — Trabajo Nocturno Documentado</h2>
  <p style="margin-bottom:1rem;color:var(--muted)">
    Repositorio: <code>wiz-sec/se-tools-agent</code> (herramienta de trabajo desarrollada para WIZ).
    Los commits a las 1-2 AM prueban trabajo efectivo fuera de jornada ordinaria.
  </p>
  <div class="stats-grid" style="margin-bottom:1rem">
    <div class="stat-card"><div class="number">{git_stats.get('total_commits',0)}</div><div class="label">Total commits</div></div>
    <div class="stat-card warn"><div class="number">{git_stats.get('after_hours_count',0)}</div><div class="label">Fuera horario</div></div>
    <div class="stat-card danger"><div class="number">{git_stats.get('nocturnal_count',0)}</div><div class="label">Nocturnos (22h-07h)</div></div>
    <div class="stat-card warn"><div class="number">{git_stats.get('weekend_count',0)}</div><div class="label">Fin de semana</div></div>
  </div>
  <h3>Commits nocturnos (22h–07h)</h3>
  <table>
    <tr><th>Fecha/Hora</th><th>Hash</th><th>Mensaje del commit</th></tr>
    {git_nocturnal_rows if git_nocturnal_rows else '<tr><td colspan="3">No nocturnal commits found</td></tr>'}
  </table>
</div>

<!-- ══════════════════════════════ EMAIL EVIDENCE ═══════════════════════════ -->
<div class="section" id="emails">
  <h2>Archivo de Email — {email_stats.get('total_messages',0):,} mensajes</h2>
  {'<p style="color:var(--muted)">No email data available.</p>' if not email_stats else f'''
  <div class="stats-grid">
    <div class="stat-card"><div class="number">{email_stats.get("total_messages",0):,}</div><div class="label">Total mensajes</div></div>
    <div class="stat-card warn"><div class="number">{email_stats.get("outside_hours",0):,}</div><div class="label">Fuera de horario</div></div>
    <div class="stat-card warn"><div class="number">{email_stats.get("weekends",0):,}</div><div class="label">Fin de semana</div></div>
    <div class="stat-card danger"><div class="number">{email_stats.get("nocturnal",0):,}</div><div class="label">Nocturnos</div></div>
  </div>
  <h3>Mensajes de responsables identificados (muestra)</h3>
  <table>
    <tr><th>Fecha</th><th>Remitente</th><th>Asunto</th><th>Cuerpo (extracto)</th></tr>
    {harasser_email_rows if harasser_email_rows else '<tr><td colspan="4">No messages from identified harassers found in sample</td></tr>'}
  </table>
  '''}
</div>

<!-- ══════════════════════════════ SCREEN TIME ══════════════════════════════ -->
<div class="section" id="screen-time">
  <h2>Screen Time macOS (knowledgeC.db)</h2>
  {f'''
  <div class="stats-grid">
    <div class="stat-card"><div class="number">{screen_stats.get("stats",{}).get("days_recorded",0)}</div><div class="label">Días registrados</div></div>
    <div class="stat-card warn"><div class="number">{screen_stats.get("stats",{}).get("average_daily_hours",0)}h</div><div class="label">Media diaria</div></div>
    <div class="stat-card danger"><div class="number">{screen_stats.get("stats",{}).get("days_over_10h",0)}</div><div class="label">Días > 10h (límite legal)</div></div>
    <div class="stat-card danger"><div class="number">{screen_stats.get("stats",{}).get("days_over_12h",0)}</div><div class="label">Días > 12h</div></div>
    <div class="stat-card warn"><div class="number">{screen_stats.get("stats",{}).get("nocturnal_session_count",0)}</div><div class="label">Sesiones nocturnas</div></div>
  </div>
  ''' if screen_stats.get('available') else '<div class="legal-note">Screen Time no disponible en este equipo. Ejecutar en el portátil de trabajo para obtener estos datos.</div>'}
</div>

<!-- ══════════════════════════════ LEGAL ANALYSIS ═══════════════════════════ -->
<div class="section" id="legal">
  <h2>Análisis Legal — Generado por Claude AI</h2>
  {findings_html("overtime_analysis",    "A — Incumplimiento de Jornada (Art. 34, 35 ET)",     "#1e3a5f")}
  {findings_html("mobbing_analysis",     "B — Hostigamiento Laboral y Derechos Fundamentales", "#c0392b")}
  {findings_html("cession_analysis",     "C — Cesión Ilegal de Trabajadores (Art. 43 ET)",     "#6c3483")}
</div>

<!-- ══════════════════════════════ EVIDENCE GAPS ════════════════════════════ -->
<div class="section" id="gaps">
  <h2>Pruebas Pendientes y Recomendaciones</h2>
  {findings_html("evidence_gaps", "Análisis de Carencias Probatorias", "#e67e22")}
</div>

</div><!-- /container -->

<footer>
  Informe generado el {datetime.now().strftime('%d de %B de %Y, %H:%M')} &nbsp;|&nbsp;
  {CASE['applicant']} v. {CASE['employer_real']} &nbsp;|&nbsp;
  Confidencial — Privilegio abogado-cliente
</footer>

<script>
// ── Hour chart ──────────────────────────────────────────────────────────────
new Chart(document.getElementById('hourChart'), {{
  type: 'bar',
  data: {{
    labels: {hour_labels},
    datasets: [{{
      label: 'Emails por hora',
      data: {hour_data},
      backgroundColor: {hour_data}.map((v, i) =>
        i < 9 || i >= 18 ? 'rgba(192,57,43,0.7)' : 'rgba(30,58,95,0.5)'
      ),
    }}]
  }},
  options: {{
    responsive: true,
    plugins: {{ legend: {{ display: false }} }},
    scales: {{ x: {{ ticks: {{ font: {{ size: 10 }} }} }} }}
  }}
}});

// ── Day chart ───────────────────────────────────────────────────────────────
new Chart(document.getElementById('dayChart'), {{
  type: 'bar',
  data: {{
    labels: {day_labels},
    datasets: [{{
      label: 'Emails por día',
      data: {day_data},
      backgroundColor: [
        'rgba(30,58,95,0.5)','rgba(30,58,95,0.5)','rgba(30,58,95,0.5)',
        'rgba(30,58,95,0.5)','rgba(30,58,95,0.5)',
        'rgba(192,57,43,0.7)','rgba(192,57,43,0.7)'
      ],
    }}]
  }},
  options: {{
    responsive: true,
    plugins: {{ legend: {{ display: false }} }},
  }}
}});

// ── Screen Time chart ───────────────────────────────────────────────────────
{screen_chart_js}
</script>
</body>
</html>"""

    report_path = output_dir / "index.html"
    with open(report_path, "w", encoding="utf-8") as f:
        f.write(html)
    ok(f"Report written: {report_path}")
    return report_path


# ═════════════════════════════════════════════════════════════════════════════
# 8 · MAIN ORCHESTRATION
# ═════════════════════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(description="WIZ Case Evidence Analyser")
    parser.add_argument("--wiz-folder",   default=None, help="Path to the Wiz evidence folder")
    parser.add_argument("--screen-time",  default=None, help="Path to knowledgeC.db (auto-detected if not given)")
    parser.add_argument("--output-dir",   default=None, help="Output directory (default: ~/Desktop/WIZ_REPORT_<ts>)")
    parser.add_argument("--skip-screenshots", action="store_true", help="Skip (slow) screenshot analysis")
    parser.add_argument("--skip-email",   action="store_true", help="Skip (slow) email analysis")
    args = parser.parse_args()

    # ── API key ──────────────────────────────────────────────────────────────
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print(f"\n{RED}ERROR: ANTHROPIC_API_KEY not set.{NC}")
        print("  export ANTHROPIC_API_KEY='sk-ant-...'")
        print("  Get a key at: https://console.anthropic.com/")
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)

    # ── Locate evidence folder ───────────────────────────────────────────────
    wiz_folder = Path(args.wiz_folder) if args.wiz_folder else None
    if wiz_folder is None:
        # Auto-detect: look next to this script
        candidates = [
            Path(__file__).parent.parent / "Wiz",
            Path.home() / "Desktop" / "Wiz",
            Path("/sessions/laughing-keen-gates/mnt/Wiz"),
        ]
        for c in candidates:
            if c.exists():
                wiz_folder = c
                break
    if wiz_folder is None or not wiz_folder.exists():
        err("Wiz evidence folder not found. Use --wiz-folder /path/to/Wiz")
        sys.exit(1)
    ok(f"Evidence folder: {wiz_folder}")

    # ── Output directory ─────────────────────────────────────────────────────
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    out_dir = Path(args.output_dir) if args.output_dir else Path.home() / "Desktop" / f"WIZ_REPORT_{ts}"
    out_dir.mkdir(parents=True, exist_ok=True)
    ok(f"Output: {out_dir}")

    print(f"\n{BOLD}{CYAN}═══════════════════════════════════════════════════{NC}")
    print(f"{BOLD}{CYAN}   WIZ EVIDENCE ANALYSER — {CASE['applicant']}{NC}")
    print(f"{BOLD}{CYAN}═══════════════════════════════════════════════════{NC}\n")

    evidence = {}

    # ── Email analysis ───────────────────────────────────────────────────────
    if not args.skip_email:
        mbox_path = wiz_folder / "extra/mail-export/Inbox.mbox/mbox"
        evidence["emails"] = analyze_emails(mbox_path)
    else:
        warn("Skipping email analysis (--skip-email)")
        evidence["emails"] = {}

    # ── Screenshot analysis ──────────────────────────────────────────────────
    if not args.skip_screenshots:
        screenshot_dir = wiz_folder / "extra/screenshot"
        evidence["screenshots"] = analyze_screenshots(screenshot_dir, client)
    else:
        warn("Skipping screenshot analysis (--skip-screenshots)")
        evidence["screenshots"] = []

    # ── Git analysis ─────────────────────────────────────────────────────────
    git_repo = wiz_folder / "extra/screenshot/se-tools-agent"
    evidence["git"] = analyze_git(git_repo)

    # ── Screen Time ──────────────────────────────────────────────────────────
    db_path = Path(args.screen_time) if args.screen_time else None
    evidence["screen_time"] = analyze_screen_time(db_path)

    # ── Login history ────────────────────────────────────────────────────────
    evidence["logins"] = analyze_system_logins()

    # ── AI analysis ──────────────────────────────────────────────────────────
    findings = run_ai_analysis(evidence, client)

    # ── Save raw evidence JSON ────────────────────────────────────────────────
    section("Saving evidence data")
    evidence_json = out_dir / "evidence.json"
    with open(evidence_json, "w", encoding="utf-8") as f:
        # Make JSON-safe (datetime objects → strings)
        def default(o):
            if isinstance(o, datetime): return o.isoformat()
            if isinstance(o, Path):     return str(o)
            return str(o)
        json.dump({"case": CASE, "evidence": evidence, "findings": findings}, f,
                  indent=2, default=default, ensure_ascii=False)
    ok(f"Evidence JSON: {evidence_json}")

    # ── HTML report ───────────────────────────────────────────────────────────
    report_path = generate_report(evidence, findings, out_dir)

    # ── Integrity manifest ────────────────────────────────────────────────────
    section("Computing SHA-256 integrity hashes")
    manifest_path = out_dir / "MANIFEST.txt"
    with open(manifest_path, "w") as mf:
        mf.write(f"EVIDENCE INTEGRITY MANIFEST\n")
        mf.write(f"Generated: {datetime.now()}\n")
        mf.write(f"Case: {CASE['applicant']} v. {CASE['employer_real']}\n\n")
        for p in sorted(out_dir.iterdir()):
            if p.is_file() and p.name != "MANIFEST.txt":
                mf.write(f"{sha256(p)}  {p.name}\n")
    ok(f"Manifest: {manifest_path}")

    # ── Done ──────────────────────────────────────────────────────────────────
    print(f"\n{GREEN}{BOLD}{'═'*55}{NC}")
    print(f"{GREEN}{BOLD}  ANALYSIS COMPLETE{NC}")
    print(f"{GREEN}{BOLD}{'═'*55}{NC}")
    print(f"\n  📄  Report  : {report_path}")
    print(f"  📊  Data    : {evidence_json}")
    print(f"  🔒  Hashes  : {manifest_path}")
    print(f"\n  Open the report in your browser:")
    print(f"  open \"{report_path}\"\n")

    # Auto-open on macOS
    try:
        subprocess.run(["open", str(report_path)])
    except Exception:
        pass


if __name__ == "__main__":
    main()

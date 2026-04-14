# ⚖️ Labour Evidence Collector

**Intelligent digital evidence collection and AI-powered legal analysis for Spanish labour court proceedings.**

Collects every available source of work-activity evidence from a macOS laptop, then runs it through **Anthropic Claude Opus** for deep legal analysis against the *Estatuto de los Trabajadores*. Produces a single `COURT_REPORT.html` ready to hand to your lawyer.

---

## ✨ What It Does

| Stage | What happens |
|---|---|
| **Collect** | Pulls 10+ evidence sources from your Mac (Screen Time DB, login history, file timestamps, WiFi logs, app screenshots, calendar) |
| **Analyse** | Sends everything to Claude Opus, which calculates overtime, identifies Art. 34/35 ET violations, and rates evidence strength |
| **Report** | Generates an interactive HTML report with a daily-hours chart, AI legal narrative in Spanish, and SHA-256 integrity hashes |

---

## 📋 Requirements

- macOS (tested on Ventura / Sonoma / Sequoia)
- Python 3.11+
- An [Anthropic API key](https://console.anthropic.com/) (Claude Opus access)

---

## 🚀 Quick Start

```bash
# 1. Install the only dependency
pip install anthropic

# 2. Set your API key
export ANTHROPIC_API_KEY="sk-ant-..."

# 3. Run
python3 evidence_analyzer.py
```

Output lands on your Desktop at `~/Desktop/EVIDENCE_<timestamp>/`.

---

## 📁 Output Structure

```
EVIDENCE_20260414_143022/
├── 01_screenshots/           # Full-screen captures with system clock
├── 02_system_identity/       # Hardware serial, macOS version, username
├── 03_work_activity/         # Core evidence
│   ├── app_usage_all.csv         ← Every app, start/end timestamps
│   ├── daily_hours_summary.csv   ← Total hours active per calendar day
│   ├── app_focus_by_day.csv      ← Time per app per day
│   ├── user_input_events.csv     ← Keyboard/mouse — proves active use
│   ├── login_history.txt         ← Machine login/logout
│   └── wake_sleep_events.txt     ← Screen on/off
├── 04_file_timestamps/       # Creation/modification of work documents
├── 05_network_history/       # WiFi & VPN connection logs
├── 06_app_screenshots/       # Outlook, Slack, Gmail, Google Calendar
├── 07_calendar_export/       # Calendar list + ICS export instructions
├── 08_integrity_hashes/      # SHA-256 of every file (forensic integrity)
├── 09_ai_analysis/           # Claude's full legal analysis (text)
└── COURT_REPORT.html         ← Share this with your lawyer
```

---

## 🤖 AI Analysis — What Claude Reports

The analysis prompt is grounded in Spanish labour law. Claude returns:

1. **Resumen cuantitativo** — total hours, weekly averages, days exceeding 9h, weekends worked
2. **Violaciones legales** — each breach mapped to its article (Art. 34, 35, 20 bis ET)
3. **Evidencias más sólidas** — top 10 dates with strongest proof
4. **Valoración de la prueba** — Alta / Media / Baja with admissibility notes
5. **Exposición de Hechos** — court-ready *hechos probados* in legal Spanish, ready to paste into a *demanda laboral*
6. **Lagunas en la prueba** — what's missing and how to obtain it (IT/VPN logs, etc.)
7. **Recomendaciones tácticas** — strategy advice for the *vista oral*

---

## 🔐 Forensic Integrity

Every file in the bundle is SHA-256 hashed at the moment of collection.

```bash
# Verify nothing was modified after collection
shasum -a 256 -c 08_integrity_hashes/sha256_manifest.txt
```

Present `sha256_manifest.txt` alongside the evidence bundle. Any modification after collection will cause the verification to fail, which is exactly what courts require to establish chain of custody.

---

## ⚖️ Legal Framework

The AI analysis prompt is informed by:

| Regulation | Scope |
|---|---|
| **Art. 34 ET** | Ordinary working time ≤ 40 h/week (annual average) |
| **Art. 35 ET** | Overtime — must be paid/compensated; capped at 80 h/year |
| **Art. 20 bis ET** | Right to digital disconnection outside working hours |
| **RD 1561/1995** | Special working-time regulations |
| **LOPD-GDD (LO 3/2018)** | Digital rights in the workplace |
| **EU Dir. 2003/88/EC** | Working Time Directive |

---

## 📸 Evidence Sources

| Source | What it proves |
|---|---|
| `knowledgeC.db` (Screen Time) | Exact apps used + duration, keyboard/mouse activity |
| `last` / system logs | When the machine was logged into |
| Wake/sleep events | When the screen was on (corroborates work hours) |
| File timestamps | When documents were created/modified |
| WiFi/VPN logs | When connected to work network (home or office) |
| App screenshots | Visual proof of Outlook, Slack, Gmail, Calendar in use |
| Login history | Authentication events timestamped by the OS |

---

## ⚠️ Important Notes

**This script only collects data about your own activity.** It does not access other users' data or confidential company systems.

**Keep one unmodified copy.** The SHA-256 hashes are what make the evidence admissible. Never overwrite the original bundle.

**Complement with IT records.** Server-side VPN logs and email headers from your IT department carry more legal weight than local device logs. Use this tool to build the narrative; request official records to reinforce it.

**Consult your lawyer** before submitting any evidence bundle to court.

---

## 🛠️ Also Included

`collect_evidence.sh` — the original bash version of the collector (no AI analysis, no API key required). Useful as a quick standalone snapshot.

---

## 📄 Licence

MIT — use freely for your own legal proceedings.

---

*Built for Spanish labour court proceedings. Powered by [Anthropic Claude](https://anthropic.com).*

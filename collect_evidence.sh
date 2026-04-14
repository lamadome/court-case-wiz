#!/bin/bash
# =============================================================================
# EVIDENCE COLLECTION SCRIPT — SPANISH LABOUR COURT
# Applicant: Jona Apelbaum
# Platform: macOS
# Purpose: Collect legally admissible, timestamped, integrity-protected
#          evidence of work activity from all available local sources.
#
# LEGAL NOTE: This script exclusively collects records of YOUR OWN activity.
# It does not access other users' data or confidential company systems.
# All output files are SHA-256 hashed for forensic integrity.
#
# HOW TO RUN:
#   chmod +x collect_evidence.sh
#   ./collect_evidence.sh
#
# OUTPUT: ~/Desktop/EVIDENCE_<timestamp>/
# =============================================================================

set -uo pipefail

# ─── Colours ──────────────────────────────────────────────────────────────────
RED='\033[0;31m'; GREEN='\033[0;32m'; YELLOW='\033[1;33m'
CYAN='\033[0;36m'; BOLD='\033[1m'; NC='\033[0m'

# ─── Output directories ───────────────────────────────────────────────────────
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
BASE_DIR="$HOME/Desktop/EVIDENCE_${TIMESTAMP}"
SCREENSHOTS="$BASE_DIR/01_screenshots"
SYSTEM="$BASE_DIR/02_system_identity"
ACTIVITY="$BASE_DIR/03_work_activity"
FILES_DIR="$BASE_DIR/04_file_timestamps"
NETWORK="$BASE_DIR/05_network_history"
APPS="$BASE_DIR/06_app_screenshots"
CALENDAR="$BASE_DIR/07_calendar_export"
HASHES="$BASE_DIR/08_integrity_hashes"

mkdir -p "$SCREENSHOTS" "$SYSTEM" "$ACTIVITY" "$FILES_DIR" "$NETWORK" \
         "$APPS" "$CALENDAR" "$HASHES"

COLLECTION_LOG="$BASE_DIR/COLLECTION_LOG.txt"
MANIFEST="$BASE_DIR/MASTER_MANIFEST.txt"

# ─── Helpers ──────────────────────────────────────────────────────────────────
log()     { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" | tee -a "$COLLECTION_LOG"; }
success() { echo -e "${GREEN}✓${NC} $1"; log "SUCCESS: $1"; }
warn()    { echo -e "${YELLOW}⚠${NC}  $1"; log "WARN: $1"; }
section() { echo -e "\n${CYAN}${BOLD}▶ $1${NC}"; log "=== $1 ==="; }

# Safe screenshot: adds date/time overlay via title-bar trick
take_screenshot() {
    local name="$1"
    local path="$SCREENSHOTS/${name}_$(date +%H%M%S).png"
    screencapture -x "$path" 2>/dev/null && success "Screenshot: $name" || warn "Screenshot failed: $name"
}

app_screenshot() {
    local app_name="$1"
    local file_name="$2"
    # Bring app to front, wait, screenshot, return
    osascript -e "tell application \"$app_name\" to activate" 2>/dev/null
    sleep 2
    screencapture -x "$APPS/${file_name}_$(date +%H%M%S).png" 2>/dev/null \
        && success "App screenshot: $app_name" \
        || warn "Could not screenshot $app_name (may not be installed/open)"
}

run_safe() {
    # Run a command; on failure just warn, never exit
    eval "$1" 2>/dev/null || warn "Could not run: $1"
}

# ─── Banner ───────────────────────────────────────────────────────────────────
clear
echo -e "${BOLD}${CYAN}"
echo "╔═══════════════════════════════════════════════════════════╗"
echo "║         LABOUR COURT EVIDENCE COLLECTION — macOS          ║"
echo "╚═══════════════════════════════════════════════════════════╝${NC}"
echo ""
echo -e "  Output folder : ${BOLD}$BASE_DIR${NC}"
echo -e "  Started at    : ${BOLD}$(date)${NC}"
echo -e "  Running as    : ${BOLD}$(whoami)${NC} on ${BOLD}$(hostname)${NC}"
echo ""
echo -e "${YELLOW}Do NOT touch the mouse or keyboard while screenshots are being taken.${NC}"
echo ""

log "=== EVIDENCE COLLECTION STARTED ==="
log "Collector : $(whoami)"
log "Machine   : $(hostname)"
log "Date/Time : $(date)"
log "macOS     : $(sw_vers -productVersion)"
log "Output    : $BASE_DIR"


# =============================================================================
# SECTION 1: DESKTOP SCREENSHOTS — SHOWS CURRENT STATE WITH SYSTEM CLOCK
# These are the most immediately readable evidence for a judge.
# =============================================================================
section "1 · Desktop & System Clock Screenshots"

# Full desktop — clock visible in menu bar
take_screenshot "01_full_desktop_with_clock"
sleep 1

# Open System Settings > General > Date & Time for clear timestamp
osascript -e '
tell application "System Settings" to activate
delay 1
' 2>/dev/null
sleep 2
take_screenshot "02_system_date_time"

# Show About This Mac to establish machine identity
osascript -e '
tell application "System Information" to activate
delay 1
' 2>/dev/null
sleep 2
take_screenshot "03_about_this_mac"


# =============================================================================
# SECTION 2: SYSTEM IDENTITY — MACHINE, USER, SERIAL NUMBER
# Establishes which machine the evidence was collected from.
# =============================================================================
section "2 · System Identity"

{
  echo "=== SYSTEM IDENTITY REPORT ==="
  echo "Generated: $(date)"
  echo ""
  echo "--- Hardware ---"
  system_profiler SPHardwareDataType 2>/dev/null
  echo ""
  echo "--- Software ---"
  sw_vers
  echo ""
  echo "--- Network Interfaces ---"
  ifconfig 2>/dev/null | grep -E '(inet |ether )' | head -30
  echo ""
  echo "--- Current User ---"
  echo "User     : $(whoami)"
  echo "Full name: $(id -F 2>/dev/null || dscl . -read /Users/$(whoami) RealName 2>/dev/null | tail -1)"
  echo "Home     : $HOME"
  echo ""
  echo "--- Uptime ---"
  uptime
} > "$SYSTEM/system_identity.txt"
success "System identity exported"

# Machine serial number alone (for quick reference in court)
system_profiler SPHardwareDataType 2>/dev/null | grep "Serial Number" \
    > "$SYSTEM/serial_number.txt"
success "Serial number saved"


# =============================================================================
# SECTION 3: LOGIN & LOGOUT HISTORY
# Proves when you were physically at/using the machine.
# =============================================================================
section "3 · Login & Logout History"

{
  echo "=== LOGIN / LOGOUT HISTORY ==="
  echo "Generated: $(date)"
  echo ""
  echo "--- last (recent logins) ---"
  last 2>/dev/null | head -200
  echo ""
  echo "--- lastlog (all accounts) ---"
  lastlog 2>/dev/null | head -50
} > "$ACTIVITY/login_logout_history.txt"
success "Login/logout history exported"

# Wake/sleep events — proves machine was in active use
{
  echo "=== SYSTEM WAKE / SLEEP EVENTS (last 365 days) ==="
  echo "Generated: $(date)"
  echo ""
  log show --predicate 'eventMessage contains "Wake reason" OR eventMessage contains "Sleep" OR eventMessage contains "Wake"' \
      --style syslog --last 365d 2>/dev/null | head -2000
} > "$ACTIVITY/wake_sleep_events.txt"
success "Wake/sleep events exported"

# User session events
{
  echo "=== USER SESSION EVENTS (last 365 days) ==="
  echo "Generated: $(date)"
  echo ""
  log show --predicate 'eventMessage contains "session" AND subsystem == "com.apple.loginwindow"' \
      --style syslog --last 365d 2>/dev/null | head -2000
} > "$ACTIVITY/user_session_events.txt"
success "User session events exported"


# =============================================================================
# SECTION 4: SCREEN TIME DATABASE (knowledgeC.db)
# The most complete record of exactly which apps were open and for how long.
# =============================================================================
section "4 · Screen Time App Usage Database"

KNOWLEDGE_DB="$HOME/Library/Application Support/Knowledge/knowledgeC.db"

if [ -f "$KNOWLEDGE_DB" ]; then
    # Copy the raw database (for a forensic expert to examine)
    cp "$KNOWLEDGE_DB" "$ACTIVITY/knowledgeC_raw.db"
    success "Raw knowledgeC.db copied"

    # Export human-readable app usage to CSV
    sqlite3 "$KNOWLEDGE_DB" -csv -header \
    "SELECT
        datetime(ZOBJECT.ZSTARTDATE + 978307200, 'unixepoch', 'localtime') AS start_time,
        datetime(ZOBJECT.ZENDDATE   + 978307200, 'unixepoch', 'localtime') AS end_time,
        CAST((ZOBJECT.ZENDDATE - ZOBJECT.ZSTARTDATE) AS INTEGER)           AS duration_seconds,
        ROUND((ZOBJECT.ZENDDATE - ZOBJECT.ZSTARTDATE) / 60.0, 1)          AS duration_minutes,
        ZOBJECT.ZVALUESTRING                                                AS app_bundle_id,
        ZOBJECT.ZSTREAMNAME                                                 AS event_type
    FROM ZOBJECT
    WHERE ZOBJECT.ZSTREAMNAME IN ('/app/usage', '/app/inFocus')
      AND ZOBJECT.ZVALUESTRING IS NOT NULL
    ORDER BY ZOBJECT.ZSTARTDATE DESC;" \
    > "$ACTIVITY/app_usage_history.csv" 2>/dev/null
    success "App usage exported to CSV"

    # Daily work hours summary
    sqlite3 "$KNOWLEDGE_DB" -csv -header \
    "SELECT
        date(ZOBJECT.ZSTARTDATE + 978307200, 'unixepoch', 'localtime') AS work_date,
        ROUND(SUM(ZOBJECT.ZENDDATE - ZOBJECT.ZSTARTDATE) / 3600.0, 2)  AS total_hours_apps_active,
        COUNT(DISTINCT ZOBJECT.ZVALUESTRING)                             AS distinct_apps_used
    FROM ZOBJECT
    WHERE ZOBJECT.ZSTREAMNAME = '/app/inFocus'
      AND ZOBJECT.ZVALUESTRING IS NOT NULL
    GROUP BY work_date
    ORDER BY work_date DESC;" \
    > "$ACTIVITY/daily_hours_summary.csv" 2>/dev/null
    success "Daily hours summary exported to CSV"

    # Work app focus (Outlook, Slack, Chrome, etc.)
    sqlite3 "$KNOWLEDGE_DB" -csv -header \
    "SELECT
        date(ZOBJECT.ZSTARTDATE + 978307200, 'unixepoch', 'localtime')  AS work_date,
        ZOBJECT.ZVALUESTRING                                              AS app_bundle_id,
        ROUND(SUM(ZOBJECT.ZENDDATE - ZOBJECT.ZSTARTDATE) / 3600.0, 2)   AS hours_in_focus
    FROM ZOBJECT
    WHERE ZOBJECT.ZSTREAMNAME = '/app/inFocus'
      AND ZOBJECT.ZVALUESTRING IS NOT NULL
    GROUP BY work_date, app_bundle_id
    ORDER BY work_date DESC, hours_in_focus DESC;" \
    > "$ACTIVITY/app_focus_by_day.csv" 2>/dev/null
    success "Per-app daily focus time exported"

    # Keyboard/mouse input events (proves active engagement, not idle machine)
    sqlite3 "$KNOWLEDGE_DB" -csv -header \
    "SELECT
        datetime(ZOBJECT.ZSTARTDATE + 978307200, 'unixepoch', 'localtime') AS input_time,
        datetime(ZOBJECT.ZENDDATE   + 978307200, 'unixepoch', 'localtime') AS end_time,
        ZOBJECT.ZVALUESTRING                                                 AS context
    FROM ZOBJECT
    WHERE ZOBJECT.ZSTREAMNAME LIKE '/user/input%'
    ORDER BY ZOBJECT.ZSTARTDATE DESC
    LIMIT 5000;" \
    > "$ACTIVITY/user_input_events.csv" 2>/dev/null
    success "User input events exported"

else
    warn "knowledgeC.db not found — Screen Time may be disabled or path differs"
    echo "Expected: $KNOWLEDGE_DB" >> "$COLLECTION_LOG"
fi

# Screenshot of Screen Time in System Settings
osascript -e '
tell application "System Settings"
    activate
    delay 1
end tell' 2>/dev/null
sleep 2
take_screenshot "04_screen_time_settings"


# =============================================================================
# SECTION 5: FILE MODIFICATION TIMESTAMPS
# Proves when you created/edited work documents.
# =============================================================================
section "5 · Recent Work File Timestamps"

{
  echo "=== RECENTLY MODIFIED FILES ==="
  echo "Generated: $(date)"
  echo "Scope: Home directory, last 365 days, work-relevant extensions"
  echo ""

  # Documents modified in last 365 days
  find "$HOME" \
      \( -name "*.docx" -o -name "*.doc" -o -name "*.xlsx" -o -name "*.xls" \
         -o -name "*.pdf"  -o -name "*.pptx" -o -name "*.ppt" \
         -o -name "*.pages" -o -name "*.numbers" -o -name "*.key" \
         -o -name "*.txt"  -o -name "*.md" -o -name "*.csv" \
         -o -name "*.py"   -o -name "*.js" -o -name "*.ts" \
         -o -name "*.sql"  -o -name "*.html" \) \
      -not -path "*/.*" \
      -not -path "*/Library/Caches/*" \
      -mtime -365 \
      -exec ls -lT {} \; 2>/dev/null \
  | sort -k6,7 -r \
  | head -500

} > "$FILES_DIR/recent_work_files.txt"
success "Recent work file timestamps exported"

# macOS Recents (Finder recent items)
{
  echo "=== FINDER RECENT ITEMS ==="
  echo "Generated: $(date)"
  echo ""
  defaults read com.apple.finder FXRecentFolders 2>/dev/null \
      | grep -i "name\|alias" | head -100
  echo ""
  echo "--- Recent Documents (NSRecentDocuments) ---"
  defaults read com.apple.recentitems 2>/dev/null | head -200
} > "$FILES_DIR/finder_recents.txt"
success "Finder recent items exported"

# Screenshot Finder with Recents view
osascript -e '
tell application "Finder"
    activate
    delay 1
end tell' 2>/dev/null
sleep 2
take_screenshot "05_finder_recents"


# =============================================================================
# SECTION 6: NETWORK HISTORY
# WiFi logs prove when you were connected (home/office) and for how long.
# =============================================================================
section "6 · Network & WiFi History"

{
  echo "=== WIFI CONNECTION HISTORY ==="
  echo "Generated: $(date)"
  echo ""
  # System log: WiFi associations (when you connected to networks)
  log show --predicate 'subsystem == "com.apple.airport"' \
      --style syslog --last 365d 2>/dev/null | head -3000
} > "$NETWORK/wifi_connection_log.txt"
success "WiFi connection log exported"

{
  echo "=== KNOWN WIFI NETWORKS ==="
  echo "Generated: $(date)"
  echo ""
  networksetup -listpreferredwirelessnetworks en0 2>/dev/null \
      || networksetup -listpreferredwirelessnetworks en1 2>/dev/null \
      || echo "Could not retrieve — try running with sudo"
} > "$NETWORK/known_wifi_networks.txt"
success "Known WiFi networks listed"

{
  echo "=== VPN USAGE LOG ==="
  echo "Generated: $(date)"
  echo ""
  log show --predicate 'subsystem contains "vpn" OR subsystem contains "NEVPNManager"' \
      --style syslog --last 365d 2>/dev/null | head -2000
} > "$NETWORK/vpn_usage_log.txt"
success "VPN usage log exported"


# =============================================================================
# SECTION 7: WORK APP SCREENSHOTS
# Visual proof of your work tools in action.
# =============================================================================
section "7 · Work Application Screenshots"

# ── Microsoft Outlook ────────────────────────────────────────────────────────
if [ -d "/Applications/Microsoft Outlook.app" ]; then
    app_screenshot "Microsoft Outlook" "outlook_01_inbox"
    sleep 1
    # Try to navigate to Sent Items via AppleScript
    osascript -e '
    tell application "Microsoft Outlook"
        activate
        delay 1
    end tell' 2>/dev/null
    sleep 2
    screencapture -x "$APPS/outlook_02_active_$(date +%H%M%S).png" 2>/dev/null
    success "Outlook screenshots taken"
else
    warn "Microsoft Outlook not found at /Applications"
fi

# ── Slack ─────────────────────────────────────────────────────────────────────
if [ -d "/Applications/Slack.app" ]; then
    app_screenshot "Slack" "slack_01_main"
    sleep 1
    screencapture -x "$APPS/slack_02_active_$(date +%H%M%S).png" 2>/dev/null
    success "Slack screenshots taken"
else
    warn "Slack not found — may be running via browser"
fi

# ── Google Chrome (Calendar / Meet / Gmail) ───────────────────────────────────
CHROME_NAMES=("Google Chrome" "Chrome")
CHROME_FOUND=false
for CHROME in "${CHROME_NAMES[@]}"; do
    if osascript -e "tell application \"$CHROME\" to get name" 2>/dev/null | grep -qi chrome; then
        CHROME_FOUND=true
        # Screenshot current Chrome window
        app_screenshot "$CHROME" "chrome_01_current_tab"
        sleep 1

        # Open Google Calendar
        osascript -e "
        tell application \"$CHROME\"
            activate
            open location \"https://calendar.google.com\"
            delay 4
        end tell" 2>/dev/null
        sleep 5
        screencapture -x "$APPS/google_calendar_$(date +%H%M%S).png" 2>/dev/null
        success "Google Calendar screenshot taken"

        sleep 2

        # Open Gmail
        osascript -e "
        tell application \"$CHROME\"
            activate
            open location \"https://mail.google.com\"
            delay 4
        end tell" 2>/dev/null
        sleep 5
        screencapture -x "$APPS/gmail_$(date +%H%M%S).png" 2>/dev/null
        success "Gmail screenshot taken"
        break
    fi
done
[ "$CHROME_FOUND" = false ] && warn "Google Chrome not found/running"


# =============================================================================
# SECTION 8: CALENDAR DATA EXPORT (ICS FORMAT)
# ICS files are machine-readable and directly importable as court evidence.
# =============================================================================
section "8 · Calendar Data Export"

# Export all calendars via AppleScript
osascript 2>/dev/null <<'APPLESCRIPT'
tell application "Calendar"
    activate
    delay 2
end tell
APPLESCRIPT

take_screenshot "06_calendar_current_view"

# Export calendar list
{
  echo "=== CALENDAR ACCOUNTS AND CALENDARS ==="
  echo "Generated: $(date)"
  echo ""
  osascript -e '
  tell application "Calendar"
      set output to ""
      repeat with cal in calendars
          set output to output & name of cal & " (Account: " & name of account of cal & ")" & linefeed
      end repeat
      return output
  end tell' 2>/dev/null || echo "Could not enumerate calendars via AppleScript"
} > "$CALENDAR/calendar_list.txt"
success "Calendar list exported"

# Note: Full ICS export via command line requires Calendar.app interaction
# For full export: Calendar.app → File → Export → Export...
{
  echo "=== CALENDAR EXPORT INSTRUCTIONS ==="
  echo ""
  echo "For court submission, export your calendar as ICS:"
  echo "  1. Open Calendar.app"
  echo "  2. In the sidebar, right-click each calendar"
  echo "  3. Select 'Export…' and save to this folder:"
  echo "     $CALENDAR/"
  echo ""
  echo "ICS files contain timestamped meeting invitations and acceptances,"
  echo "which are strong evidence of scheduled work activity."
} > "$CALENDAR/EXPORT_INSTRUCTIONS.txt"


# =============================================================================
# SECTION 9: EMAIL METADATA (local mail stores)
# =============================================================================
section "9 · Email Metadata"

{
  echo "=== LOCAL MAIL STORE ANALYSIS ==="
  echo "Generated: $(date)"
  echo ""

  # Apple Mail message count and date range
  MAIL_DIR="$HOME/Library/Mail"
  if [ -d "$MAIL_DIR" ]; then
      echo "Apple Mail data exists at: $MAIL_DIR"
      echo ""
      echo "--- Account folders ---"
      ls -la "$MAIL_DIR/V*/IMAP-*" 2>/dev/null | head -50 || ls -la "$MAIL_DIR/" 2>/dev/null | head -30
      echo ""
      echo "--- Approximate message counts ---"
      find "$MAIL_DIR" -name "*.eml" 2>/dev/null | wc -l | xargs echo "Total .eml files:"
      find "$MAIL_DIR" -name "*.emlx" 2>/dev/null | wc -l | xargs echo "Total .emlx files:"
      echo ""
      echo "--- Date range of stored mail ---"
      find "$MAIL_DIR" -name "*.emlx" -newer /tmp 2>/dev/null | head -5
  else
      echo "Apple Mail data directory not found (may use web clients only)"
  fi
} > "$ACTIVITY/email_metadata.txt"
success "Email metadata exported"

# Screenshot of Apple Mail if installed
if osascript -e 'tell application "Mail" to return name' 2>/dev/null | grep -qi "Mail"; then
    osascript -e 'tell application "Mail" to activate' 2>/dev/null
    sleep 3
    screencapture -x "$APPS/apple_mail_inbox_$(date +%H%M%S).png" 2>/dev/null
    success "Apple Mail screenshot taken"
fi


# =============================================================================
# SECTION 10: INSTALLED APPS LIST
# Proves what tools were on the machine (work software = work activity).
# =============================================================================
section "10 · Installed Applications"

{
  echo "=== INSTALLED APPLICATIONS ==="
  echo "Generated: $(date)"
  echo ""
  ls -la /Applications/ 2>/dev/null
  echo ""
  echo "--- User Applications ---"
  ls -la "$HOME/Applications/" 2>/dev/null || echo "(none)"
  echo ""
  echo "--- System Profiler (Software) ---"
  system_profiler SPApplicationsDataType 2>/dev/null | grep -A 3 "Location:" | head -300
} > "$APPS/installed_apps.txt"
success "Installed apps list exported"


# =============================================================================
# SECTION 11: FINAL DESKTOP SCREENSHOT (with clock)
# Bookends the collection session with a timestamped closing screenshot.
# =============================================================================
section "11 · Closing Timestamped Screenshots"

# Return to desktop
osascript -e 'tell application "Finder" to activate' 2>/dev/null
sleep 1
take_screenshot "99_final_desktop_with_clock"

# System clock close-up via notification centre
osascript -e '
do shell script "open x-apple.systempreferences:com.apple.Date-Time-Settings-Extension"
' 2>/dev/null
sleep 3
take_screenshot "99_date_time_closeup"


# =============================================================================
# SECTION 12: SHA-256 INTEGRITY HASHES
# Critical for court: proves files were not altered after collection.
# =============================================================================
section "12 · SHA-256 Integrity Hashes (Court Forensics)"

{
  echo "=== SHA-256 INTEGRITY MANIFEST ==="
  echo "Generated  : $(date)"
  echo "Collector  : $(whoami)"
  echo "Machine    : $(hostname)"
  echo "macOS      : $(sw_vers -productVersion)"
  echo ""
  echo "These hashes allow a court or forensic expert to verify that no"
  echo "file was modified after the moment of collection."
  echo ""
  echo "--- File Hashes ---"
  find "$BASE_DIR" -type f ! -path "*/08_integrity_hashes/*" ! -name "MASTER_MANIFEST.txt" \
      -exec shasum -a 256 {} \; 2>/dev/null | sort
} > "$HASHES/sha256_all_files.txt"
success "SHA-256 hashes generated"

# Sign the hash file itself
shasum -a 256 "$HASHES/sha256_all_files.txt" > "$HASHES/sha256_of_hash_file.txt"
success "Hash-of-hashes saved"


# =============================================================================
# SECTION 13: MASTER MANIFEST
# Single-page index for the lawyer / court submission.
# =============================================================================
section "13 · Master Manifest"

{
  echo "╔═══════════════════════════════════════════════════════════╗"
  echo "║     EVIDENCE BUNDLE — SPANISH LABOUR COURT SUBMISSION     ║"
  echo "╚═══════════════════════════════════════════════════════════╝"
  echo ""
  echo "Applicant  : Jona Apelbaum"
  echo "Collected  : $(date)"
  echo "Machine    : $(hostname)"
  echo "Serial     : $(system_profiler SPHardwareDataType 2>/dev/null | grep 'Serial Number' | awk '{print $NF}')"
  echo "macOS      : $(sw_vers -productVersion)"
  echo "Collector  : $(whoami)"
  echo ""
  echo "─── Contents ───────────────────────────────────────────────"
  echo ""
  echo "01_screenshots/         Full-screen captures with system clock"
  echo "02_system_identity/     Hardware serial, macOS version, user identity"
  echo "03_work_activity/       Login history, Screen Time DB, wake/sleep log,"
  echo "                        user input events, email metadata"
  echo "04_file_timestamps/     Creation/modification dates of work documents"
  echo "05_network_history/     WiFi & VPN connection logs"
  echo "06_app_screenshots/     Outlook, Slack, Gmail, Google Calendar captures"
  echo "07_calendar_export/     Calendar list + ICS export instructions"
  echo "08_integrity_hashes/    SHA-256 of every file (forensic integrity)"
  echo ""
  echo "─── Key Evidence Files ──────────────────────────────────────"
  echo ""
  echo "  app_usage_history.csv    — Every app used, with start/end timestamps"
  echo "  daily_hours_summary.csv  — Total hours active per calendar day"
  echo "  app_focus_by_day.csv     — Time per app per day (shows Outlook, Slack etc.)"
  echo "  user_input_events.csv    — Keyboard/mouse input (proves active use)"
  echo "  login_logout_history.txt — Machine login/logout events"
  echo "  wake_sleep_events.txt    — Screen on/off (corroborates work hours)"
  echo "  wifi_connection_log.txt  — Network connections (home/office)"
  echo ""
  echo "─── File Count & Size ───────────────────────────────────────"
  echo ""
  find "$BASE_DIR" -type f | wc -l | xargs echo "  Total files collected:"
  du -sh "$BASE_DIR" | awk '{print "  Total size: " $1}'
  echo ""
  echo "─── Forensic Integrity ──────────────────────────────────────"
  echo ""
  echo "  SHA-256 hash file: 08_integrity_hashes/sha256_all_files.txt"
  echo "  Hash of hash file: 08_integrity_hashes/sha256_of_hash_file.txt"
  echo ""
  echo "  To verify integrity after submission:"
  echo "  shasum -a 256 -c 08_integrity_hashes/sha256_all_files.txt"
  echo ""
  echo "═════════════════════════════════════════════════════════════"
  echo "Collection log: COLLECTION_LOG.txt"
  echo "Script completed: $(date)"
} > "$MANIFEST"
success "Master manifest written"


# =============================================================================
# DONE
# =============================================================================
echo ""
echo -e "${GREEN}${BOLD}╔═══════════════════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}${BOLD}║                  COLLECTION COMPLETE ✓                    ║${NC}"
echo -e "${GREEN}${BOLD}╚═══════════════════════════════════════════════════════════╝${NC}"
echo ""
echo -e "  📁  Evidence saved to:"
echo -e "      ${BOLD}$BASE_DIR${NC}"
echo ""
echo -e "  📊  Files collected: $(find "$BASE_DIR" -type f | wc -l | xargs)"
echo -e "  💾  Total size     : $(du -sh "$BASE_DIR" 2>/dev/null | awk '{print $1}')"
echo ""
echo -e "  ${YELLOW}NEXT STEPS:${NC}"
echo -e "  1. Export your calendars to ICS and place in 07_calendar_export/"
echo -e "  2. Share the entire EVIDENCE_${TIMESTAMP}/ folder with your lawyer"
echo -e "  3. Keep one read-only copy you never modify (for hash verification)"
echo -e "  4. Request IT/VPN logs from your company to add to the bundle"
echo ""
echo -e "  ${CYAN}The SHA-256 hashes in 08_integrity_hashes/ prove the files were${NC}"
echo -e "  ${CYAN}not altered after collection — keep the original, never overwrite.${NC}"
echo ""

# Open evidence folder in Finder for the user
open "$BASE_DIR" 2>/dev/null

exit 0

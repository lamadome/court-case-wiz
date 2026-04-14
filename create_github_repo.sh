#!/bin/bash
# =============================================================================
# CREATE GITHUB REPO + PUSH
# Run this ONCE from the folder that contains evidence_analyzer.py.
#
#   Step 1 — get a token:
#     https://github.com/settings/tokens/new
#     Note: "labour-evidence-repo"  |  Scope: repo (full control)
#
#   Step 2 — run:
#     export GITHUB_TOKEN="ghp_..."
#     chmod +x create_github_repo.sh
#     ./create_github_repo.sh
# =============================================================================

set -euo pipefail

ORG="lamadome"
REPO="labour-evidence-collector"
DESCRIPTION="Intelligent digital evidence collector and AI legal analyser for Spanish labour court"
PRIVATE=true          # change to false to make it public

# ── Preflight checks ──────────────────────────────────────────────────────────
if [ -z "${GITHUB_TOKEN:-}" ]; then
  echo ""
  echo "⚠  GITHUB_TOKEN is not set."
  echo ""
  echo "   1. Go to: https://github.com/settings/tokens/new"
  echo "   2. Note:   labour-evidence-repo"
  echo "   3. Scope:  check 'repo' (full control)"
  echo "   4. Click:  Generate token → copy it"
  echo "   5. Run:    export GITHUB_TOKEN='ghp_...'"
  echo "   6. Re-run: ./create_github_repo.sh"
  echo ""
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

# ── Clean up any broken .git from earlier (sandbox artefact) ─────────────────
if [ -f ".git/index.lock" ]; then
  echo "  Removing stale .git/index.lock …"
  rm -f ".git/index.lock"
fi

# If there is a .git but it has no commits, remove it entirely and start fresh
if [ -d ".git" ] && ! git rev-parse HEAD &>/dev/null 2>&1; then
  echo "  Removing incomplete .git directory …"
  rm -rf .git
fi

# ── Create the repo via GitHub API ───────────────────────────────────────────
echo ""
echo "▶ Creating repo ${ORG}/${REPO} on GitHub …"

RESPONSE=$(curl -s -w "\n%{http_code}" \
  -X POST \
  -H "Authorization: Bearer ${GITHUB_TOKEN}" \
  -H "Accept: application/vnd.github+json" \
  -H "X-GitHub-Api-Version: 2022-11-28" \
  "https://api.github.com/orgs/${ORG}/repos" \
  -d "{
    \"name\":        \"${REPO}\",
    \"description\": \"${DESCRIPTION}\",
    \"private\":     ${PRIVATE},
    \"auto_init\":   false
  }")

HTTP_CODE=$(echo "$RESPONSE" | tail -1)
BODY=$(echo "$RESPONSE" | head -n -1)

if [ "$HTTP_CODE" = "201" ]; then
  echo "  ✓  Repo created: https://github.com/${ORG}/${REPO}"
elif [ "$HTTP_CODE" = "422" ]; then
  echo "  ℹ  Repo already exists — will push to it."
elif [ "$HTTP_CODE" = "404" ]; then
  echo "  ✗  Organisation '${ORG}' not found or token lacks org:write."
  echo "     Trying to create under your personal account instead …"
  RESPONSE=$(curl -s -w "\n%{http_code}" \
    -X POST \
    -H "Authorization: Bearer ${GITHUB_TOKEN}" \
    -H "Accept: application/vnd.github+json" \
    -H "X-GitHub-Api-Version: 2022-11-28" \
    "https://api.github.com/user/repos" \
    -d "{
      \"name\":        \"${REPO}\",
      \"description\": \"${DESCRIPTION}\",
      \"private\":     ${PRIVATE},
      \"auto_init\":   false
    }")
  HTTP_CODE=$(echo "$RESPONSE" | tail -1)
  BODY=$(echo "$RESPONSE" | head -n -1)
  if [ "$HTTP_CODE" = "201" ]; then
    GITHUB_USER=$(echo "$BODY" | python3 -c "import sys,json; print(json.load(sys.stdin)['owner']['login'])")
    ORG="$GITHUB_USER"
    echo "  ✓  Repo created under personal account: https://github.com/${ORG}/${REPO}"
  else
    echo "  ✗  GitHub API returned HTTP ${HTTP_CODE}"
    echo "$BODY" | python3 -m json.tool 2>/dev/null || echo "$BODY"
    exit 1
  fi
else
  echo "  ✗  GitHub API returned HTTP ${HTTP_CODE}"
  echo "$BODY" | python3 -m json.tool 2>/dev/null || echo "$BODY"
  exit 1
fi

# ── Git init & commit ─────────────────────────────────────────────────────────
echo ""
echo "▶ Initialising git repository …"

git init -b main
git config user.name  "Jona Apelbaum"
git config user.email "jona@gradientangel.ai"

git add README.md evidence_analyzer.py collect_evidence.sh .gitignore create_github_repo.sh
git commit -m "feat: initial commit — evidence collector and AI analyser

- evidence_analyzer.py : Python + Claude Opus collection & legal analysis
- collect_evidence.sh  : bash fallback (no API key required)
- README.md            : setup, legal framework, output structure
- .gitignore           : excludes EVIDENCE_* bundles and secrets"

# ── Push ──────────────────────────────────────────────────────────────────────
echo ""
echo "▶ Pushing to GitHub …"

AUTH_URL="https://${GITHUB_TOKEN}@github.com/${ORG}/${REPO}.git"
git remote remove origin 2>/dev/null || true
git remote add origin "$AUTH_URL"
git push -u origin main

echo ""
echo "╔══════════════════════════════════════════════════════════════╗"
echo "║  ✓  Repository live                                         ║"
echo "╚══════════════════════════════════════════════════════════════╝"
echo ""
echo "  URL    : https://github.com/${ORG}/${REPO}"
echo ""
echo "  NEXT STEPS:"
echo "  • Add ANTHROPIC_API_KEY as a repo secret so collaborators"
echo "    can run the analyser without exposing the key in code:"
echo "    Repo → Settings → Secrets and variables → Actions → New secret"
echo ""
echo "  • Never commit an EVIDENCE_* bundle — it contains personal data."
echo ""

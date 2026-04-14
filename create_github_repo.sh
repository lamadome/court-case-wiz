#!/bin/bash
# =============================================================================
# CREATE GITHUB REPO + PUSH
# Run this ONCE on your laptop after setting GITHUB_TOKEN.
#
#   export GITHUB_TOKEN="ghp_..."      # github.com → Settings → Developer settings
#   chmod +x create_github_repo.sh
#   ./create_github_repo.sh
# =============================================================================

set -euo pipefail

ORG="lamadome"
REPO="labour-evidence-collector"
DESCRIPTION="Intelligent digital evidence collector and AI legal analyser for Spanish labour court"
PRIVATE=true          # set to false if you want it public

# ── Checks ────────────────────────────────────────────────────────────────────
if [ -z "${GITHUB_TOKEN:-}" ]; then
  echo ""
  echo "⚠  GITHUB_TOKEN is not set."
  echo ""
  echo "   1. Go to: https://github.com/settings/tokens/new"
  echo "   2. Note: 'labour-evidence-repo'"
  echo "   3. Scopes: check 'repo' (full control)"
  echo "   4. Generate token → copy it"
  echo "   5. Run:  export GITHUB_TOKEN='ghp_...'"
  echo "   6. Re-run this script."
  echo ""
  exit 1
fi

echo ""
echo "▶ Creating repo ${ORG}/${REPO} on GitHub …"

# ── Create the repo via GitHub API ───────────────────────────────────────────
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
  CLONE_URL=$(echo "$BODY" | python3 -c "import sys,json; print(json.load(sys.stdin)['clone_url'])")
  echo "✓  Repo created: https://github.com/${ORG}/${REPO}"
elif [ "$HTTP_CODE" = "422" ]; then
  echo "ℹ  Repo already exists — continuing with push …"
  CLONE_URL="https://github.com/${ORG}/${REPO}.git"
else
  echo "✗  GitHub API returned HTTP ${HTTP_CODE}"
  echo "$BODY" | python3 -m json.tool 2>/dev/null || echo "$BODY"
  exit 1
fi

# ── Git init & push ───────────────────────────────────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

git init -b main
git add README.md evidence_analyzer.py collect_evidence.sh .gitignore
git commit -m "feat: initial commit — evidence collector and AI analyser"

# Use token in remote URL so no interactive prompt
AUTH_URL="https://${GITHUB_TOKEN}@github.com/${ORG}/${REPO}.git"
git remote remove origin 2>/dev/null || true
git remote add origin "$AUTH_URL"
git push -u origin main

echo ""
echo "✓  Code pushed to: https://github.com/${ORG}/${REPO}"
echo ""
echo "  Next: open the repo, go to Settings → Secrets and add"
echo "  ANTHROPIC_API_KEY so collaborators can run the analyser."
echo ""

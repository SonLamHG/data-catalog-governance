#!/bin/bash
# Install git pre-push hook for AI log pipeline (scan + submit)
set -e

HOOK_FILE=".git/hooks/pre-push"

cat > "$HOOK_FILE" << 'EOF'
#!/bin/bash
# AI Log pipeline: scan Antigravity sessions → submit to grading server
# Cross-platform: tries python3 (Linux/Mac), then python, then py (Windows Launcher)

PYTHON=""
if command -v python3 >/dev/null 2>&1; then
    PYTHON="python3"
elif command -v python >/dev/null 2>&1; then
    PYTHON="python"
elif command -v py >/dev/null 2>&1; then
    PYTHON="py"
else
    echo "[ai-log] Python not found — skipping log pipeline." >&2
    exit 0
fi

# Step 1: Scan Antigravity conversation history and append new entries to session.jsonl
echo "[ai-log] Scanning Antigravity sessions..." >&2
$PYTHON scripts/log_antigravity.py --auto

# Step 2: Submit all entries in session.jsonl to the grading server
$PYTHON scripts/submit_log.py

exit 0  # Never block push
EOF

chmod +x "$HOOK_FILE"
echo "[ai-log] Git pre-push hook installed."

# Create .ai-log directory if not exists
mkdir -p .ai-log
touch .ai-log/.gitkeep

echo "[ai-log] Setup complete. Configure AI_LOG_SERVER in your .env file."

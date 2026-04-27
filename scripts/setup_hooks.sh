#!/bin/bash
# Install git pre-push hook for AI log submission
set -e

HOOK_FILE=".git/hooks/pre-push"

cat > "$HOOK_FILE" << 'EOF'
#!/bin/sh
# Submit AI logs to grading server before push

REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null)"
if [ -n "$REPO_ROOT" ]; then
	cd "$REPO_ROOT" || exit 0
fi

if command -v py >/dev/null 2>&1; then
	py -3 scripts/submit_log.py
elif command -v python3 >/dev/null 2>&1; then
	python3 scripts/submit_log.py
elif command -v python >/dev/null 2>&1; then
	python scripts/submit_log.py
else
	echo "[ai-log] Python not found. Skipping submission." >&2
fi

exit 0  # Never block push
EOF

chmod +x "$HOOK_FILE"
echo "[ai-log] Git pre-push hook installed."

# Create .ai-log directory if not exists
mkdir -p .ai-log
touch .ai-log/.gitkeep

echo "[ai-log] Setup complete. Configure AI_LOG_SERVER in your .env file."

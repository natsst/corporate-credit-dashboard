#!/bin/bash
# run_credit.command — Double-click launcher for the Credit Analysis Dashboard.
# macOS will open this in Terminal and execute it automatically.
# On first run: creates a virtual environment and installs all dependencies.
# On subsequent runs: activates the existing venv and starts the app directly.

# ── Resolve the directory where this script lives ────────────────────────────
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$SCRIPT_DIR"

echo "============================================"
echo "  Corporate Credit Analysis Dashboard"
echo "============================================"
echo ""

# ── Create virtual environment on first run ───────────────────────────────────
if [ ! -d ".venv" ]; then
    echo "▶  First run detected — creating virtual environment..."
    python3 -m venv .venv
    echo "✓  Virtual environment created."
    echo ""
fi

# ── Activate virtual environment ─────────────────────────────────────────────
echo "▶  Activating virtual environment..."
source .venv/bin/activate
echo "✓  Virtual environment active."
echo ""

# ── Install / sync all dependencies ──────────────────────────────────────────
# Always run so any missing or outdated package is caught automatically.
# pip is a no-op for packages already at the correct version.
echo "▶  Installing / verifying dependencies..."
pip install -r requirements.txt --quiet
echo "✓  Dependencies ready."
echo ""

# ── Launch the app ────────────────────────────────────────────────────────────
echo "▶  Starting Streamlit app..."
echo "   URL: http://localhost:8501"
echo ""
echo "   Press Ctrl+C in this window to stop the server."
echo ""

streamlit run app.py --server.headless false

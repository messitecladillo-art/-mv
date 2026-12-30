#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "============================================================"
echo "  Code-Driven MV Skills v1.0 - macOS / Linux Installer"
echo "  Includes: retro-game-pixel-mv / 小克像素mv / 赛璐璐视频skill"
echo "============================================================"
echo "Select target AI agent directory:"
echo "  [1] Antigravity Global Skills  (~/.gemini/config/skills)"
echo "  [2] Antigravity Plugin Bundle  (~/.gemini/config/plugins/code-mv-skills)"
echo "  [3] Claude Code Global Skills  (~/.claude/skills)"
echo "  [4] Generic Agent Skills       (~/.agents/skills)"
read -rp "Enter choice [1-4] (default 1): " CHOICE
CHOICE="${CHOICE:-1}"

case "$CHOICE" in
  1) TARGET="$HOME/.gemini/config/skills" ;;
  2) TARGET="$HOME/.gemini/config/plugins/code-mv-skills" ;;
  3) TARGET="$HOME/.claude/skills" ;;
  4) TARGET="$HOME/.agents/skills" ;;
  *) echo "Invalid choice."; exit 1 ;;
esac

echo "[1/3] Installing to: $TARGET"
mkdir -p "$TARGET"
if [ "$CHOICE" = "2" ]; then
  cp -R "$SCRIPT_DIR/skills" "$TARGET/"
  cp -R "$SCRIPT_DIR/rules" "$TARGET/"
  cp "$SCRIPT_DIR/plugin.json" "$TARGET/"
else
  cp -R "$SCRIPT_DIR/skills/retro-game-pixel-mv" "$TARGET/"
  cp -R "$SCRIPT_DIR/skills/小克像素mv" "$TARGET/"
  cp -R "$SCRIPT_DIR/skills/赛璐璐视频skill" "$TARGET/"
fi
echo "      Done!"

echo "[2/3] Checking Python & FFmpeg..."
command -v python3 >/dev/null && echo "      [OK] python3 found" || echo "      [WARN] python3 missing"
command -v ffmpeg  >/dev/null && echo "      [OK] ffmpeg found"  || echo "      [WARN] ffmpeg missing (brew install ffmpeg / apt install ffmpeg)"

read -rp "[3/3] Install Python dependencies now (requirements.txt)? [y/N]: " INST
if [[ "$INST" =~ ^[Yy]$ ]]; then
  python3 -m pip install -r "$SCRIPT_DIR/requirements.txt"
fi
echo "All set! Trigger with /retro-game-pixel-mv, /小克像素mv, or /赛璐璐视频skill."

#!/usr/bin/env bash
# install_ai_agents.sh — install headless CLI AI backup tools on this Linux server.
# Note: GUI/browser tools (ChatGPT desktop, Devin browser, Cline VS Code extension) cannot run headless
# in cron; this installs their server-capable CLI equivalents (Gemini CLI, Copilot CLI, Cursor Agent CLI,
# Kiro CLI, Aider, OpenHands CLI, OpenRouter Ori CLI, Codex, Claude Code).
#
# Usage:
#   bash scripts/install_ai_agents.sh --dry-run
#   bash scripts/install_ai_agents.sh --all
#   bash scripts/install_ai_agents.sh gemini copilot aider
set -u
export PATH="$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin:$PATH"

DRY=0
TARGETS=()
for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY=1 ;;
    --all) TARGETS=(claude gemini codex kiro copilot cursor aider openhands ori) ;;
    -h|--help)
      sed -n '2,12p' "$0"
      exit 0
      ;;
    *) TARGETS+=("$arg") ;;
  esac
done

if [ "${#TARGETS[@]}" -eq 0 ]; then
  TARGETS=(gemini copilot cursor aider openhands ori kiro)
fi

run_cmd() {
  echo "+ $*"
  if [ "$DRY" -eq 0 ]; then
    "$@" || echo "  (warning: failed -> $*)"
  fi
}

npm_global() {
  if command -v npm >/dev/null 2>&1; then
    mkdir -p "$HOME/.local"
    run_cmd npm install -g --prefix "$HOME/.local" "$1"
  else
    echo "  skip $1: npm not found"
  fi
}

for t in "${TARGETS[@]}"; do
  case "$t" in
    claude)
      command -v claude >/dev/null 2>&1 || run_cmd bash -c "curl -fsSL https://claude.ai/install.sh | bash"
      ;;
    gemini)
      npm_global "@google/gemini-cli"
      ;;
    codex)
      npm_global "@openai/codex"
      ;;
    copilot)
      npm_global "@github/copilot"
      ;;
    cursor)
      run_cmd bash -c "curl -fsSL https://cursor.com/install | bash"
      ;;
    kiro)
      run_cmd bash -c "curl -fsSL https://cli.kiro.dev/install | bash"
      ;;
    aider)
      if command -v uv >/dev/null 2>&1; then
        run_cmd uv tool install aider-chat
      else
        run_cmd bash -c "curl -LsSf https://aider.chat/install.sh | sh"
      fi
      ;;
    openhands)
      if command -v uv >/dev/null 2>&1; then
        run_cmd uv tool install openhands --python 3.12
      else
        echo "  skip openhands: uv not found"
      fi
      ;;
    ori)
      run_cmd bash -c "curl -fsSL https://openrouter.ai/labs/ori/install.sh | bash"
      ;;
    *)
      echo "Unknown target: $t"
      ;;
  esac
done

if [ "$DRY" -eq 0 ]; then
  echo ""
  python3 "$(dirname "$0")/ai_runner.py" ready || true
fi

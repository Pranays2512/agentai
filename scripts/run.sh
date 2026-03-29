#!/usr/bin/env bash
# run.sh — Start AgentAI (C++ OS server + Python LLM server + Java orchestrator)
set -e

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TASK="${*}"

echo "=== AgentAI Starting ==="

# ── Ports ──────────────────────────────────────────────────────────────────
PYTHON_PORT=7700
CPP_PORT=7701

cleanup() {
    echo ""
    echo "Shutting down..."
    if [ -n "$CPP_PID" ] && [ "$CPP_PID" != "0" ]; then
        kill "$CPP_PID" 2>/dev/null || true
    fi
    if [ -n "$PYTHON_PID" ] && [ "$PYTHON_PID" != "0" ]; then
        kill "$PYTHON_PID" 2>/dev/null || true
    fi
    echo "Done."
}
trap cleanup EXIT INT TERM

# ── 1. Start C++ OS automation server ──────────────────────────────────────
CPP_BIN="$ROOT/cpp/build/agentai_os"
if [ -f "$CPP_BIN" ]; then
    "$CPP_BIN" --port $CPP_PORT &
    CPP_PID=$!
    echo "✓ C++ OS server started (PID $CPP_PID, port $CPP_PORT)"
else
    echo "⚠ C++ binary not found — OS actions disabled. Run ./scripts/build.sh first."
    CPP_PID=0
fi

# ── 2. Start Python LLM + browser server ──────────────────────────────────
cd "$ROOT/python"
if [ -d "venv" ]; then
    source venv/bin/activate
fi
python3 server.py --port $PYTHON_PORT &
PYTHON_PID=$!
echo "✓ Python LLM server started (PID $PYTHON_PID, port $PYTHON_PORT)"

# Wait for servers to be ready
echo "Waiting for Python server to start..."
for i in {1..30}; do
    if nc -z 127.0.0.1 $PYTHON_PORT 2>/dev/null; then
        break
    fi
    sleep 0.5
done

# ── 3. Start Java orchestrator ─────────────────────────────────────────────
cd "$ROOT"
JAVA_JAR="$ROOT/java/out/agentai.jar"
if [ ! -f "$JAVA_JAR" ]; then
    JAVA_JAR="$ROOT/java/target/agentai.jar"
fi

if [ -f "$JAVA_JAR" ]; then
    if [ -n "$TASK" ]; then
        java -jar "$JAVA_JAR" "$TASK"
    else
        java -jar "$JAVA_JAR"
    fi
else
    echo ""
    echo "⚠ Java JAR not found. Running Python-only mode..."
    echo "  (Run ./scripts/build.sh to build the Java orchestrator)"
    echo ""
    # Fallback: Python standalone mode
    cd "$ROOT/python"
    if [ -d "venv" ]; then
        source venv/bin/activate
    fi
    if [ -n "$TASK" ]; then
        python3 -c "
import asyncio, sys
sys.path.insert(0, '.')
from llm.router import LLMRouter
from perception.dom_parser import DOMParser

async def main():
    router = LLMRouter('../config/config.yaml')
    result = await router.plan(
        task='''$TASK''',
        state={'url': 'about:blank', 'title': '', 'text': '', 'elements': []},
        history=[], memory_context='', model_mode='auto', step=1
    )
    print('Action:', result.get('action_type'))
    print('Answer:', result.get('answer') or result.get('description'))

asyncio.run(main())
"
    else
        echo "Start Python server manually: python3 python/server.py"
        echo "Then connect your own Java/CLI client on port $PYTHON_PORT"
        wait $PYTHON_PID
    fi
fi

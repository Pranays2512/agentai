#!/usr/bin/env bash
# build.sh — Build AgentAI (Java + C++ + Python deps)
set -e

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
echo "=== AgentAI Build ==="
echo "Root: $ROOT"

# ── 1. Python dependencies ─────────────────────────────────────────────────
echo ""
echo "── Python dependencies ──────────────────────────────────"
cd "$ROOT/python"
if [ ! -d "venv" ]; then
    python3 -m venv venv
fi
source venv/bin/activate
pip install \
    anthropic \
    openai \
    google-generativeai \
    playwright \
    sentence-transformers \
    pyyaml \
    numpy \
    --quiet

python3 -m playwright install chromium
echo "✓ Python deps installed"

# ── 2. Java (Maven or plain javac) ────────────────────────────────────────
echo ""
echo "── Java build ───────────────────────────────────────────"
cd "$ROOT/java"

if command -v mvn &>/dev/null; then
    mvn package -q -DskipTests
    echo "✓ Java built with Maven → target/agentai.jar"
elif command -v gradle &>/dev/null; then
    gradle jar -q
    echo "✓ Java built with Gradle"
else
    # Fallback: plain javac + jar (downloads org.json manually)
    mkdir -p out
    echo "Downloading org.json..."
    curl -sSL "https://search.maven.org/remotecontent?filepath=org/json/json/20231013/json-20231013.jar" \
        -o out/json.jar 2>/dev/null || \
    curl -sSL "https://repo1.maven.org/maven2/org/json/json/20231013/json-20231013.jar" \
        -o out/json.jar

    find src -name "*.java" > /tmp/sources.txt
    javac -cp "out/json.jar" -d out @/tmp/sources.txt
    jar cfm out/agentai.jar src/main/resources/MANIFEST.MF -C out ai || \
    jar cf  out/agentai.jar -C out ai
    echo "✓ Java built with javac → java/out/agentai.jar"
fi

# ── 3. C++ ────────────────────────────────────────────────────────────────
echo ""
echo "── C++ build ────────────────────────────────────────────"
cd "$ROOT/cpp"
cmake -B build -DCMAKE_BUILD_TYPE=Release -Wno-dev -DCMAKE_SUPPRESS_DEVELOPER_WARNINGS=ON 2>/dev/null || \
cmake -B build -DCMAKE_BUILD_TYPE=Release 2>/dev/null
cmake --build build --parallel
echo "✓ C++ built → cpp/build/agentai_os"

echo ""
echo "=== Build complete! ==="
echo ""
echo "Next steps:"
echo "  1. Edit config/config.yaml — add your API keys"
echo "  2. Run: ./scripts/run.sh"
echo "  3. Or:  ./scripts/run.sh 'open example.com and get the title'"

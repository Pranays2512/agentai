# AgentAI — Agentic Browser/OS AI

A modular autonomous agent built across three languages, each doing what it does best.

```
┌─────────────────────────────────────────────┐
│  Java Orchestrator (core coordination)       │
│  ┌──────────────┐  ┌──────────────────────┐  │
│  │ Task Planner │  │ Memory + State Mgr   │  │
│  └──────┬───────┘  └──────────────────────┘  │
│         │ gRPC / socket IPC                   │
│  ┌──────▼───────┐  ┌──────────────────────┐  │
│  │ Python LLM   │  │ C++ OS Executor      │  │
│  │ (AI/routing) │  │ (browser/OS control) │  │
│  └──────────────┘  └──────────────────────┘  │
└─────────────────────────────────────────────┘
```

## Language Roles

| Layer | Language | Responsibility |
|-------|----------|----------------|
| Orchestration | **Java** | Task coordination, memory, IPC, state machine |
| AI / LLM | **Python** | Model routing (Claude, GPT, Gemini, Ollama), perception, NLP |
| OS Automation | **C++** | Browser control, keyboard/mouse, accessibility tree |

## Structure

```
agentai/
├── java/                        # Orchestrator
│   └── src/main/java/ai/agent/
│       ├── core/
│       │   ├── Orchestrator.java
│       │   ├── TaskPlanner.java
│       │   ├── ActionRouter.java
│       │   └── Agent.java
│       ├── memory/
│       │   ├── MemoryStore.java
│       │   └── ShortTermMemory.java
│       └── ipc/
│           ├── PythonBridge.java
│           └── CppBridge.java
├── python/                      # LLM + AI modules
│   ├── llm/
│   │   ├── router.py            # model routing logic
│   │   ├── claude_client.py     # Anthropic API
│   │   ├── openai_client.py     # OpenAI API
│   │   ├── gemini_client.py     # Google Gemini API
│   │   └── ollama_client.py     # local Ollama models
│   ├── perception/
│   │   ├── dom_parser.py        # DOM/accessibility tree
│   │   └── screen_capture.py   # screenshot + OCR
│   ├── memory/
│   │   └── vector_store.py      # local vector memory
│   └── server.py                # IPC server (listens for Java)
├── cpp/                         # OS automation
│   ├── src/
│   │   ├── main.cpp
│   │   ├── browser_control.cpp  # Playwright C++ / CDP
│   │   ├── os_automation.cpp    # keyboard, mouse, windows
│   │   └── ipc_server.cpp       # socket IPC server
│   ├── include/
│   │   ├── browser_control.h
│   │   ├── os_automation.h
│   │   └── ipc_server.h
│   └── CMakeLists.txt
├── config/
│   └── config.yaml              # API keys, model prefs, routing rules
└── scripts/
    ├── build.sh                 # build all (Java + C++ + Python deps)
    └── run.sh                   # launch full agent
```

## Quick Start

### 1. Configure
```bash
cp config/config.yaml.example config/config.yaml
# Edit config.yaml — add your API keys
```

### 2. Build
```bash
chmod +x scripts/build.sh
./scripts/build.sh
```

### 3. Run
```bash
./scripts/run.sh
# or single task:
./scripts/run.sh "search for AI news on Wikipedia"
```

## Requirements

- **Java 17+** (orchestrator)
- **Python 3.10+** with: `anthropic`, `openai`, `google-generativeai`, `playwright`, `numpy`, `sentence-transformers`
- **C++17** compiler (g++ / clang++ / MSVC) + CMake 3.20+
- **Ollama** (optional, for local models): https://ollama.ai

## Model Routing

The Python LLM router automatically selects the best model:

| Task type | Default model |
|-----------|--------------|
| Simple chat / clarification | Ollama (local, private) |
| Complex reasoning / planning | Claude claude-sonnet-4-6 |
| Code generation | GPT-4o or Claude |
| Web search synthesis | Gemini 1.5 Pro |
| Sensitive / private data | Ollama only (never cloud) |

Override in `config.yaml` or at runtime:
```
> /model claude    # force Claude for this session
> /model local     # force Ollama
> /model auto      # back to smart routing
```

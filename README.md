# VOID AI — Independent Desktop Artificial Intelligence Assistant
**Part 1 & 2 of 10: Complete Foundation, Core Intelligence Engine, and Independent Personal Memory**

---

## 1. Project Overview

**VOID AI** is a genuine, native Python desktop artificial intelligence assistant designed for long-term independence. VOID is engineered with its own local database infrastructure, application logic, background job orchestrator, isolated personal memory, and general knowledge repositories. External AI providers (Google Gemini, OpenAI, and local/remote OpenAI-compatible endpoints) operate as modular intelligence services rather than the architectural owner of VOID.

### Core Tenets
- **100% Native Python Architecture:** Built with Python 3.11+, PySide6 (Qt 6), and local SQLite with Write-Ahead Logging (WAL).
- **VOID Personal Memory Engine (Part 2):** Truly independent, offline personal recall with automated detection, categorization, deduplication, versioning audit trail, and multi-factor relevance ranking.
- **Dual-Memory Architectural Boundary:** Strict separation between Personal Memory (User System A) and General Knowledge (Knowledge System B).
- **Provider Agnostic:** Modular provider abstraction with unified request/response contracts and non-duplicating automatic fallbacks. Changing providers never deletes or disconnects personal memory.
- **Credential Protection:** In-memory secret isolation, zero hardcoded keys, and automatic token scrubbing across logs and error streams.
- **Non-Blocking Multithreading:** Thread-safe Qt worker threads and a prioritized background task pool prevent UI freezing during model inference, memory extraction, or database operations.
- **Hardware Optimized:** Engineered to run smoothly on standard development hardware (~8 GB RAM, 8 logical CPUs, integrated graphics) without requiring a dedicated GPU.

---

## 2. Architecture & Subsystems

```
VOID_AI/
├── main.py                        # Desktop application entry point & CLI orchestrator
├── requirements.txt               # Verified Python dependencies
├── .env.example                   # Secure configuration template
├── .gitignore                     # Version control exclusions (databases, keys, logs)
├── README.md                      # Complete architectural and operational manual
│
├── void_ai/                       # Primary Python application package
│   ├── __init__.py                # Package metadata (v0.2.0)
│   │
│   ├── config/                    # Configuration management
│   │   ├── environment.py         # .env file discovery & loader
│   │   └── settings.py            # Pydantic-validated settings & persistence (data/config.json)
│   │
│   ├── security/                  # Security & access boundaries
│   │   ├── permissions.py         # Subsystem permission manager & RBAC checks
│   │   ├── secrets.py             # In-memory secret scrubbing & key masking
│   │   └── validation.py          # Input validation, sanitization & guardrails
│   │
│   ├── database/                  # Persistent storage engine
│   │   ├── connection.py          # Thread-safe SQLite connection manager with WAL mode
│   │   ├── initialization.py      # Database startup, integrity verification & health checks
│   │   ├── migrations.py          # Schema versioning & migrations engine (v1 & v2)
│   │   ├── models.py              # Domain entity models (dataclasses)
│   │   └── repositories.py        # Repository pattern accessors
│   │
│   ├── diagnostics/               # Logging and health diagnostics
│   │   ├── health.py              # Live health checker for DB, providers, memory & storage
│   │   └── logging_config.py      # Structured rotating file logger with secret redaction
│   │
│   ├── conversations/             # Conversation lifecycle management
│   │   ├── history.py             # Context window trimming, token budgeting & formatting
│   │   ├── manager.py             # Conversation session coordinator
│   │   └── storage.py             # High-level message and conversation persistence
│   │
│   ├── memory/                    # VOID PERSONAL MEMORY ENGINE (System A)
│   │   ├── __init__.py            # Package exports
│   │   ├── interfaces.py          # IPersonalMemoryService interface
│   │   ├── memory_models.py       # PersonalMemoryItem, MemoryCategory, Importance, Stats
│   │   ├── memory_policy.py       # MemoryPolicy configuration & persistence (data/memory_policy.json)
│   │   ├── memory_classifier.py   # Category, intent, and sensitive credential detection
│   │   ├── memory_extractor.py    # Structured candidate extraction with project exception handling
│   │   ├── memory_deduplicator.py # Duplicate action classifier (Exact, Addition, Correction, Scoped)
│   │   ├── memory_repository.py   # SQLite repository for records, version history, and metrics
│   │   ├── memory_ranker.py       # Multi-factor relevance scoring (lexical + importance + recency)
│   │   ├── memory_retriever.py    # Prompt context formatting & user-scoped recall
│   │   ├── memory_exporter.py     # JSON and CSV export services
│   │   ├── memory_backup.py       # Checksum-validated backup and safe restoration
│   │   ├── memory_manager.py      # Primary facade orchestrating all memory operations
│   │   └── personal_memory.py     # Backward-compatible service adapter
│   │
│   ├── knowledge/                 # Memory System B: VOID General Knowledge (Part 3)
│   │   ├── interfaces.py          # IKnowledgeBaseService interface
│   │   └── knowledge_base.py      # Reusable domain knowledge repository (IDs: gk_*)
│   │
│   ├── background/                # Background execution engine
│   │   ├── job_queue.py           # Job status tracking & cancellation events
│   │   └── task_manager.py        # Multi-worker ThreadPoolExecutor with retries
│   │
│   ├── providers/                 # Intelligence provider integrations
│   │   ├── base.py                # BaseAIProvider, unified AIRequest/AIResponse & error taxonomy
│   │   ├── gemini.py              # Google Gemini REST & SSE streaming integration
│   │   ├── openai.py              # OpenAI API chat completions & SSE streaming
│   │   ├── openai_compatible.py   # Generic endpoint (Ollama, vLLM, LocalAI, Groq)
│   │   └── provider_manager.py    # Provider registry, live ping tests & failover execution
│   │
│   ├── core/                      # Central intelligence coordination
│   │   ├── context_manager.py     # System prompt insertion, multi-turn & memory context fusion
│   │   ├── engine.py              # VoidEngine central controller with pre-prompt recall & async extraction
│   │   ├── request_manager.py     # Request lifecycle, cancellation tokens & retry backoff
│   │   └── response_manager.py    # Stream chunk aggregation & token accounting
│   │
│   └── ui/                        # Native PySide6 Desktop Interface
│       ├── chat_view.py           # Multi-threaded chat panel, conversation sidebar, streaming
│       ├── memory_view.py         # Complete Personal Memory Dashboard & Control Center
│       ├── memory_dialogs.py      # Add/Edit Memory and Version Audit History dialogs
│       ├── main_window.py         # Main QMainWindow with tabs & status bar
│       ├── settings_view.py       # Provider selector, credentials manager & live test panel
│       ├── status_view.py         # Live diagnostic dashboard & database backup trigger
│       └── styles.py              # Modern dark theme QSS stylesheet
│
├── tests/                         # Automated pytest suite (42 tests)
│   ├── test_background.py         # Background task execution, cancellation, and error isolation
│   ├── test_configuration.py      # Settings defaults, validation, and persistence
│   ├── test_conversations.py      # Conversation CRUD, search, pagination, and message order
│   ├── test_database.py           # SQLite initialization, migrations, WAL, and live backup
│   ├── test_personal_memory.py    # 18 test cases + 4-turn scenario for Personal Memory Engine
│   ├── test_providers.py          # Provider interfaces, key masking, error taxonomy, and fallback
│   ├── test_security.py           # Token redaction, input validation, and dual-memory boundaries
│   └── test_startup.py            # Imports, structured logging, health checks, and offscreen UI
│
├── data/                          # Persistent SQLite database & backups (.gitkeep)
│   ├── void_ai.db                 # Primary SQLite database (WAL mode)
│   ├── memory_policy.json         # Memory Engine Policy
│   └── backups/                   # Live database & memory snapshots
│
└── logs/                          # Rotating log files (.gitkeep)
    └── void_ai.log                # Primary log file (5 MB rotation, 5 backups)
```

---

## 3. Installation Guide

### Prerequisites
- Python 3.11 or newer.
- Windows 11, Linux, or macOS.

### Step-by-Step Setup
1. Clone or navigate to the repository directory:
   ```bash
   cd /path/to/VOID_AI
   ```

2. Create and activate a Python virtual environment:
   - **Windows:**
     ```cmd
     python -m venv .venv
     .venv\Scripts\activate
     ```
   - **Linux / macOS:**
     ```bash
     python3 -m venv .venv
     source .venv/bin/activate
     ```

3. Install requirements:
   ```bash
   pip install -r requirements.txt
   ```

---

## 4. Launching VOID AI

### Windows 11 Launch Command
```cmd
python main.py
```

### Linux / macOS Launch Command
```bash
python3 main.py
```

### Self-Check / Headless Verification Command
```bash
python3 main.py --test-startup
```

---

## 5. Personal Memory Testing & Demonstration

### The Exact 4-Turn Scenario
1. **Turn 1 (Stable General Preference):**
   - User says: `"My preferred programming language for desktop applications is Python."`
   - **Result:** Detected as `USER_PREFERENCES`, saved into `personal_memory_records`.
2. **Turn 2 (Recall Demonstration):**
   - User asks: `"Help me build a desktop application."`
   - **Result:** Retrieved Python preference, formatted as `[VOID PERSONAL MEMORY CONTEXT]` and injected into the prompt.
3. **Turn 3 (Project-Specific Exception):**
   - User says: `"Actually, I want to use another programming language for this particular project."`
   - **Result:** Detected as `PROJECT_DECISIONS` scoped to the current project. General preference for Python is **NOT** overwritten!
4. **Turn 4 (Recall Preference Verification):**
   - User asks: `"Which programming language do I usually prefer?"`
   - **Result:** Retrieves the original general preference (`Python`).

### Running the Demonstration
```bash
python -c "
from void_ai.memory.memory_manager import get_memory_manager
from void_ai.memory.memory_models import MemoryCategory

mgr = get_memory_manager()
mgr.process_message('conv_1', 'user', 'My preferred programming language for desktop applications is Python.')
recalled = mgr.retrieve_relevant_memories('user', 'Help me build a desktop application.')
print('Recalled:', [(m.title, m.content) for m in recalled])
"
```

---

## 6. Running the Automated Test Suite

Run the full pytest suite (42 tests covering Parts 1 & 2):
```bash
pytest tests -v
```
All 42 tests pass with 100% offline execution.

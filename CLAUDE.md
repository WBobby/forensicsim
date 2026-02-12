# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Forensics.im is a forensic analysis tool that parses LevelDB databases from Microsoft Teams (Electron-based). It includes a standalone parser executable and an Autopsy plugin for digital forensic investigations.

## Build & Development Commands

### Build executable
```bash
pyinstaller "main.spec"
```

### Install with dev dependencies
```bash
pip install -e ".[dev]"
```

### Lint (check only)
```bash
tox -e lint
```

### Format (auto-fix)
```bash
tox -e format
```

### Pre-commit hooks
```bash
tox -e pre-commit
```

### Clean build artifacts
```bash
tox -e clean
```

### Direct tool commands
```bash
# Type checking (strict mode enabled)
python -m mypy src/forensicsim/backend.py

# Linting
python -m ruff check src tests

# Formatting
python -m ruff format src
```

## Architecture

### Core Modules (`src/forensicsim/`)

- **backend.py** - Low-level LevelDB parsing using ccl_chromium_reader. Functions: `parse_db()`, `parse_localstorage()`, `parse_sessionstorage()`, `write_results_to_json()`

- **parser.py** - High-level record transformation with dataclass models (`Message`, `Contact`, `Meeting`). Main entry point: `process_db()`. Handles Teams v1 and v2 schema differences automatically via `identify_teams_version()`

### Tools (`tools/`)

- **main.py** - Click-based CLI entry point, compiled to `ms_teams_parser.exe`
- **Forensicsim_Parser.py** - Autopsy plugin (Jython). Creates blackboard artifacts for messages, contacts, calls, meetings, and reactions

### Data Flow

1. `main.py` CLI receives paths to `.leveldb` folder and optional `.blob` folder
2. `backend.parse_db()` extracts raw IndexedDB records via ccl_chromium
3. `parser.parse_records()` transforms records by store type (replychains, conversations, people, buddylist)
4. Output written as JSON or passed to Autopsy blackboard

## Teams Version Support

The parser auto-detects schema versions:
- **Teams v1** (1.4.x): Uses `messages` object, `cachedDeduplicationKey`, `createdTime`
- **Teams v2** (2.0+): Uses `messageMap` object, `dedupeKey`, `clientArrivalTime`

## Code Quality Requirements

- **Type hints required**: mypy strict mode with `disallow_untyped_defs = true`
- **Ruff**: Formatter + linter with preview mode, targeting Python 3.9
- **Excluded from checks**: `tools/Forensicsim_Parser.py` (Jython compatibility)

## Testing

No unit test framework. Integration testing uses sample databases in `forensicsim-data/`:
```bash
.\dist\ms_teams_parser.exe -f ".\forensicsim-data\john_doe_v_1_4_00_11161\IndexedDB\https_teams.microsoft.com_0.indexeddb.leveldb" -o "output.json"
```

## Important Patterns

- **Encoding**: ISO-8859-1 for LevelDB entries, UTF-8 for JSON output
- **HTML parsing**: BeautifulSoup for stripping HTML from message content
- **Deduplication**: Set-based by MRI for contacts
- **Nested JSON**: Some fields contain JSON strings that need double-parsing via `decode_dict()`
- **Windows only**: Platform-specific paths and Autopsy integration

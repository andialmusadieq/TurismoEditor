# Turismo Editor (`0.1.0-alpha`)

[![CI](https://github.com/andialmusadieq/TurismoEditor/actions/workflows/ci.yml/badge.svg)](https://github.com/andialmusadieq/TurismoEditor/actions/workflows/ci.yml)
[![Latest Release](https://img.shields.io/github/v/release/andialmusadieq/TurismoEditor?label=release)](https://github.com/andialmusadieq/TurismoEditor/releases)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)](pyproject.toml)
[![MIT License](https://img.shields.io/github/license/andialmusadieq/TurismoEditor)](LICENSE)

Desktop save game editor and PS1 memory card tool for **Gran Turismo 1 & 2**, built with Python and PySide6.

**Download:** Grab the latest standalone Windows executable from [GitHub Releases](https://github.com/andialmusadieq/TurismoEditor/releases).

## Screenshots

| GT2 Garage (Dark) | GT2 Overview & Career (Light) |
| --- | --- |
| ![GT2 Garage Editor in Dark theme](docs/screenshots/gt2-garage-dark.png) | ![GT2 Overview and Career Dashboard in Light theme](docs/screenshots/gt2-overview-light.png) |

| GT2 Events & Arcade (Dark) | PS1 Memory Card Browser (GT1 + GT2) |
| --- | --- |
| ![GT2 Events and Arcade Editor in Dark theme](docs/screenshots/gt2-events-dark.png) | ![PS1 Memory Card Browser showing GT2 and GT1 saves side by side](docs/screenshots/memory-card-dark.png) |

## Features

- **Gran Turismo 2 (US / EU / JP):**
  - Career stats, credits, day, player name, Global/Arcade/2P settings, and automatic IEEE CRC-32 recalculation.
  - 100-slot garage editor with decoded drivetrain & weight (`+0x94–0x95`: `FR`/`FF`/`4WD`/`MR`/`RR`, `kg`, `kg/HP` PWR), search/filter/sort, multi-select batch actions, 49 Tune Shop flags in 8 categories, and an `Equipped & Adv.` tab (27 equipped part IDs, LSD, spring frequency, dampers, turbo boost hex, sound, aspiration).
  - 1,263 verified car name mappings across bundled US/EU/JP profiles plus inheritance support for custom/mod profiles (`GT2+`, `GT2 A-Spec`).
  - External SQLite car stockyard, `.gt2car`/`.json` car import/export, Guided Hybrid Studio, and side-by-side save compare & car transfer.
  - Virtual table editors for 248 GT Mode events and 21 Arcade tracks, 60 license tests, and a read-only Machine Test leaderboard viewer that preserves raw counts above 999 unless edited or reset.
- **Gran Turismo 1 (US / EU / JP):**
  - Career/economy editing (JP ×100 Yen aware + 9.99M shortcut), 32-bit EDC recalculation, 100-slot garage (paired prices, 21 part IDs, gear ratios, suspension/aero/brakes/dampers), wash actions, CSV export, and B/A/IA licenses.
- **PS1 Memory Card Toolkit:**
  - Supports `.mcr`, `.mcd`, `.srm`, `.mc`, `.gme`, `.mcs`, `.sc`, and `.psv` (read/edit only; PS3 cryptographic re-signing is not supported).
  - Linked-list block chain scanning (`0x51 -> 0x52 -> 0x53`), 15-block allocation map, animated Shift-JIS icon browser, format conversion, blank card creation, card-to-card copy, delete, and `.mcs` export.
- **Safety & Desktop UX:**
  - Preserves unknown, reserved, and padding bytes on round-trip.
  - Atomic writes, `.bak` backup, timestamped snapshots (`.turismo_backups/`) with baseline retention and pruning, external file modification check (`mtime_ns`, `size`, `sha256`), undo/redo history, diff preview, and Save Doctor (GT1 & GT2).
  - Rotating log file (`logs/turismo_editor.log`), emulator memcard folder detection (DuckStation, RetroArch, ePSXe, Mednafen), command palette (`Ctrl+K`), Dark/Light theme (`Ctrl+T`), and English/Indonesian UI toggle.
  - Portable mode: place an empty `portable.flag` beside `TurismoEditor.exe` to store `settings.json`, `stockyard.db`, logs, and custom profiles in a local `data/` folder.

## Layout

```text
src/turismo_editor/
  containers/   # PS1 memory card and single-save container I/O
  games/gt1/    # GT1 models, EDC-32, diff, Save Doctor, handler
  games/gt2/    # GT2 models, CRC-32, encoding, hybrid logic, profiles, handler
  core/         # Backups, settings, stockyard, undo, logging, i18n, disc/CSV extractor
  ui/           # PySide6 widgets, tabs, dialogs, and themes
```

## Run from Source

Requires Python 3.10+.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
pytest
turismo-editor
```

## Build Windows Executable

```powershell
.\.venv\Scripts\python.exe -m pip install -e ".[dev,build]"
powershell -ExecutionPolicy Bypass -File .\build_exe.ps1
```

Outputs `dist\TurismoEditor.exe` (~26 MB, standalone one-file build with `PerMonitorV2` HiDPI manifest and multi-size icon) and `dist\TurismoEditor.exe.sha256`. Unused Qt addons, `opengl32sw.dll`, OpenSSL, and unused compression extensions are excluded in `turismo_editor.spec`.

## Notes

- Runs 100% offline: no telemetry, cookies, accounts, or network requests.
- Always keep a backup of your original save files before editing.
- Independent fan project, not affiliated with Sony Interactive Entertainment or Polyphony Digital. No ROMs, BIOS files, or game assets are included.
- Licensed under the [MIT License](LICENSE). Packaged builds bundle PySide6/Qt (LGPLv3).

<p align="center">
  <img src="assets/logo.png" alt="UIT University Logo" width="110" />
</p>

<h1 align="center">Smart University Timetable Generator</h1>

**Course:** CSE-301 — Software Construction and Development (Fall 2026)  
**Lab:** Lab #12 — Smart University Timetable Generator  
**Student Name:** M.Anas  
**Student ID:** 24SP-019-SE  
**Date:** December 28, 2026  

A desktop Python (**Tkinter + SQLite**) application that automatically generates conflict-free weekly university timetables, enforces hard scheduling constraints on every edit, exports readable **CSV** and **PDF** schedules, and integrates a **Google Gemini Free API**–powered **AI Timetable Assistant** guarded by deterministic validation.

---

## Features (FR-01 to FR-10)

- **Manage Courses (FR-01):** Add, update, view, and delete courses with code, title, weekly sessions, session duration (supports multi-hour labs), instructor, student section, and lab requirement.
- **Manage Instructors (FR-02):** Register faculty with an interactive **Day × Time Slot availability matrix** and view assigned courses.
- **Manage Classrooms (FR-03):** Manage lecture rooms and laboratories with capacity and room type.
- **Configurable Slots & Sections (FR-04):** Configure working days (Mon–Sun), custom time slots (overlap-checked), and student sections with sizes.
- **Automatic Generation (FR-05):** Constraint-based generator (`TimetableScheduler`) using **MRV backtracking** to schedule lectures and contiguous 2-slot laboratories with balanced daily distribution.
- **Interactive Weekly View (FR-06):** Color-coded Tkinter weekly grid (`Lecture` blue, `Lab` teal, `Conflict` red) filterable by **All**, **Section**, **Instructor**, or **Room**.
- **Validated Manual Editing (FR-07):** Click any scheduled class card to change its day, start slot, classroom, or instructor with **Dry-Run Validate** before applying.
- **Strict Conflict Detection (FR-08):** Detects instructor, room, and section overlaps (including **partial overlaps** between 2-hour labs and 1-hour lectures), instructor unavailability, insufficient room capacity, and lecture/lab room mismatches. Invalid timetables can never be marked `APPROVED`.
- **SQLite Persistence & Exports (FR-09):** Automatically saves data, schedules, and AI audit history in `data/timetable.db`; supports JSON snapshot loading/saving and exports to **CSV** and formatted **landscape PDF**.
- **AI Timetable Assistant (FR-10):** Uses the **Google Gemini Free API** (`gemini-2.5-flash`) to translate natural-language edit requests into structured JSON proposals. Every proposal is validated by Python and requires explicit user confirmation before being applied.

---

## Project Structure

```text
Smart-Timetable-Generator/
├── README.md
├── requirements.txt
├── .env.example
├── .gitignore
├── src/
│   ├── __init__.py
│   ├── main.py              # Entry point (Tkinter GUI & --demo CLI mode)
│   ├── gui.py               # 7-tab Tkinter desktop interface
│   ├── course.py            # Course domain model
│   ├── instructor.py        # Instructor model & continuous availability checks
│   ├── classroom.py         # Classroom model (capacity & room type checks)
│   ├── timeslot.py          # TimeSlot, StudentSection & interval overlap math
│   ├── timetable.py         # Timetable, TimetableEntry, Conflict & validator
│   ├── scheduler.py         # MRV backtracking timetable generator
│   ├── storage.py           # SQLite DB repository, JSON I/O, CSV & PDF exporters
│   └── ai_assistant.py      # Google Gemini API client & validation gate
├── tests/
│   ├── __init__.py
│   ├── test_scheduler.py    # Generator, availability, multi-slot lab & failure tests
│   ├── test_timetable.py    # Conflicts, manual edits, approval guard, DB & exports
│   └── test_ai_assistant.py # AI JSON parsing, blocked conflict & hallucination tests
├── docs/
│   ├── requirements.md      # Full requirements analysis & constraints
│   ├── design.md            # Class design, SQLite schema, algorithm & AI design
│   ├── usecase.png          # UML Use Case diagram
│   ├── class_diagram.png    # UML Class diagram
│   └── flowchart.png        # Application workflow flowchart
└── data/
    └── sample_data.json     # 8 courses (2 labs), 4 instructors, 4 rooms, 2 sections, conflict demo
```

---

## Design Deliverables

Prepared prior to implementation inside [`docs/`](docs/):
- [`docs/requirements.md`](docs/requirements.md) — Actors, functional requirements (FR-01–FR-10), assumptions, constraints, and dataset compliance.
- [`docs/design.md`](docs/design.md) — Architecture, class design, SQLite/JSON data design, MRV scheduling algorithm, and AI safety boundary.
- [`docs/usecase.png`](docs/usecase.png) — UML Use Case Diagram.
- [`docs/class_diagram.png`](docs/class_diagram.png) — UML Class Diagram.
- [`docs/flowchart.png`](docs/flowchart.png) — Application Flowchart (generation, conflict checking, manual editing, and AI assistant flow).

---

## Setup Instructions

1. **Ensure Python 3.10+ with Tkinter is installed.**
   ```bash
   python3 --version
   python3 -c "import tkinter; print('Tkinter OK')"
   ```
   *(On Ubuntu/Debian if Tkinter is missing: `sudo apt-get install python3-tk`.)*

2. **Install runtime dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
   *(Only `reportlab` for PDF export and `python-dotenv` for loading `.env` are required; SQLite, Tkinter, CSV, JSON, HTTP client, and `unittest` use Python's standard library.)*

3. **Configure the Google Gemini Free API (for the AI Assistant tab):**
   - Get a free API key from [Google AI Studio](https://aistudio.google.com/apikey).
   - Copy `.env.example` to `.env` and add your key:
     ```bash
     cp .env.example .env
     ```
     ```env
     GEMINI_API_KEY=your_actual_gemini_api_key
     GEMINI_MODEL=gemini-2.5-flash
     ```
   - Alternatively, enter the key directly inside the **AI Assistant** tab (masked session field). `.env` is listed in `.gitignore` and never committed.

---

## Execution Instructions

### Launch the Desktop GUI
```bash
python3 -m src.main
# or
python3 src/main.py
```

### Run Headless CLI Demonstration (Generation + Conflict Demo + CSV/PDF Export)
```bash
python3 -m src.main --demo
```

### Run Unit Tests (`unittest`)
```bash
python3 -m unittest discover -s tests -v
```
All **17 unit tests** verify valid generation, instructor/room/section overlap detection, partial overlaps, invalid manual edits, room capacity/type rejection, approval guards, SQLite persistence, CSV/PDF export, and the AI validation gate.

### Build Standalone Executable (`.exe` on Windows / Binary on Linux)
- **Windows (one-click):** Double-click [`build_exe.bat`](build_exe.bat) or run:
  ```bat
  pip install -r requirements.txt pyinstaller
  pyinstaller --clean --noconfirm SmartTimetableGenerator.spec
  ```
  This outputs **`dist\SmartTimetableGenerator.exe`** with the UIT University logo embedded as both the app icon and header/PDF logo.
- **GitHub Actions (automatic Windows `.exe`):** Pushing to `main` triggers [`.github/workflows/build-windows-exe.yml`](.github/workflows/build-windows-exe.yml), which runs all tests and uploads **`SmartTimetableGenerator.exe`** as a downloadable build artifact.
- **Linux:** Run `pyinstaller --clean --noconfirm SmartTimetableGenerator.spec` to produce `dist/SmartTimetableGenerator`.

---

## AI-Assisted Feature Notes & Critical Evaluation

- **Feature:** **AI Timetable Assistant** (`src/ai_assistant.py`)
- **API / Model Used:** Google Gemini Free API (`https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent`) via Python stdlib `urllib.request`, configured with `temperature: 0.1` and `responseMimeType: "application/json"`.
- **Prompt Strategy:** Sends the live timetable entries, configured days, time slots, classrooms (with capacities & types), courses (with lab flag & duration), and instructor availabilities, instructing Gemini to return a single JSON edit proposal (`action`, `entry_id`, `new_day`, `new_slot_id`, `new_room_number`, `new_instructor_id`, `reasoning`, `ambiguity_note`).
- **What AI Does vs. What the Application Enforces:**
  - **AI (Gemini):** Interprets natural-language intent (e.g., *"Move SCD-6A-1 to Tuesday morning"*) and proposes a structured JSON change.
  - **Application (Python):** Validates JSON schema, checks that all referenced IDs exist, expands multi-slot durations accurately, runs `Timetable.validate_edit()` against **all 6 hard constraints**, displays a Before → After diff, keeps **Confirm & Apply** disabled whenever conflicts exist, logs every proposal/decision to `ai_audit_log` in SQLite, and never silently overwrites the approved schedule.
- **Critical Evaluation:** LLMs can occasionally hallucinate slot IDs (e.g., `S99`), pick a room without checking section size, or miss partial overlaps with 2-hour labs. Treating AI strictly as an untrusted proposal generator guarantees correctness regardless of model errors.

---

## Demonstration Walkthrough

1. **Generate Timetable:** Open the **Weekly Timetable** tab — an initial conflict-free schedule of 14 sessions (including two 2-hour labs) is generated automatically. Click **Generate Timetable** at any time after editing courses, rooms, or instructor availability.
2. **Edit & Validate Manually:** Click any blue lecture or teal lab card to open the Edit Dialog. Try moving a class onto an already-occupied slot or into a room with insufficient capacity → click **Validate Proposed Edit** or **Apply Edit** to see the exact constraint violation rejected while the original schedule remains intact.
3. **Conflict Detection Demo (FR-08):** Click **Load Conflict Demo** to load intentional conflicts. Red badges highlight affected cards, the top header switches to `CONFLICTS: 8 (UNAPPROVED)`, and the **Validation & Conflicts** tab reports `ROOM_CONFLICT`, `SECTION_CONFLICT`, `INSTRUCTOR_CONFLICT`, `ROOM_CAPACITY`, `ROOM_TYPE_MISMATCH`, and `INSTRUCTOR_UNAVAILABLE`.
4. **Save & Export (FR-09):** Click **Save DB** to persist to `data/timetable.db`, **Export CSV** for spreadsheet output, or **Export PDF** for a landscape printable grid (highlighting any conflicts if present).
5. **AI Timetable Assistant (FR-10):** Open the **AI Assistant** tab, ensure `GEMINI_API_KEY` is configured, type a natural-language request (or click an example chip), review the validated Before → After diff and reasoning, then click **Confirm & Apply Valid Proposal** (or observe **BLOCKED** if Gemini suggests a conflicting move).

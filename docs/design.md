# Software Design Document — Smart University Timetable Generator

**Course:** CSE-301 — Software Construction and Development (Fall 2026)  
**Lab:** Lab #12  
**Student Name:** M.Anas  
**Student ID:** 24SP-019-SE  
**Date:** December 28, 2026  

---

## 1. Architecture Overview

The application follows a **layered, decoupled architecture** so that core scheduling and validation logic has zero dependency on the Tkinter UI, SQLite, or the Gemini API:

1. **Domain Layer (`src/course.py`, `src/instructor.py`, `src/classroom.py`, `src/timeslot.py`, `src/timetable.py`)**  
   Pure Python dataclasses with explicit validation rules, interval overlap math, and conflict detection.
2. **Scheduling Engine (`src/scheduler.py`)**  
   Constraint-satisfaction generator using backtracking with **Minimum Remaining Values (MRV)** ordering and deterministic domain sorting (preferring lecture rooms for lectures, balanced daily spread, and minimal gaps).
3. **Persistence & Export Layer (`src/storage.py`)**  
   SQLite repository (`data/timetable.db`) with normalized tables, JSON import/export (`data/sample_data.json`), CSV exporter (`csv` stdlib), and formatted PDF timetable exporter (`reportlab`).
4. **AI Integration Layer (`src/ai_assistant.py`)**  
   Google Gemini Free API client using Python's stdlib `urllib.request` against the `generativelanguage.googleapis.com` REST endpoint. Extracts a structured JSON edit proposal and **always passes it through `Timetable.validate_edit()`** before returning a reviewable `AIProposal` to the user.
5. **Presentation Layer (`src/gui.py`, `src/main.py`)**  
   Desktop Tkinter GUI organized into clear tabs with live grid filtering, click-to-edit dialogs, conflict highlighting, one-click conflict-demo loader, export controls, and an interactive AI Timetable Assistant panel.

### Design Diagrams

- **Use Case Diagram:** ![Use Case Diagram](usecase.png)
- **Class Diagram:** ![Class Diagram](class_diagram.png)
- **Application Flowchart:** ![Application Flowchart](flowchart.png)

---

## 2. Class Design

| Class / Module | Responsibility | Key Attributes | Key Operations |
| :--- | :--- | :--- | :--- |
| `Course` (`src/course.py`) | Represents a schedulable course offering | `course_code`, `title`, `weekly_sessions`, `instructor_id`, `section_id`, `requires_lab`, `duration_slots` | `validate()`, `to_dict()`, `from_dict()` |
| `Instructor` (`src/instructor.py`) | Represents an instructor and availability | `instructor_id`, `name`, `department`, `available_slots` (`dict[day, list[slot_id]]` or slot interval pairs) | `is_available(day, start, end)`, `validate()`, `to_dict()` |
| `Classroom` (`src/classroom.py`) | Represents a lecture room or lab | `room_number`, `capacity`, `room_type` (`"lecture"` / `"lab"`) | `can_host(section_size, requires_lab)`, `validate()`, `to_dict()` |
| `StudentSection` (`src/timeslot.py`) | Represents a student cohort | `section_id`, `name`, `student_count` | `validate()`, `to_dict()` |
| `TimeSlot` (`src/timeslot.py`) | Discrete time interval with overlap logic | `slot_id`, `start_time`, `end_time`, `start_minutes`, `end_minutes` | `overlaps(other)`, `label`, `to_dict()` |
| `TimetableEntry` (`src/timetable.py`) | One scheduled class session | `entry_id`, `course_code`, `session_number`, `instructor_id`, `section_id`, `room_number`, `day`, `start_minutes`, `end_minutes`, `time_label` | `overlaps_time(other)`, `to_dict()`, `from_dict()` |
| `Conflict` (`src/timetable.py`) | Structured constraint violation report | `conflict_type`, `severity`, `message`, `entry_ids` | `to_dict()`, `__str__()` |
| `Timetable` (`src/timetable.py`) | Holds schedule entries & runs all validation | `entries`, `is_approved`, `courses`, `instructors`, `classrooms`, `sections`, `days`, `slots` | `validate_all()`, `validate_entry()`, `validate_edit()`, `apply_edit()`, `mark_approved()` |
| `TimetableScheduler` (`src/scheduler.py`) | Auto-generates valid weekly schedules | `courses`, `instructors`, `classrooms`, `sections`, `days`, `slots` | `generate()`, `_find_candidates()`, `_backtrack()` |
| `DatabaseStorage` (`src/storage.py`) | SQLite CRUD & JSON snapshot persistence | `db_path` | `init_db()`, `load_dataset()`, `save_dataset()`, `load_timetable()`, `save_timetable()`, `log_ai_proposal()` |
| `TimetableExporter` (`src/storage.py`) | Readable CSV and PDF exports | — | `export_csv(timetable, path)`, `export_pdf(timetable, path, filter_label)` |
| `GeminiTimetableAssistant` (`src/ai_assistant.py`) | Natural-language edit proposal via Gemini API | `api_key`, `model` | `propose_edit(user_request, timetable)`, `_build_prompt()`, `_call_gemini()`, `_validate_proposal()` |
| `TimetableApp` (`src/gui.py`) | Tkinter desktop user interface | `root`, `storage`, `dataset`, `timetable`, `assistant` | Tab builders, edit dialog, AI review card, export handlers |

---

## 3. Data Design

### 3.1 JSON Interchange Format (`data/sample_data.json`)

```json
{
  "working_days": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
  "time_slots": [
    { "slot_id": "S1", "start_time": "09:00", "end_time": "10:00" }
  ],
  "sections": [
    { "section_id": "SE-6A", "name": "BSSE 6A", "student_count": 42 }
  ],
  "instructors": [
    {
      "instructor_id": "INS-01",
      "name": "Dr. Ayesha Khan",
      "department": "Software Engineering",
      "available_slots": { "Monday": ["S1", "S2", "S3"] }
    }
  ],
  "classrooms": [
    { "room_number": "R-101", "capacity": 50, "room_type": "lecture" }
  ],
  "courses": [
    {
      "course_code": "CSE-301",
      "title": "Software Construction & Development",
      "weekly_sessions": 2,
      "instructor_id": "INS-01",
      "section_id": "SE-6A",
      "requires_lab": false,
      "duration_slots": 1
    }
  ],
  "conflict_demo_entries": [ ... ]
}
```

### 3.2 SQLite Schema (`data/timetable.db`)

- `config(key PRIMARY KEY, value TEXT)` — stores working days JSON and active metadata (`is_approved`, `last_generated_at`).
- `time_slots(slot_id PRIMARY KEY, start_time TEXT, end_time TEXT)`
- `sections(section_id PRIMARY KEY, name TEXT, student_count INTEGER)`
- `instructors(instructor_id PRIMARY KEY, name TEXT, department TEXT, available_slots_json TEXT)`
- `classrooms(room_number PRIMARY KEY, capacity INTEGER, room_type TEXT)`
- `courses(course_code PRIMARY KEY, title TEXT, weekly_sessions INTEGER, instructor_id TEXT, section_id TEXT, requires_lab INTEGER, duration_slots INTEGER)`
- `timetable_entries(entry_id PRIMARY KEY, course_code TEXT, session_number INTEGER, instructor_id TEXT, section_id TEXT, room_number TEXT, day TEXT, start_minutes INTEGER, end_minutes INTEGER)`
- `ai_audit_log(id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT, request_text TEXT, proposed_json TEXT, is_valid INTEGER, status TEXT, notes TEXT)`

Foreign keys and strict Python validation protect referential integrity (e.g., deleting an instructor referenced by a course warns/blocks cleanly).

---

## 4. Scheduling Algorithm (`src/scheduler.py`)

1. **Expand Sessions:** Each `Course` expands into `weekly_sessions` individual session tokens (each lasting `duration_slots` consecutive slots, supporting 1-hour lectures and 2-hour labs).
2. **Precompute Valid Domains:** For each session, enumerate all `(day, start_slot_index, room)` tuples that satisfy:
   - Instructor is available for the entire continuous interval `[start, end)`.
   - Room has sufficient capacity for `section.student_count`.
   - Room type matches `course.requires_lab` (`lab` ↔ `lab`, `lecture` ↔ `lecture`).
3. **Heuristic Ordering (MRV + Soft Scoring):**
   - Pick the unassigned session with the **fewest currently valid candidates** (Minimum Remaining Values).
   - Sort candidate `(day, slot, room)` tuples to prefer spreading sessions of the same course across different days, balancing section load per day, and avoiding late slots when morning slots are free.
4. **Backtracking Search with Bound:** Try candidates recursively while checking incremental instructor/room/section overlap constraints in O(n) (or indexed by day). If a dead end occurs, backtrack cleanly.
5. **Post-Generation Verification:** Run `Timetable.validate_all()` on the generated schedule before marking `is_approved = True`.

---

## 5. AI-Assisted Feature & Safety Boundary (`src/ai_assistant.py`)

### Feature: AI Timetable Assistant
- **Service Used:** Google Gemini Free API (`gemini-3.5-flash-lite` configurable via `GEMINI_MODEL`, authenticated via `GEMINI_API_KEY` env var / `.env`).
- **Clear Separation of Responsibilities:**

| Responsibility | Handled By |
| :--- | :--- |
| Parse natural-language intent (*"Move SCD lecture to Tuesday morning"*, *"Swap room for COAL to R-103"*, *"Change OS instructor"*) | **AI (Google Gemini API)** |
| Return structured JSON proposing `entry_id`, `new_day`, `new_slot_id` (or time window), `new_room_number`, `new_instructor_id`, and brief `reasoning` | **AI (Google Gemini API)** |
| Verify JSON schema & existence of referenced entry/room/instructor/slot | **Application (Python)** |
| Validate all 6 hard scheduling constraints (instructor, room, section overlaps, availability, capacity, room type) | **Application (`Timetable.validate_edit`)** |
| Present Before → After diff + Valid / Conflict badge | **Application (Tkinter UI)** |
| Apply change and persist to SQLite | **Application — only after explicit user confirmation and zero hard conflicts** |

### Prompt Design
The system prompt instructs Gemini to act strictly as a JSON translator, listing the live timetable entries, valid working days, slot IDs/times, classrooms (with capacities/types), and instructors (with availabilities). It enforces JSON-only output (`responseMimeType: "application/json"`) with exact keys:
```json
{
  "action": "edit_entry",
  "entry_id": "CSE-301-1",
  "new_day": "Tuesday",
  "new_slot_id": "S1",
  "new_room_number": "R-101",
  "new_instructor_id": "INS-01",
  "reasoning": "Tuesday S1 (09:00-10:00) is a morning slot.",
  "ambiguity_note": ""
}
```
If the request is ambiguous or infeasible, Gemini sets `"action": "clarify"` or `"action": "cannot_fulfill"` with an explanation in `reasoning`.

### Critical Evaluation & AI Correctness Rule
Even when instructed to pick a conflict-free slot, LLMs can hallucinate slot IDs, miss partial overlaps with 2-hour labs, or overlook room capacities. Therefore:
1. The app **never** trusts Gemini's claim that a move is valid.
2. Every proposal is dry-run validated by `Timetable.validate_edit()`.
3. The **Apply Proposal** button is **disabled** whenever any hard conflict is detected (though the user can inspect the exact conflict list).
4. All AI requests, raw proposals, validation outcomes, and user decisions (`applied`, `rejected`, `blocked_conflict`) are logged in `ai_audit_log`.

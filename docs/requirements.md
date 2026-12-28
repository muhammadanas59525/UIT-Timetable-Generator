# Requirements Analysis — Smart University Timetable Generator

**Course:** CSE-301 — Software Construction and Development (Fall 2026)  
**Lab:** Lab #12 — Smart University Timetable Generator  
**Student Name:** M.Anas  
**Student ID:** 24SP-019-SE  
**Date:** December 28, 2026  

---

## 1. Purpose & Scope

Universities schedule dozens of weekly lectures and laboratory sessions across multiple courses, instructors, classrooms, and student sections. Manual scheduling frequently introduces double-bookings, availability violations, or room mismatches.

The **Smart University Timetable Generator** is a Python desktop application (Tkinter GUI) backed by SQLite persistence and a pure-Python scheduling/validation engine. It automatically generates conflict-free weekly timetables, supports interactive manual editing with strict validation, exports schedules to CSV and PDF, and integrates a **Google Gemini API-powered AI Timetable Assistant** whose proposed edits are always verified by deterministic constraint checks before being applied.

---

## 2. Actors

| Actor | Description |
| :--- | :--- |
| **Timetable Coordinator (Primary User)** | Manages courses, instructors, classrooms, student sections, and time slots; generates, inspects, edits, validates, saves, and exports timetables; reviews AI edit proposals. |
| **AI Service (Google Gemini Free API)** | External LLM service that interprets natural-language edit requests (e.g., *"Move SCD lecture to Tuesday morning"*) and returns structured JSON change proposals. It never mutates timetable state directly. |
| **File System / SQLite Database** | Persists entities, approved schedules, and audit/AI proposal logs, and stores exported CSV/PDF files. |

---

## 3. Functional Requirements

| ID | Requirement | Priority | Description & Acceptance Criteria |
| :--- | :--- | :--- | :--- |
| **FR-01** | Manage Courses | High | Add, view, update, and delete courses. Attributes: `course_code`, `title`, `weekly_sessions` (credit hours / sessions per week), `instructor_id`, `section_id`, `requires_lab`, `duration_minutes` (supports discrete 1-hour or longer sessions). |
| **FR-02** | Manage Instructors | High | Add, view, update, and delete instructors with `instructor_id`, `name`, assigned courses (derived/tracked), and available day/time slots. |
| **FR-03** | Manage Classrooms | High | Add, view, update, and delete rooms with `room_number`, `capacity`, and `room_type` (`lecture` or `lab`). |
| **FR-04** | Define Scheduling Slots & Sections | High | Configure working days (default Mon–Fri) and time slots (configurable start/end times, default 6 one-hour slots/day). Manage student sections (`section_id`, `name`, `student_count`). |
| **FR-05** | Generate Timetable | High | Automatically assign every required weekly session to a valid `(day, start_time, end_time, room)` using constraint-based backtracking search with MRV heuristic. Report any unscheduled sessions clearly if constraints are unsatisfiable. |
| **FR-06** | View Timetable | High | Display a readable weekly timetable grid filterable by **All**, **Section**, **Instructor**, or **Room**. Every cell displays course code/title, instructor, classroom, section, day, and time range. Clicking an entry selects it for editing. |
| **FR-07** | Edit Timetable | High | Allow updating an entry's day, time slot, classroom, or instructor. Every proposed change is validated in dry-run mode against all scheduling constraints before acceptance. Invalid edits are rejected with descriptive error messages. |
| **FR-08** | Validate Timetable | High | Continuously and on-demand detect and report all constraint violations (conflicts). Prevent invalid timetables from being marked as approved/valid or silently saved as approved schedules. |
| **FR-09** | Save and Export | High | Persist all entities and timetables to SQLite (`data/timetable.db`) and support JSON save/load. Export readable weekly timetables in both **CSV** and **PDF** formats. |
| **FR-10** | AI Timetable Assistant | High | Accept natural-language scheduling requests, send structured context to Google Gemini API, parse the proposed change, **validate it against all hard constraints**, display a reviewable proposal card (before vs. after + conflict report), and apply only after explicit user confirmation. |

---

## 4. Non-Functional Requirements

- **Modularity & Testability:** All domain models, scheduling algorithms, and conflict validation rules live in pure Python modules (`src/course.py`, `src/instructor.py`, `src/classroom.py`, `src/timeslot.py`, `src/timetable.py`, `src/scheduler.py`) completely decoupled from Tkinter so they can be tested headlessly via `unittest`.
- **Reliability & Safety (AI Correctness Rule):** AI responses are treated as untrusted proposals. Schema validation and hard constraint validation always execute before any proposal can be accepted. An invalid timetable cannot be silently overwritten.
- **Usability:** Responsive, clear Tkinter tabbed interface with color-coded timetable cards (lecture vs. lab vs. conflict highlight), inline search/filter, clear validation feedback, and keyboard-accessible forms.
- **Portability:** Uses Python 3 standard library (`tkinter`, `sqlite3`, `json`, `csv`, `urllib`, `unittest`) plus `reportlab` for PDF export and `python-dotenv` for optional `.env` loading. No Node.js or external database server required.
- **Security:** `GEMINI_API_KEY` is read strictly from environment variables / local `.env` (git-ignored) and never committed to source control.

---

## 5. Scheduling Constraints (Hard Rules)

1. **Instructor Conflict Constraint:** No instructor may teach two classes with overlapping time intervals on the same day.
2. **Room Conflict Constraint:** No classroom may host two classes with overlapping time intervals on the same day.
3. **Section Conflict Constraint:** No student section may attend two classes with overlapping time intervals on the same day.
4. **Instructor Availability Constraint:** Every class must fall completely within one of its assigned instructor's declared available day/time windows (supporting both discrete slots and continuous overlap checks).
5. **Room Capacity Constraint:** `room.capacity >= section.student_count` for every scheduled entry.
6. **Room Type Constraint:** A course with `requires_lab = True` must be scheduled in a room with `room_type = "lab"`. (Lecture courses prefer `"lecture"` rooms and reject `"lab"` rooms unless explicitly overridden/allowed — enforced strictly as `lecture -> lecture` and `lab -> lab` by default for clear conflict reporting.)
7. **Interval Overlap Detection:** Time intervals are compared mathematically as `[start_a, end_a)` overlaps `[start_b, end_b)` iff `start_a < end_b and start_b < end_a` on the same day. This handles both discrete 1-hour slots and multi-hour lab sessions (e.g., 2-hour labs partially overlapping 1-hour lectures).

---

## 6. Assumptions

- Working week defaults to Monday through Friday, with configurable one-hour slots from `09:00` to `15:00` (6 slots/day, exceeding the lab minimum of 4).
- Each course is assigned to one primary instructor and one student section; multiple sections taking the same subject are modeled as separate course offerings (e.g., `SCD-A`, `SCD-B` or distinct IDs with shared code label).
- Lab sessions may span 1 or 2 consecutive time slots; partial-overlap checking guarantees consistency.
- When `GEMINI_API_KEY` is absent or unreachable, the AI Assistant fails cleanly with setup instructions rather than fabricating an AI response or silently editing the timetable.
- Users may load a built-in **conflict demonstration scenario** (`data/sample_data.json` includes an intentionally conflicting preset entry) to demonstrate FR-08 conflict detection directly.

---

## 7. Minimum Dataset Compliance

| Entity | Lab Minimum | Provided in `data/sample_data.json` |
| :--- | :---: | :---: |
| Courses | 5 (≥ 1 lab) | 8 courses (incl. 2 lab courses: `SCD-L`, `OS-L`) |
| Instructors | 3 | 4 instructors |
| Classrooms | 3 (≥ 1 lab) | 4 rooms (`R-101`, `R-102`, `R-103`, `Lab-1`) |
| Student Sections | 2 | 2 sections (`SE-6A` with 42 students, `SE-6B` with 28 students) |
| Working Days | 5 | 5 days (Monday–Friday) |
| Time Slots / Day | ≥ 4 | 6 slots/day (`09:00–15:00`) |
| Conflict Demo Scenario | ≥ 1 | Yes (intentional room/instructor/capacity conflict demo preset) |

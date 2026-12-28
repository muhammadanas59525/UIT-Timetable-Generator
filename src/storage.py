"""SQLite persistence, JSON import/export, and CSV/PDF timetable exporters."""

from __future__ import annotations

import csv
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from .classroom import Classroom
from .course import Course
from .instructor import Instructor
from .paths import asset_path, default_db_path, default_sample_path
from .timeslot import StudentSection, TimeSlot, format_minutes, intervals_overlap
from .timetable import SchedulingDataset, Timetable, TimetableEntry

DEFAULT_SAMPLE_PATH = default_sample_path()
DEFAULT_DB_PATH = default_db_path()


class DatabaseStorage:
    """SQLite repository for scheduling datasets, timetables, and AI audit logs."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS config (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS time_slots (
                    slot_id TEXT PRIMARY KEY,
                    start_time TEXT NOT NULL,
                    end_time TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS sections (
                    section_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    student_count INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS instructors (
                    instructor_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    department TEXT NOT NULL,
                    available_slots_json TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS classrooms (
                    room_number TEXT PRIMARY KEY,
                    capacity INTEGER NOT NULL,
                    room_type TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS courses (
                    course_code TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    weekly_sessions INTEGER NOT NULL,
                    instructor_id TEXT NOT NULL,
                    section_id TEXT NOT NULL,
                    requires_lab INTEGER NOT NULL,
                    duration_slots INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS timetable_entries (
                    entry_id TEXT PRIMARY KEY,
                    course_code TEXT NOT NULL,
                    session_number INTEGER NOT NULL,
                    instructor_id TEXT NOT NULL,
                    section_id TEXT NOT NULL,
                    room_number TEXT NOT NULL,
                    day TEXT NOT NULL,
                    start_minutes INTEGER NOT NULL,
                    end_minutes INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS ai_audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    request_text TEXT NOT NULL,
                    proposed_json TEXT NOT NULL,
                    is_valid INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    notes TEXT NOT NULL
                );
                """
            )

    def has_data(self) -> bool:
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM courses").fetchone()
            return bool(row and row["cnt"] > 0)

    def save_dataset(self, dataset: SchedulingDataset) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)",
                ("working_days", json.dumps(dataset.working_days)),
            )
            conn.execute(
                "INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)",
                ("conflict_demo_entries", json.dumps(dataset.conflict_demo_entries)),
            )

            conn.execute("DELETE FROM time_slots")
            conn.executemany(
                "INSERT INTO time_slots (slot_id, start_time, end_time) VALUES (?, ?, ?)",
                [(s.slot_id, s.start_time, s.end_time) for s in dataset.sorted_slots],
            )

            conn.execute("DELETE FROM sections")
            conn.executemany(
                "INSERT INTO sections (section_id, name, student_count) VALUES (?, ?, ?)",
                [(s.section_id, s.name, s.student_count) for s in dataset.sections.values()],
            )

            conn.execute("DELETE FROM instructors")
            conn.executemany(
                "INSERT INTO instructors (instructor_id, name, department, available_slots_json) VALUES (?, ?, ?, ?)",
                [
                    (i.instructor_id, i.name, i.department, json.dumps(i.available_slots))
                    for i in dataset.instructors.values()
                ],
            )

            conn.execute("DELETE FROM classrooms")
            conn.executemany(
                "INSERT INTO classrooms (room_number, capacity, room_type) VALUES (?, ?, ?)",
                [(r.room_number, r.capacity, r.room_type) for r in dataset.classrooms.values()],
            )

            conn.execute("DELETE FROM courses")
            conn.executemany(
                """INSERT INTO courses
                   (course_code, title, weekly_sessions, instructor_id, section_id, requires_lab, duration_slots)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        c.course_code,
                        c.title,
                        c.weekly_sessions,
                        c.instructor_id,
                        c.section_id,
                        int(c.requires_lab),
                        c.duration_slots,
                    )
                    for c in dataset.courses.values()
                ],
            )

    def load_dataset(self) -> SchedulingDataset:
        with self._connect() as conn:
            cfg = {
                row["key"]: row["value"]
                for row in conn.execute("SELECT key, value FROM config").fetchall()
            }
            days = json.loads(cfg.get("working_days", "[]"))
            demo_entries = json.loads(cfg.get("conflict_demo_entries", "[]"))

            slots = [
                TimeSlot(row["slot_id"], row["start_time"], row["end_time"])
                for row in conn.execute("SELECT * FROM time_slots").fetchall()
            ]
            sections = {
                row["section_id"]: StudentSection(
                    row["section_id"], row["name"], row["student_count"]
                )
                for row in conn.execute("SELECT * FROM sections").fetchall()
            }
            instructors = {
                row["instructor_id"]: Instructor(
                    row["instructor_id"],
                    row["name"],
                    row["department"],
                    json.loads(row["available_slots_json"]),
                )
                for row in conn.execute("SELECT * FROM instructors").fetchall()
            }
            classrooms = {
                row["room_number"]: Classroom(
                    row["room_number"], row["capacity"], row["room_type"]
                )
                for row in conn.execute("SELECT * FROM classrooms").fetchall()
            }
            courses = {
                row["course_code"]: Course(
                    row["course_code"],
                    row["title"],
                    row["weekly_sessions"],
                    row["instructor_id"],
                    row["section_id"],
                    bool(row["requires_lab"]),
                    row["duration_slots"],
                )
                for row in conn.execute("SELECT * FROM courses").fetchall()
            }
        return SchedulingDataset(
            working_days=days,
            time_slots=slots,
            sections=sections,
            instructors=instructors,
            classrooms=classrooms,
            courses=courses,
            conflict_demo_entries=demo_entries,
        )

    def save_timetable(self, timetable: Timetable) -> None:
        """Persist dataset metadata and timetable entries. Never persists invalid state as approved."""
        conflicts = timetable.validate_all()
        approved_flag = int(timetable.is_approved and not conflicts)
        with self._connect() as conn:
            conn.execute("DELETE FROM timetable_entries")
            conn.executemany(
                """INSERT INTO timetable_entries
                   (entry_id, course_code, session_number, instructor_id, section_id,
                    room_number, day, start_minutes, end_minutes)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        e.entry_id,
                        e.course_code,
                        e.session_number,
                        e.instructor_id,
                        e.section_id,
                        e.room_number,
                        e.day,
                        e.start_minutes,
                        e.end_minutes,
                    )
                    for e in timetable.entries
                ],
            )
            conn.execute(
                "INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)",
                ("is_approved", str(approved_flag)),
            )
            conn.execute(
                "INSERT OR REPLACE INTO config (key, value) VALUES (?, ?)",
                ("last_saved_at", datetime.now().isoformat(timespec="seconds")),
            )

    def load_timetable(self, dataset: SchedulingDataset | None = None) -> Timetable:
        ds = dataset if dataset is not None else self.load_dataset()
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM timetable_entries").fetchall()
            cfg = conn.execute(
                "SELECT value FROM config WHERE key = 'is_approved'"
            ).fetchone()
        entries = [
            TimetableEntry(
                entry_id=row["entry_id"],
                course_code=row["course_code"],
                session_number=row["session_number"],
                instructor_id=row["instructor_id"],
                section_id=row["section_id"],
                room_number=row["room_number"],
                day=row["day"],
                start_minutes=row["start_minutes"],
                end_minutes=row["end_minutes"],
            )
            for row in rows
        ]
        is_approved = bool(cfg and cfg["value"] == "1")
        return Timetable(ds, entries, is_approved=is_approved)

    def log_ai_proposal(
        self,
        request_text: str,
        proposed_data: dict[str, Any],
        is_valid: bool,
        status: str,
        notes: str = "",
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO ai_audit_log
                   (timestamp, request_text, proposed_json, is_valid, status, notes)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    request_text,
                    json.dumps(proposed_data),
                    int(is_valid),
                    status,
                    notes,
                ),
            )

    def get_ai_audit_log(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM ai_audit_log ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def load_json_file(path: str | Path = DEFAULT_SAMPLE_PATH) -> tuple[SchedulingDataset, list[TimetableEntry]]:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        dataset = SchedulingDataset.from_dict(raw)
        entries = [TimetableEntry.from_dict(item) for item in raw.get("timetable_entries", [])]
        return dataset, entries

    @staticmethod
    def save_json_file(
        path: str | Path,
        dataset: SchedulingDataset,
        timetable: Timetable | None = None,
    ) -> None:
        payload = dataset.to_dict()
        if timetable is not None:
            payload["timetable_entries"] = [e.to_dict() for e in timetable.sorted_entries()]
            payload["is_approved"] = bool(timetable.is_approved and not timetable.validate_all())
        Path(path).write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def seed_from_json_if_empty(self, sample_path: str | Path = DEFAULT_SAMPLE_PATH) -> SchedulingDataset:
        if not self.has_data():
            dataset, _ = self.load_json_file(sample_path)
            self.save_dataset(dataset)
            return dataset
        return self.load_dataset()


class TimetableExporter:
    """Exports readable timetables to CSV and landscape PDF formats."""

    @staticmethod
    def export_csv(timetable: Timetable, output_path: str | Path) -> Path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        ds = timetable.dataset
        conflict_ids = timetable.conflicting_entry_ids()
        with path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(
                [
                    "Entry ID",
                    "Day",
                    "Start Time",
                    "End Time",
                    "Course Code",
                    "Course Title",
                    "Type",
                    "Instructor ID",
                    "Instructor Name",
                    "Section",
                    "Room",
                    "Status",
                ]
            )
            for entry in timetable.sorted_entries():
                course = ds.courses.get(entry.course_code)
                instructor = ds.instructors.get(entry.instructor_id)
                section = ds.sections.get(entry.section_id)
                writer.writerow(
                    [
                        entry.entry_id,
                        entry.day,
                        format_minutes(entry.start_minutes),
                        format_minutes(entry.end_minutes),
                        entry.course_code,
                        course.title if course else "",
                        "Lab" if (course and course.requires_lab) else "Lecture",
                        entry.instructor_id,
                        instructor.name if instructor else "",
                        section.name if section else entry.section_id,
                        entry.room_number,
                        "CONFLICT" if entry.entry_id in conflict_ids else "OK",
                    ]
                )
        return path

    @staticmethod
    def export_pdf(
        timetable: Timetable,
        output_path: str | Path,
        title: str = "Weekly University Timetable",
        filter_label: str = "All Sections & Instructors",
    ) -> Path:
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
        from reportlab.lib.units import cm
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        ds = timetable.dataset
        days = ds.working_days
        slots = ds.sorted_slots
        conflicts = timetable.validate_all()
        conflict_ids = {eid for c in conflicts for eid in c.entry_ids}

        doc = SimpleDocTemplate(
            str(path),
            pagesize=landscape(A4),
            leftMargin=1.0 * cm,
            rightMargin=1.0 * cm,
            topMargin=1.0 * cm,
            bottomMargin=1.0 * cm,
            title=title,
        )
        styles = getSampleStyleSheet()
        header_style = ParagraphStyle(
            "TTHeader",
            parent=styles["Heading1"],
            fontSize=15,
            textColor=colors.HexColor("#0f172a"),
            spaceAfter=4,
        )
        sub_style = ParagraphStyle(
            "TTSub",
            parent=styles["Normal"],
            fontSize=8.5,
            textColor=colors.HexColor("#475569"),
            spaceAfter=10,
        )
        cell_style = ParagraphStyle(
            "TTCell",
            parent=styles["Normal"],
            fontSize=7.2,
            leading=9.2,
            textColor=colors.HexColor("#0f172a"),
        )
        hdr_cell_style = ParagraphStyle(
            "TTHdrCell",
            parent=styles["Normal"],
            fontSize=8.5,
            leading=10,
            textColor=colors.white,
            alignment=1,
        )

        status_text = (
            "APPROVED (0 Conflicts)" if (timetable.is_approved and not conflicts)
            else f"UNAPPROVED ({len(conflicts)} Conflict(s))"
        )
        logo_file = asset_path("logo.png")
        title_block = [
            Paragraph(title, header_style),
            Paragraph(
                f"View: {filter_label} &nbsp;|&nbsp; Status: <b>{status_text}</b> "
                f"&nbsp;|&nbsp; Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')} "
                f"&nbsp;|&nbsp; M.Anas (24SP-019-SE)",
                sub_style,
            ),
        ]
        if logo_file.exists():
            from reportlab.platypus import Image as RLImage

            hdr_tbl = Table(
                [[RLImage(str(logo_file), width=1.45 * cm, height=1.45 * cm), title_block]],
                colWidths=[1.75 * cm, landscape(A4)[0] - 3.75 * cm],
            )
            hdr_tbl.setStyle(
                TableStyle(
                    [
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 0),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                        ("TOPPADDING", (0, 0), (-1, -1), 0),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                    ]
                )
            )
            story = [hdr_tbl]
        else:
            story = list(title_block)

        data = [[Paragraph("<b>Time Slot</b>", hdr_cell_style)] + [Paragraph(f"<b>{d}</b>", hdr_cell_style) for d in days]]
        conflict_cells: list[tuple[int, int]] = []

        for r_idx, slot in enumerate(slots, start=1):
            row = [Paragraph(f"<b>{slot.label}</b><br/><font size='6.5' color='#64748b'>{slot.slot_id}</font>", cell_style)]
            for c_idx, day in enumerate(days, start=1):
                matched = [
                    e
                    for e in timetable.entries
                    if e.day == day
                    and intervals_overlap(
                        e.start_minutes, e.end_minutes, slot.start_minutes, slot.end_minutes
                    )
                ]
                if not matched:
                    row.append(Paragraph("<font color='#94a3b8'>Free</font>", cell_style))
                else:
                    blocks = []
                    has_conflict = False
                    for entry in matched:
                        course = ds.courses.get(entry.course_code)
                        ins = ds.instructors.get(entry.instructor_id)
                        lab_tag = " [LAB]" if (course and course.requires_lab) else ""
                        if entry.entry_id in conflict_ids:
                            has_conflict = True
                        ins_name = ins.name if ins else entry.instructor_id
                        blocks.append(
                            f"<b>{entry.course_code}{lab_tag}</b> — {entry.room_number}<br/>"
                            f"<font color='#334155'>{ins_name} ({entry.section_id})</font>"
                        )
                    if has_conflict:
                        conflict_cells.append((c_idx, r_idx))
                    row.append(Paragraph("<br/><font color='#cbd5e1'>────────</font><br/>".join(blocks), cell_style))
            data.append(row)

        usable_w = landscape(A4)[0] - 2.0 * cm
        time_col_w = 2.6 * cm
        day_col_w = (usable_w - time_col_w) / max(1, len(days))
        table = Table(data, colWidths=[time_col_w] + [day_col_w] * len(days), repeatRows=1)

        style_cmds = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("BACKGROUND", (0, 1), (0, -1), colors.HexColor("#f1f5f9")),
            ("ROWBACKGROUNDS", (1, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
        ]
        for col, row_idx in conflict_cells:
            style_cmds.append(("BACKGROUND", (col, row_idx), (col, row_idx), colors.HexColor("#fee2e2")))

        table.setStyle(TableStyle(style_cmds))
        story.append(table)

        if conflicts:
            story.append(Spacer(1, 0.4 * cm))
            story.append(Paragraph("<b>Detected Conflicts</b>", ParagraphStyle("CH", parent=styles["Normal"], fontSize=9.5, textColor=colors.HexColor("#b91c1c"))))
            for conflict in conflicts:
                story.append(Paragraph(f"• {conflict}", ParagraphStyle("CI", parent=styles["Normal"], fontSize=7.5, textColor=colors.HexColor("#7f1d1d"))))

        doc.build(story)
        return path

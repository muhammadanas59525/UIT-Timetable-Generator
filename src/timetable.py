"""Timetable entries, conflict detection, dataset container, and strict validation."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any

from .classroom import Classroom
from .course import Course
from .instructor import Instructor
from .timeslot import StudentSection, TimeSlot, format_minutes, intervals_overlap


@dataclass
class SchedulingDataset:
    """In-memory snapshot of all scheduling configuration and entities."""

    working_days: list[str] = field(default_factory=list)
    time_slots: list[TimeSlot] = field(default_factory=list)
    sections: dict[str, StudentSection] = field(default_factory=dict)
    instructors: dict[str, Instructor] = field(default_factory=dict)
    classrooms: dict[str, Classroom] = field(default_factory=dict)
    courses: dict[str, Course] = field(default_factory=dict)
    conflict_demo_entries: list[dict[str, Any]] = field(default_factory=list)

    @property
    def slot_lookup(self) -> dict[str, TimeSlot]:
        return {slot.slot_id: slot for slot in self.time_slots}

    @property
    def sorted_slots(self) -> list[TimeSlot]:
        return sorted(self.time_slots, key=lambda s: (s.start_minutes, s.end_minutes, s.slot_id))

    def validate_references(self) -> list[str]:
        """Return a list of structural/referential errors before scheduling."""
        errors: list[str] = []
        if not self.working_days:
            errors.append("At least one working day must be configured.")
        if not self.time_slots:
            errors.append("At least one time slot must be configured.")
        if not self.courses:
            errors.append("At least one course must be defined.")
        if not self.instructors:
            errors.append("At least one instructor must be registered.")
        if not self.classrooms:
            errors.append("At least one classroom must be registered.")
        if not self.sections:
            errors.append("At least one student section must be defined.")

        # Check slot overlaps within the configured day template.
        ordered = self.sorted_slots
        for i in range(len(ordered) - 1):
            if ordered[i].overlaps(ordered[i + 1]):
                errors.append(
                    f"Configured time slots '{ordered[i].slot_id}' ({ordered[i].label}) "
                    f"and '{ordered[i + 1].slot_id}' ({ordered[i + 1].label}) overlap."
                )

        for course in self.courses.values():
            if course.instructor_id not in self.instructors:
                errors.append(
                    f"Course '{course.course_code}' references unknown instructor '{course.instructor_id}'."
                )
            if course.section_id not in self.sections:
                errors.append(
                    f"Course '{course.course_code}' references unknown section '{course.section_id}'."
                )
            if course.duration_slots > len(self.time_slots) and self.time_slots:
                errors.append(
                    f"Course '{course.course_code}' requires {course.duration_slots} consecutive slots, "
                    f"but only {len(self.time_slots)} slot(s) exist per day."
                )
        return errors

    def to_dict(self) -> dict[str, Any]:
        return {
            "working_days": list(self.working_days),
            "time_slots": [s.to_dict() for s in self.sorted_slots],
            "sections": [s.to_dict() for s in self.sections.values()],
            "instructors": [i.to_dict() for i in self.instructors.values()],
            "classrooms": [r.to_dict() for r in self.classrooms.values()],
            "courses": [c.to_dict() for c in self.courses.values()],
            "conflict_demo_entries": list(self.conflict_demo_entries),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SchedulingDataset:
        days = [str(d).strip() for d in data.get("working_days", []) if str(d).strip()]
        slots = [TimeSlot.from_dict(item) for item in data.get("time_slots", [])]
        sections = {
            item["section_id"]: StudentSection.from_dict(item)
            for item in data.get("sections", [])
        }
        instructors = {
            item["instructor_id"]: Instructor.from_dict(item)
            for item in data.get("instructors", [])
        }
        classrooms = {
            item["room_number"]: Classroom.from_dict(item)
            for item in data.get("classrooms", [])
        }
        courses = {
            item["course_code"]: Course.from_dict(item)
            for item in data.get("courses", [])
        }
        demo_entries = list(data.get("conflict_demo_entries", []))
        return cls(
            working_days=days,
            time_slots=slots,
            sections=sections,
            instructors=instructors,
            classrooms=classrooms,
            courses=courses,
            conflict_demo_entries=demo_entries,
        )


@dataclass
class TimetableEntry:
    """Represents one scheduled session in the weekly timetable."""

    entry_id: str
    course_code: str
    session_number: int
    instructor_id: str
    section_id: str
    room_number: str
    day: str
    start_minutes: int
    end_minutes: int

    def __post_init__(self) -> None:
        self.entry_id = self.entry_id.strip()
        self.course_code = self.course_code.strip()
        self.session_number = int(self.session_number)
        self.instructor_id = self.instructor_id.strip()
        self.section_id = self.section_id.strip()
        self.room_number = self.room_number.strip()
        self.day = self.day.strip()
        self.start_minutes = int(self.start_minutes)
        self.end_minutes = int(self.end_minutes)
        if self.end_minutes <= self.start_minutes:
            raise ValueError(
                f"Entry '{self.entry_id}' end time must be after start time."
            )

    @property
    def time_label(self) -> str:
        return f"{format_minutes(self.start_minutes)}–{format_minutes(self.end_minutes)}"

    def overlaps_time(self, other: TimetableEntry) -> bool:
        if self.day != other.day:
            return False
        return intervals_overlap(
            self.start_minutes, self.end_minutes, other.start_minutes, other.end_minutes
        )

    def clone(self) -> TimetableEntry:
        return TimetableEntry(**self.to_dict())

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_id": self.entry_id,
            "course_code": self.course_code,
            "session_number": self.session_number,
            "instructor_id": self.instructor_id,
            "section_id": self.section_id,
            "room_number": self.room_number,
            "day": self.day,
            "start_minutes": self.start_minutes,
            "end_minutes": self.end_minutes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TimetableEntry:
        return cls(
            entry_id=str(data["entry_id"]),
            course_code=str(data["course_code"]),
            session_number=int(data.get("session_number", 1)),
            instructor_id=str(data["instructor_id"]),
            section_id=str(data["section_id"]),
            room_number=str(data["room_number"]),
            day=str(data["day"]),
            start_minutes=int(data["start_minutes"]),
            end_minutes=int(data["end_minutes"]),
        )


@dataclass
class Conflict:
    """Structured description of a scheduling constraint violation."""

    conflict_type: str
    message: str
    entry_ids: list[str] = field(default_factory=list)
    severity: str = "ERROR"

    def to_dict(self) -> dict[str, Any]:
        return {
            "conflict_type": self.conflict_type,
            "severity": self.severity,
            "message": self.message,
            "entry_ids": list(self.entry_ids),
        }

    def __str__(self) -> str:
        ids = f" [{', '.join(self.entry_ids)}]" if self.entry_ids else ""
        return f"[{self.conflict_type}]{ids} {self.message}"


class Timetable:
    """Manages scheduled entries and enforces all hard scheduling constraints."""

    def __init__(
        self,
        dataset: SchedulingDataset,
        entries: list[TimetableEntry] | None = None,
        is_approved: bool = False,
    ) -> None:
        self.dataset = dataset
        self.entries: list[TimetableEntry] = list(entries) if entries else []
        self.is_approved: bool = bool(is_approved)
        if self.is_approved and self.validate_all():
            # Never silently carry an approved flag on an invalid schedule.
            self.is_approved = False

    def get_entry(self, entry_id: str) -> TimetableEntry | None:
        for entry in self.entries:
            if entry.entry_id == entry_id:
                return entry
        return None

    def clone(self) -> Timetable:
        copied = Timetable(
            dataset=deepcopy(self.dataset),
            entries=[e.clone() for e in self.entries],
            is_approved=False,
        )
        copied.is_approved = self.is_approved and not copied.validate_all()
        return copied

    def validate_entry(
        self,
        candidate: TimetableEntry,
        ignore_entry_id: str | None = None,
    ) -> list[Conflict]:
        """Validate a single entry against unary and pairwise hard constraints."""
        conflicts: list[Conflict] = []
        ds = self.dataset

        if candidate.day not in ds.working_days:
            conflicts.append(
                Conflict(
                    "INVALID_DAY",
                    f"Day '{candidate.day}' is not in configured working days ({', '.join(ds.working_days)}).",
                    [candidate.entry_id],
                )
            )

        course = ds.courses.get(candidate.course_code)
        if course is None:
            conflicts.append(
                Conflict(
                    "MISSING_COURSE",
                    f"Course '{candidate.course_code}' does not exist.",
                    [candidate.entry_id],
                )
            )

        instructor = ds.instructors.get(candidate.instructor_id)
        if instructor is None:
            conflicts.append(
                Conflict(
                    "MISSING_INSTRUCTOR",
                    f"Instructor '{candidate.instructor_id}' does not exist.",
                    [candidate.entry_id],
                )
            )
        elif candidate.day in ds.working_days:
            if not instructor.is_available(
                candidate.day, candidate.start_minutes, candidate.end_minutes, ds.slot_lookup
            ):
                conflicts.append(
                    Conflict(
                        "INSTRUCTOR_UNAVAILABLE",
                        f"Instructor {instructor.name} ({instructor.instructor_id}) is not available "
                        f"on {candidate.day} {candidate.time_label}.",
                        [candidate.entry_id],
                    )
                )

        section = ds.sections.get(candidate.section_id)
        if section is None:
            conflicts.append(
                Conflict(
                    "MISSING_SECTION",
                    f"Student section '{candidate.section_id}' does not exist.",
                    [candidate.entry_id],
                )
            )

        room = ds.classrooms.get(candidate.room_number)
        if room is None:
            conflicts.append(
                Conflict(
                    "MISSING_ROOM",
                    f"Classroom '{candidate.room_number}' does not exist.",
                    [candidate.entry_id],
                )
            )
        elif section is not None and course is not None:
            if room.capacity < section.student_count:
                conflicts.append(
                    Conflict(
                        "ROOM_CAPACITY",
                        f"Room {room.room_number} capacity ({room.capacity}) is insufficient "
                        f"for section {section.name} ({section.student_count} students).",
                        [candidate.entry_id],
                    )
                )
            if course.requires_lab and room.room_type != "lab":
                conflicts.append(
                    Conflict(
                        "ROOM_TYPE_MISMATCH",
                        f"Lab course {course.course_code} ({course.title}) requires a lab room, "
                        f"but {room.room_number} is a {room.room_type} room.",
                        [candidate.entry_id],
                    )
                )
            elif not course.requires_lab and room.room_type == "lab":
                conflicts.append(
                    Conflict(
                        "ROOM_TYPE_MISMATCH",
                        f"Lecture course {course.course_code} ({course.title}) should use a lecture room, "
                        f"not laboratory {room.room_number}.",
                        [candidate.entry_id],
                    )
                )

        # Pairwise overlap checks against existing entries.
        for other in self.entries:
            if other.entry_id == candidate.entry_id or (
                ignore_entry_id is not None and other.entry_id == ignore_entry_id
            ):
                continue
            if not candidate.overlaps_time(other):
                continue

            if candidate.instructor_id == other.instructor_id:
                conflicts.append(
                    Conflict(
                        "INSTRUCTOR_CONFLICT",
                        f"Instructor {candidate.instructor_id} is double-booked on {candidate.day}: "
                        f"{candidate.course_code} ({candidate.time_label}) overlaps "
                        f"{other.course_code} ({other.time_label}).",
                        [candidate.entry_id, other.entry_id],
                    )
                )
            if candidate.room_number == other.room_number:
                conflicts.append(
                    Conflict(
                        "ROOM_CONFLICT",
                        f"Room {candidate.room_number} is double-booked on {candidate.day}: "
                        f"{candidate.course_code} ({candidate.time_label}) overlaps "
                        f"{other.course_code} ({other.time_label}).",
                        [candidate.entry_id, other.entry_id],
                    )
                )
            if candidate.section_id == other.section_id:
                conflicts.append(
                    Conflict(
                        "SECTION_CONFLICT",
                        f"Section {candidate.section_id} has overlapping classes on {candidate.day}: "
                        f"{candidate.course_code} ({candidate.time_label}) overlaps "
                        f"{other.course_code} ({other.time_label}).",
                        [candidate.entry_id, other.entry_id],
                    )
                )

        return conflicts

    def validate_all(self) -> list[Conflict]:
        """Validate every entry in the timetable and deduplicate symmetric pairwise conflicts."""
        conflicts: list[Conflict] = []
        seen_keys: set[tuple[str, tuple[str, ...]]] = set()

        for entry in self.entries:
            for conflict in self.validate_entry(entry, ignore_entry_id=entry.entry_id):
                key = (conflict.conflict_type, tuple(sorted(conflict.entry_ids)))
                if key not in seen_keys:
                    seen_keys.add(key)
                    conflicts.append(conflict)
        return conflicts

    def add_entry(self, entry: TimetableEntry, allow_conflicts: bool = False) -> list[Conflict]:
        """Add an entry. Rejects conflicting additions unless explicitly loading a conflict demo."""
        if self.get_entry(entry.entry_id) is not None:
            return [
                Conflict(
                    "DUPLICATE_ENTRY_ID",
                    f"An entry with ID '{entry.entry_id}' already exists.",
                    [entry.entry_id],
                )
            ]
        conflicts = self.validate_entry(entry)
        if conflicts and not allow_conflicts:
            return conflicts
        self.entries.append(entry)
        if conflicts:
            self.is_approved = False
        return conflicts

    def validate_edit(
        self,
        entry_id: str,
        *,
        new_day: str | None = None,
        new_start_minutes: int | None = None,
        new_end_minutes: int | None = None,
        new_room_number: str | None = None,
        new_instructor_id: str | None = None,
    ) -> tuple[TimetableEntry | None, list[Conflict]]:
        """Dry-run validate a proposed modification without mutating the timetable."""
        existing = self.get_entry(entry_id)
        if existing is None:
            return (
                None,
                [Conflict("ENTRY_NOT_FOUND", f"Timetable entry '{entry_id}' was not found.", [entry_id])],
            )

        proposed = existing.clone()
        if new_day is not None:
            proposed.day = new_day.strip()
        if new_start_minutes is not None:
            proposed.start_minutes = int(new_start_minutes)
        if new_end_minutes is not None:
            proposed.end_minutes = int(new_end_minutes)
        if proposed.end_minutes <= proposed.start_minutes:
            return (
                None,
                [
                    Conflict(
                        "INVALID_TIME_RANGE",
                        f"Proposed end time ({format_minutes(proposed.end_minutes)}) must be after "
                        f"start time ({format_minutes(proposed.start_minutes)}).",
                        [entry_id],
                    )
                ],
            )
        if new_room_number is not None:
            proposed.room_number = new_room_number.strip()
        if new_instructor_id is not None:
            proposed.instructor_id = new_instructor_id.strip()

        conflicts = self.validate_entry(proposed, ignore_entry_id=entry_id)
        return (proposed, conflicts)

    def apply_edit(
        self,
        entry_id: str,
        *,
        new_day: str | None = None,
        new_start_minutes: int | None = None,
        new_end_minutes: int | None = None,
        new_room_number: str | None = None,
        new_instructor_id: str | None = None,
    ) -> tuple[bool, list[Conflict]]:
        """Validate and apply an edit atomically. Never mutates if any conflict exists."""
        proposed, conflicts = self.validate_edit(
            entry_id,
            new_day=new_day,
            new_start_minutes=new_start_minutes,
            new_end_minutes=new_end_minutes,
            new_room_number=new_room_number,
            new_instructor_id=new_instructor_id,
        )
        if proposed is None or conflicts:
            return (False, conflicts)

        for idx, entry in enumerate(self.entries):
            if entry.entry_id == entry_id:
                self.entries[idx] = proposed
                break
        # Re-check entire timetable before preserving approved state.
        remaining = self.validate_all()
        self.is_approved = not remaining
        return (True, [])

    def mark_approved(self) -> tuple[bool, list[Conflict]]:
        """Approve timetable only if zero conflicts exist."""
        conflicts = self.validate_all()
        if conflicts:
            self.is_approved = False
            return (False, conflicts)
        self.is_approved = True
        return (True, [])

    def conflicting_entry_ids(self) -> set[str]:
        ids: set[str] = set()
        for conflict in self.validate_all():
            ids.update(conflict.entry_ids)
        return ids

    def sorted_entries(self) -> list[TimetableEntry]:
        day_order = {day: idx for idx, day in enumerate(self.dataset.working_days)}
        return sorted(
            self.entries,
            key=lambda e: (
                day_order.get(e.day, 999),
                e.start_minutes,
                e.end_minutes,
                e.section_id,
                e.room_number,
                e.course_code,
            ),
        )

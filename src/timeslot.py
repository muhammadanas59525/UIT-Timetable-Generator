"""Time slot, interval overlap helpers, and student section models."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


def parse_time_to_minutes(time_str: str) -> int:
    """Convert an HH:MM 24-hour time string into minutes since midnight."""
    cleaned = time_str.strip()
    parts = cleaned.split(":")
    if len(parts) != 2:
        raise ValueError(f"Invalid time format '{time_str}'. Expected HH:MM.")
    try:
        hours = int(parts[0])
        minutes = int(parts[1])
    except ValueError as exc:
        raise ValueError(f"Invalid time values in '{time_str}'. Expected numeric HH:MM.") from exc
    if not (0 <= hours <= 23 and 0 <= minutes <= 59):
        raise ValueError(f"Time '{time_str}' is out of valid 24-hour range (00:00–23:59).")
    return hours * 60 + minutes


def format_minutes(minutes: int) -> str:
    """Convert minutes since midnight into an HH:MM 24-hour string."""
    if not (0 <= minutes <= 24 * 60):
        raise ValueError(f"Minutes value {minutes} out of range [0, 1440].")
    hours, mins = divmod(minutes, 60)
    return f"{hours:02d}:{mins:02d}"


def intervals_overlap(start_a: int, end_a: int, start_b: int, end_b: int) -> bool:
    """Return True if half-open intervals [start_a, end_a) and [start_b, end_b) overlap.

    Adjacent intervals (e.g., 09:00-10:00 and 10:00-11:00) do NOT overlap.
    Partial overlaps (e.g., 09:00-11:00 and 10:00-11:00) DO overlap.
    """
    return start_a < end_b and start_b < end_a


def is_interval_covered(start: int, end: int, windows: list[tuple[int, int]]) -> bool:
    """Return True if [start, end) is completely covered by the union of sorted/unsorted windows."""
    if start >= end or not windows:
        return False
    relevant = sorted(
        ((w_start, w_end) for w_start, w_end in windows if w_end > start and w_start < end),
        key=lambda pair: pair[0],
    )
    cursor = start
    for w_start, w_end in relevant:
        if w_start > cursor:
            return False
        if w_end > cursor:
            cursor = w_end
        if cursor >= end:
            return True
    return cursor >= end


@dataclass
class TimeSlot:
    """Represents a single discrete scheduling slot within a working day."""

    slot_id: str
    start_time: str
    end_time: str

    def __post_init__(self) -> None:
        self.slot_id = self.slot_id.strip()
        self.start_time = format_minutes(parse_time_to_minutes(self.start_time))
        self.end_time = format_minutes(parse_time_to_minutes(self.end_time))
        self.validate()

    @property
    def start_minutes(self) -> int:
        return parse_time_to_minutes(self.start_time)

    @property
    def end_minutes(self) -> int:
        return parse_time_to_minutes(self.end_time)

    @property
    def label(self) -> str:
        return f"{self.start_time}–{self.end_time}"

    def validate(self) -> None:
        if not self.slot_id:
            raise ValueError("Time slot ID cannot be empty.")
        if self.end_minutes <= self.start_minutes:
            raise ValueError(
                f"Time slot '{self.slot_id}' end time ({self.end_time}) must be after start time ({self.start_time})."
            )

    def overlaps(self, other: TimeSlot) -> bool:
        return intervals_overlap(
            self.start_minutes, self.end_minutes, other.start_minutes, other.end_minutes
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "slot_id": self.slot_id,
            "start_time": self.start_time,
            "end_time": self.end_time,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TimeSlot:
        return cls(
            slot_id=str(data["slot_id"]),
            start_time=str(data["start_time"]),
            end_time=str(data["end_time"]),
        )


@dataclass
class StudentSection:
    """Represents a cohort of students attending classes together."""

    section_id: str
    name: str
    student_count: int

    def __post_init__(self) -> None:
        self.section_id = self.section_id.strip()
        self.name = self.name.strip()
        self.student_count = int(self.student_count)
        self.validate()

    def validate(self) -> None:
        if not self.section_id:
            raise ValueError("Section ID cannot be empty.")
        if not self.name:
            raise ValueError(f"Section '{self.section_id}' name cannot be empty.")
        if self.student_count <= 0:
            raise ValueError(
                f"Section '{self.section_id}' must have a positive student count (got {self.student_count})."
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "section_id": self.section_id,
            "name": self.name,
            "student_count": self.student_count,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> StudentSection:
        return cls(
            section_id=str(data["section_id"]),
            name=str(data["name"]),
            student_count=int(data["student_count"]),
        )

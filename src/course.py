"""Course domain model."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class Course:
    """Represents a university course offering assigned to an instructor and section."""

    course_code: str
    title: str
    weekly_sessions: int
    instructor_id: str
    section_id: str
    requires_lab: bool = False
    duration_slots: int = 1

    def __post_init__(self) -> None:
        self.course_code = self.course_code.strip()
        self.title = self.title.strip()
        self.weekly_sessions = int(self.weekly_sessions)
        self.instructor_id = self.instructor_id.strip()
        self.section_id = self.section_id.strip()
        self.requires_lab = bool(self.requires_lab)
        self.duration_slots = int(self.duration_slots)
        self.validate()

    def validate(self) -> None:
        if not self.course_code:
            raise ValueError("Course code cannot be empty.")
        if not self.title:
            raise ValueError(f"Course '{self.course_code}' title cannot be empty.")
        if self.weekly_sessions <= 0:
            raise ValueError(
                f"Course '{self.course_code}' weekly sessions must be positive (got {self.weekly_sessions})."
            )
        if not self.instructor_id:
            raise ValueError(f"Course '{self.course_code}' must have an assigned instructor.")
        if not self.section_id:
            raise ValueError(f"Course '{self.course_code}' must have an assigned student section.")
        if self.duration_slots <= 0:
            raise ValueError(
                f"Course '{self.course_code}' duration_slots must be positive (got {self.duration_slots})."
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "course_code": self.course_code,
            "title": self.title,
            "weekly_sessions": self.weekly_sessions,
            "instructor_id": self.instructor_id,
            "section_id": self.section_id,
            "requires_lab": self.requires_lab,
            "duration_slots": self.duration_slots,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Course:
        return cls(
            course_code=str(data["course_code"]),
            title=str(data["title"]),
            weekly_sessions=int(data.get("weekly_sessions", data.get("credit_hours", 1))),
            instructor_id=str(data["instructor_id"]),
            section_id=str(data["section_id"]),
            requires_lab=bool(data.get("requires_lab", False)),
            duration_slots=int(data.get("duration_slots", 1)),
        )

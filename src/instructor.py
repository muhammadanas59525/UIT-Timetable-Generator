"""Instructor domain model with availability window checking."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .timeslot import TimeSlot, is_interval_covered


@dataclass
class Instructor:
    """Represents a faculty member and their weekly availability."""

    instructor_id: str
    name: str
    department: str = "Computer Science"
    available_slots: dict[str, list[str]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.instructor_id = self.instructor_id.strip()
        self.name = self.name.strip()
        self.department = self.department.strip() or "Computer Science"
        normalized: dict[str, list[str]] = {}
        for day, slots in (self.available_slots or {}).items():
            clean_day = day.strip()
            clean_slots = [s.strip() for s in slots if s and s.strip()]
            if clean_day and clean_slots:
                # Preserve order while deduplicating.
                normalized[clean_day] = list(dict.fromkeys(clean_slots))
        self.available_slots = normalized
        self.validate()

    def validate(self) -> None:
        if not self.instructor_id:
            raise ValueError("Instructor ID cannot be empty.")
        if not self.name:
            raise ValueError(f"Instructor '{self.instructor_id}' name cannot be empty.")

    def is_available(
        self,
        day: str,
        start_minutes: int,
        end_minutes: int,
        slot_lookup: dict[str, TimeSlot],
    ) -> bool:
        """Return True if [start_minutes, end_minutes) on `day` is covered by available slots."""
        day_slots = self.available_slots.get(day, [])
        if not day_slots:
            return False
        windows: list[tuple[int, int]] = []
        for slot_id in day_slots:
            slot = slot_lookup.get(slot_id)
            if slot is not None:
                windows.append((slot.start_minutes, slot.end_minutes))
        return is_interval_covered(start_minutes, end_minutes, windows)

    def to_dict(self) -> dict[str, Any]:
        return {
            "instructor_id": self.instructor_id,
            "name": self.name,
            "department": self.department,
            "available_slots": {day: list(slots) for day, slots in self.available_slots.items()},
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Instructor:
        return cls(
            instructor_id=str(data["instructor_id"]),
            name=str(data["name"]),
            department=str(data.get("department", "Computer Science")),
            available_slots=dict(data.get("available_slots", {})),
        )

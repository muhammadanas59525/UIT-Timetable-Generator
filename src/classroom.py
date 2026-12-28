"""Classroom / laboratory domain model."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

VALID_ROOM_TYPES = ("lecture", "lab")


@dataclass
class Classroom:
    """Represents a lecture room or computer/science laboratory."""

    room_number: str
    capacity: int
    room_type: str = "lecture"

    def __post_init__(self) -> None:
        self.room_number = self.room_number.strip()
        self.capacity = int(self.capacity)
        self.room_type = self.room_type.strip().lower()
        self.validate()

    def validate(self) -> None:
        if not self.room_number:
            raise ValueError("Room number cannot be empty.")
        if self.capacity <= 0:
            raise ValueError(
                f"Classroom '{self.room_number}' capacity must be positive (got {self.capacity})."
            )
        if self.room_type not in VALID_ROOM_TYPES:
            raise ValueError(
                f"Classroom '{self.room_number}' type '{self.room_type}' must be one of {VALID_ROOM_TYPES}."
            )

    def can_host(self, student_count: int, requires_lab: bool) -> tuple[bool, str]:
        """Check whether this room satisfies capacity and room-type constraints."""
        if self.capacity < student_count:
            return (
                False,
                f"Room {self.room_number} capacity ({self.capacity}) is below section size ({student_count}).",
            )
        if requires_lab and self.room_type != "lab":
            return (
                False,
                f"Laboratory course requires a lab room, but {self.room_number} is a {self.room_type} room.",
            )
        if not requires_lab and self.room_type == "lab":
            return (
                False,
                f"Lecture course cannot be scheduled in laboratory room {self.room_number}.",
            )
        return (True, "")

    def to_dict(self) -> dict[str, Any]:
        return {
            "room_number": self.room_number,
            "capacity": self.capacity,
            "room_type": self.room_type,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Classroom:
        return cls(
            room_number=str(data["room_number"]),
            capacity=int(data["capacity"]),
            room_type=str(data.get("room_type", "lecture")),
        )

"""Unit tests for the automatic TimetableScheduler and interval overlap rules."""

from __future__ import annotations

import unittest
from pathlib import Path

from src.classroom import Classroom
from src.course import Course
from src.instructor import Instructor
from src.scheduler import TimetableScheduler
from src.storage import DatabaseStorage
from src.timeslot import StudentSection, TimeSlot, intervals_overlap

SAMPLE_PATH = Path(__file__).resolve().parent.parent / "data" / "sample_data.json"


class TestScheduler(unittest.TestCase):
    def setUp(self) -> None:
        self.dataset, _ = DatabaseStorage.load_json_file(SAMPLE_PATH)

    def test_generate_valid_timetable_from_sample_data(self) -> None:
        """A complete, conflict-free, approved timetable is generated from valid data."""
        scheduler = TimetableScheduler(self.dataset)
        result = scheduler.generate()

        self.assertTrue(result.success, f"Expected success, got errors: {result.errors}")
        self.assertTrue(result.timetable.is_approved)
        self.assertEqual(result.timetable.validate_all(), [])

        expected_sessions = sum(c.weekly_sessions for c in self.dataset.courses.values())
        self.assertEqual(len(result.timetable.entries), expected_sessions)

        # Verify every multi-slot lab course got a 2-hour contiguous lab room slot.
        for entry in result.timetable.entries:
            course = self.dataset.courses[entry.course_code]
            room = self.dataset.classrooms[entry.room_number]
            section = self.dataset.sections[entry.section_id]
            self.assertGreaterEqual(room.capacity, section.student_count)
            if course.requires_lab:
                self.assertEqual(room.room_type, "lab")
                self.assertEqual(entry.end_minutes - entry.start_minutes, 60 * course.duration_slots)
            else:
                self.assertEqual(room.room_type, "lecture")

    def test_scheduler_fails_cleanly_when_no_lab_room_exists(self) -> None:
        """When a lab course has no lab room available, scheduler reports failure without approving."""
        ds = self.dataset
        ds.classrooms = {
            k: v for k, v in ds.classrooms.items() if v.room_type != "lab"
        }
        result = TimetableScheduler(ds).generate()

        self.assertFalse(result.success)
        self.assertFalse(result.timetable.is_approved)
        self.assertTrue(len(result.unscheduled_sessions) >= 1)
        self.assertTrue(any("SCDL-6A-1" in s for s in result.unscheduled_sessions))

    def test_scheduler_respects_instructor_availability(self) -> None:
        """Every scheduled session lies strictly inside its instructor's declared availability."""
        ds = self.dataset
        # Restrict INS-01 to Tuesday S1-S3 only (enough for 1 lecture + 2-slot lab).
        ds.courses["SCD-6A"].weekly_sessions = 1
        ds.instructors["INS-01"] = Instructor(
            instructor_id="INS-01",
            name="Dr. Ayesha Khan",
            available_slots={"Tuesday": ["S1", "S2", "S3"]},
        )
        result = TimetableScheduler(ds).generate()
        self.assertTrue(result.success, result.errors)

        ins1_entries = [e for e in result.timetable.entries if e.instructor_id == "INS-01"]
        self.assertEqual(len(ins1_entries), 2)
        for entry in ins1_entries:
            self.assertEqual(entry.day, "Tuesday")
            self.assertGreaterEqual(entry.start_minutes, 9 * 60)
            self.assertLessEqual(entry.end_minutes, 12 * 60)

    def test_partial_interval_overlap_detection(self) -> None:
        """Half-open interval helper detects partial overlaps and allows adjacent slots."""
        # 09:00-11:00 vs 10:00-11:00 -> overlap
        self.assertTrue(intervals_overlap(540, 660, 600, 660))
        # 09:00-10:00 vs 10:00-11:00 -> adjacent, no overlap
        self.assertFalse(intervals_overlap(540, 600, 600, 660))
        # 09:00-11:00 vs 09:30-10:30 -> contained, overlap
        self.assertTrue(intervals_overlap(540, 660, 570, 630))

    def test_invalid_reference_blocks_generation(self) -> None:
        """Dataset with a missing instructor reference fails validation before backtracking."""
        ds = self.dataset
        ds.courses["BAD-1"] = Course(
            course_code="BAD-1",
            title="Broken Course",
            weekly_sessions=1,
            instructor_id="INS-999",
            section_id="SE-6A",
        )
        result = TimetableScheduler(ds).generate()
        self.assertFalse(result.success)
        self.assertTrue(any("INS-999" in err for err in result.errors))

    def test_section_capacity_too_large_fails_cleanly(self) -> None:
        """A section larger than every classroom fails cleanly."""
        ds = self.dataset
        ds.sections["SE-HUGE"] = StudentSection("SE-HUGE", "Huge Cohort", 120)
        ds.courses["HUGE-1"] = Course(
            course_code="HUGE-1",
            title="Large Seminar",
            weekly_sessions=1,
            instructor_id="INS-02",
            section_id="SE-HUGE",
        )
        result = TimetableScheduler(ds).generate()
        self.assertFalse(result.success)
        self.assertIn("HUGE-1-1", result.unscheduled_sessions)


if __name__ == "__main__":
    unittest.main()

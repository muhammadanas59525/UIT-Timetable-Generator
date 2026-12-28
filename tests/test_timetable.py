"""Unit tests for Timetable validation, manual editing, SQLite storage, and CSV/PDF export."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from src.scheduler import TimetableScheduler
from src.storage import DatabaseStorage, TimetableExporter
from src.timetable import Timetable, TimetableEntry

SAMPLE_PATH = Path(__file__).resolve().parent.parent / "data" / "sample_data.json"


class TestTimetableValidationAndStorage(unittest.TestCase):
    def setUp(self) -> None:
        self.dataset, _ = DatabaseStorage.load_json_file(SAMPLE_PATH)
        self.timetable = Timetable(self.dataset, [], is_approved=False)

    def _entry(
        self,
        entry_id: str,
        course_code: str,
        instructor_id: str,
        section_id: str,
        room_number: str,
        day: str,
        start_min: int,
        end_min: int,
    ) -> TimetableEntry:
        return TimetableEntry(
            entry_id=entry_id,
            course_code=course_code,
            session_number=1,
            instructor_id=instructor_id,
            section_id=section_id,
            room_number=room_number,
            day=day,
            start_minutes=start_min,
            end_minutes=end_min,
        )

    def test_same_instructor_cannot_overlap(self) -> None:
        """Same instructor assigned to overlapping classes must be rejected."""
        e1 = self._entry("SCD-6A-1", "SCD-6A", "INS-01", "SE-6A", "R-101", "Monday", 540, 600)
        # Partially overlapping 2-hour lab with same instructor INS-01!
        e2 = self._entry("SCDL-6A-1", "SCDL-6A", "INS-01", "SE-6B", "Lab-1", "Monday", 540, 660)
        self.assertEqual(self.timetable.add_entry(e1), [])
        conflicts = self.timetable.add_entry(e2)
        types = {c.conflict_type for c in conflicts}
        self.assertIn("INSTRUCTOR_CONFLICT", types)

    def test_same_room_cannot_overlap(self) -> None:
        """Same classroom cannot host two overlapping classes."""
        e1 = self._entry("SCD-6A-1", "SCD-6A", "INS-01", "SE-6A", "R-101", "Monday", 540, 600)
        e2 = self._entry("AI-6B-1", "AI-6B", "INS-02", "SE-6B", "R-101", "Monday", 540, 600)
        self.assertEqual(self.timetable.add_entry(e1), [])
        conflicts = self.timetable.add_entry(e2)
        types = {c.conflict_type for c in conflicts}
        self.assertIn("ROOM_CONFLICT", types)

    def test_same_section_cannot_overlap(self) -> None:
        """Same student section cannot attend two overlapping classes."""
        e1 = self._entry("SCD-6A-1", "SCD-6A", "INS-01", "SE-6A", "R-101", "Monday", 540, 600)
        e2 = self._entry("COAL-6A-1", "COAL-6A", "INS-04", "SE-6A", "R-103", "Monday", 540, 600)
        self.assertEqual(self.timetable.add_entry(e1), [])
        conflicts = self.timetable.add_entry(e2)
        types = {c.conflict_type for c in conflicts}
        self.assertIn("SECTION_CONFLICT", types)

    def test_invalid_manual_edit_is_rejected_without_mutation(self) -> None:
        """Manual edit introducing a conflict is rejected and leaves original entry intact."""
        e1 = self._entry("SCD-6A-1", "SCD-6A", "INS-01", "SE-6A", "R-101", "Monday", 540, 600)
        e2 = self._entry("COAL-6A-1", "COAL-6A", "INS-04", "SE-6A", "R-103", "Monday", 600, 660)
        self.assertEqual(self.timetable.add_entry(e1), [])
        self.assertEqual(self.timetable.add_entry(e2), [])
        approved, _ = self.timetable.mark_approved()
        self.assertTrue(approved)

        # Try moving COAL-6A-1 into Monday 09:00-10:00 (same section + time as SCD-6A-1).
        ok, conflicts = self.timetable.apply_edit("COAL-6A-1", new_start_minutes=540, new_end_minutes=600)
        self.assertFalse(ok)
        self.assertTrue(any(c.conflict_type == "SECTION_CONFLICT" for c in conflicts))

        # Original entry must be unchanged!
        unchanged = self.timetable.get_entry("COAL-6A-1")
        assert unchanged is not None
        self.assertEqual(unchanged.start_minutes, 600)
        self.assertEqual(unchanged.end_minutes, 660)

    def test_insufficient_capacity_and_wrong_room_type_rejected(self) -> None:
        """Room capacity too small and lecture/lab room mismatch are both rejected."""
        # SE-6A has 42 students; R-102 has capacity 35.
        bad_cap = self._entry("SCD-6A-1", "SCD-6A", "INS-01", "SE-6A", "R-102", "Monday", 540, 600)
        cap_conflicts = self.timetable.validate_entry(bad_cap)
        self.assertTrue(any(c.conflict_type == "ROOM_CAPACITY" for c in cap_conflicts))

        # Lab course placed in lecture room R-101.
        bad_lab = self._entry("SCDL-6A-1", "SCDL-6A", "INS-01", "SE-6A", "R-101", "Monday", 540, 660)
        lab_conflicts = self.timetable.validate_entry(bad_lab)
        self.assertTrue(any(c.conflict_type == "ROOM_TYPE_MISMATCH" for c in lab_conflicts))

        # Lecture course placed in laboratory Lab-1.
        bad_lec = self._entry("AI-6B-1", "AI-6B", "INS-02", "SE-6B", "Lab-1", "Monday", 540, 600)
        lec_conflicts = self.timetable.validate_entry(bad_lec)
        self.assertTrue(any(c.conflict_type == "ROOM_TYPE_MISMATCH" for c in lec_conflicts))

    def test_invalid_timetable_cannot_be_marked_approved(self) -> None:
        """Loading conflict demo entries prevents approval and flags exact conflicts."""
        demo_entries = [TimetableEntry.from_dict(d) for d in self.dataset.conflict_demo_entries]
        tt = Timetable(self.dataset, demo_entries, is_approved=True)
        self.assertFalse(tt.is_approved)
        ok, conflicts = tt.mark_approved()
        self.assertFalse(ok)
        conflict_types = {c.conflict_type for c in conflicts}
        self.assertIn("ROOM_CONFLICT", conflict_types)
        self.assertIn("ROOM_TYPE_MISMATCH", conflict_types)
        self.assertIn("INSTRUCTOR_UNAVAILABLE", conflict_types)

    def test_sqlite_persistence_and_csv_pdf_export(self) -> None:
        """SQLite save/load round-trip preserves approved timetable; CSV & PDF exports create valid files."""
        generated = TimetableScheduler(self.dataset).generate()
        self.assertTrue(generated.success)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            db = DatabaseStorage(tmp_dir / "test.db")
            db.save_dataset(self.dataset)
            db.save_timetable(generated.timetable)

            loaded_ds = db.load_dataset()
            loaded_tt = db.load_timetable(loaded_ds)
            self.assertTrue(loaded_tt.is_approved)
            self.assertEqual(len(loaded_tt.entries), len(generated.timetable.entries))
            self.assertEqual(loaded_tt.validate_all(), [])

            csv_path = TimetableExporter.export_csv(loaded_tt, tmp_dir / "out.csv")
            pdf_path = TimetableExporter.export_pdf(loaded_tt, tmp_dir / "out.pdf")
            self.assertTrue(csv_path.exists())
            self.assertGreater(csv_path.stat().st_size, 100)
            self.assertTrue(pdf_path.exists())
            self.assertTrue(pdf_path.read_bytes().startswith(b"%PDF"))


if __name__ == "__main__":
    unittest.main()

"""Entry point for the Smart University Timetable Generator.

Usage:
    python3 -m src.main           # Launch Tkinter desktop GUI
    python3 src/main.py           # Also supported
    python3 -m src.main --demo    # Run headless CLI demo (generation, conflict check, exports)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Support running directly as `python3 src/main.py`.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.paths import default_export_dir
from src.scheduler import TimetableScheduler
from src.storage import DEFAULT_SAMPLE_PATH, DatabaseStorage, TimetableExporter
from src.timetable import Timetable, TimetableEntry


def run_cli_demo() -> int:
    print("=== Smart University Timetable Generator — Headless Demo ===")
    print("Student: M.Anas (24SP-019-SE) | CSE-301 Lab #12\n")

    dataset, _ = DatabaseStorage.load_json_file(DEFAULT_SAMPLE_PATH)
    result = TimetableScheduler(dataset).generate()
    print(f"1. Auto-Generation: success={result.success}, approved={result.timetable.is_approved}, "
          f"sessions={len(result.timetable.entries)}, backtracks={result.backtracks}")
    for entry in result.timetable.sorted_entries():
        print(
            f"   {entry.day:9s} {entry.time_label} | {entry.course_code:8s} | "
            f"{entry.room_number:5s} | {entry.instructor_id} | {entry.section_id}"
        )

    print("\n2. Conflict Detection Demo:")
    demo_entries = [TimetableEntry.from_dict(d) for d in dataset.conflict_demo_entries]
    bad_tt = Timetable(dataset, demo_entries, is_approved=True)
    conflicts = bad_tt.validate_all()
    print(f"   is_approved={bad_tt.is_approved} | conflicts_found={len(conflicts)}")
    for c in conflicts:
        print(f"   - {c}")

    export_dir = default_export_dir()
    csv_path = TimetableExporter.export_csv(result.timetable, export_dir / "demo_timetable.csv")
    pdf_path = TimetableExporter.export_pdf(result.timetable, export_dir / "demo_timetable.pdf")
    print(f"\n3. Exports Generated:\n   - CSV: {csv_path}\n   - PDF: {pdf_path}")
    return 0 if result.success else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Smart University Timetable Generator")
    parser.add_argument(
        "--demo",
        action="store_true",
        help="Run a headless generation, conflict detection, and CSV/PDF export demonstration.",
    )
    args = parser.parse_args()
    if args.demo:
        return run_cli_demo()

    from src.gui import launch_gui

    launch_gui()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

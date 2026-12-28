"""Constraint-based automatic weekly timetable generator."""

from __future__ import annotations

from dataclasses import dataclass, field

from .course import Course
from .timeslot import intervals_overlap
from .timetable import SchedulingDataset, Timetable, TimetableEntry


@dataclass
class SessionToken:
    """One unscheduled session instance expanded from a Course."""

    entry_id: str
    course: Course
    session_number: int


@dataclass
class ScheduleResult:
    """Outcome of running TimetableScheduler.generate()."""

    success: bool
    timetable: Timetable
    unscheduled_sessions: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    backtracks: int = 0


class TimetableScheduler:
    """Generates conflict-free timetables using MRV backtracking search."""

    def __init__(self, dataset: SchedulingDataset, max_steps: int = 50_000) -> None:
        self.dataset = dataset
        self.max_steps = max_steps
        self._steps = 0
        self._backtracks = 0

    def _expand_sessions(self) -> list[SessionToken]:
        tokens: list[SessionToken] = []
        # Schedule multi-slot lab courses and larger sections first for stability.
        ordered_courses = sorted(
            self.dataset.courses.values(),
            key=lambda c: (
                not c.requires_lab,
                -c.duration_slots,
                -(
                    self.dataset.sections[c.section_id].student_count
                    if c.section_id in self.dataset.sections
                    else 0
                ),
                -c.weekly_sessions,
                c.course_code,
            ),
        )
        for course in ordered_courses:
            for s_num in range(1, course.weekly_sessions + 1):
                tokens.append(
                    SessionToken(
                        entry_id=f"{course.course_code}-{s_num}",
                        course=course,
                        session_number=s_num,
                    )
                )
        return tokens

    def _contiguous_slot_windows(self, duration_slots: int) -> list[tuple[int, int, int]]:
        """Return (start_idx, start_minutes, end_minutes) for valid consecutive slot spans."""
        ordered = self.dataset.sorted_slots
        windows: list[tuple[int, int, int]] = []
        for idx in range(len(ordered) - duration_slots + 1):
            span = ordered[idx : idx + duration_slots]
            contiguous = all(
                span[i].end_minutes == span[i + 1].start_minutes for i in range(len(span) - 1)
            )
            if contiguous:
                windows.append((idx, span[0].start_minutes, span[-1].end_minutes))
        return windows

    def _build_domain(self, token: SessionToken) -> list[TimetableEntry]:
        course = token.course
        instructor = self.dataset.instructors[course.instructor_id]
        section = self.dataset.sections[course.section_id]
        slot_lookup = self.dataset.slot_lookup
        windows = self._contiguous_slot_windows(course.duration_slots)

        suitable_rooms = sorted(
            (
                room
                for room in self.dataset.classrooms.values()
                if room.can_host(section.student_count, course.requires_lab)[0]
            ),
            # Prefer tight-fit rooms so large rooms remain available for larger sections.
            key=lambda r: (r.capacity - section.student_count, r.room_number),
        )

        candidates: list[TimetableEntry] = []
        for day in self.dataset.working_days:
            for _, start_min, end_min in windows:
                if not instructor.is_available(day, start_min, end_min, slot_lookup):
                    continue
                for room in suitable_rooms:
                    candidates.append(
                        TimetableEntry(
                            entry_id=token.entry_id,
                            course_code=course.course_code,
                            session_number=token.session_number,
                            instructor_id=course.instructor_id,
                            section_id=course.section_id,
                            room_number=room.room_number,
                            day=day,
                            start_minutes=start_min,
                            end_minutes=end_min,
                        )
                    )
        return candidates

    @staticmethod
    def _conflicts_with_assigned(
        candidate: TimetableEntry, assigned: list[TimetableEntry]
    ) -> bool:
        for other in assigned:
            if candidate.day != other.day:
                continue
            if not intervals_overlap(
                candidate.start_minutes,
                candidate.end_minutes,
                other.start_minutes,
                other.end_minutes,
            ):
                continue
            if (
                candidate.instructor_id == other.instructor_id
                or candidate.room_number == other.room_number
                or candidate.section_id == other.section_id
            ):
                return True
        return False

    def _candidate_score(
        self,
        candidate: TimetableEntry,
        assigned: list[TimetableEntry],
        day_index: dict[str, int],
    ) -> tuple[int, int, int, int, str]:
        """Lower score is better: avoid same course on same day, balance section/day load."""
        same_course_same_day = sum(
            1
            for e in assigned
            if e.course_code == candidate.course_code and e.day == candidate.day
        )
        section_same_day = sum(
            1
            for e in assigned
            if e.section_id == candidate.section_id and e.day == candidate.day
        )
        # Mild preference to spread sessions across working days and morning slots.
        return (
            same_course_same_day,
            section_same_day,
            candidate.start_minutes,
            day_index.get(candidate.day, 0),
            candidate.room_number,
        )

    def generate(self) -> ScheduleResult:
        """Attempt to generate a complete, conflict-free weekly timetable."""
        ref_errors = self.dataset.validate_references()
        if ref_errors:
            return ScheduleResult(
                success=False,
                timetable=Timetable(self.dataset, [], is_approved=False),
                errors=ref_errors,
            )

        tokens = self._expand_sessions()
        domains: dict[str, list[TimetableEntry]] = {}
        empty_domains: list[str] = []
        for token in tokens:
            dom = self._build_domain(token)
            domains[token.entry_id] = dom
            if not dom:
                empty_domains.append(
                    f"{token.entry_id} ({token.course.title}): no valid day/time/room satisfies "
                    f"availability, room capacity, and room type."
                )

        if empty_domains:
            return ScheduleResult(
                success=False,
                timetable=Timetable(self.dataset, [], is_approved=False),
                unscheduled_sessions=[t.entry_id for t in tokens if not domains[t.entry_id]],
                errors=empty_domains,
            )

        self._steps = 0
        self._backtracks = 0
        day_index = {day: idx for idx, day in enumerate(self.dataset.working_days)}
        best_partial: list[TimetableEntry] = []

        def backtrack(remaining: list[SessionToken], assigned: list[TimetableEntry]) -> list[TimetableEntry] | None:
            nonlocal best_partial
            if len(assigned) > len(best_partial):
                best_partial = list(assigned)
            if not remaining:
                return list(assigned)

            self._steps += 1
            if self._steps > self.max_steps:
                return None

            # MRV: pick session with fewest currently consistent candidates.
            chosen_token: SessionToken | None = None
            chosen_options: list[TimetableEntry] = []
            for token in remaining:
                valid_opts = [
                    cand
                    for cand in domains[token.entry_id]
                    if not self._conflicts_with_assigned(cand, assigned)
                ]
                if not valid_opts:
                    return None
                if chosen_token is None or len(valid_opts) < len(chosen_options):
                    chosen_token = token
                    chosen_options = valid_opts
                    if len(chosen_options) == 1:
                        break

            assert chosen_token is not None
            chosen_options.sort(key=lambda c: self._candidate_score(c, assigned, day_index))
            next_remaining = [t for t in remaining if t.entry_id != chosen_token.entry_id]

            for option in chosen_options:
                assigned.append(option)
                result = backtrack(next_remaining, assigned)
                if result is not None:
                    return result
                assigned.pop()
                self._backtracks += 1
            return None

        solution = backtrack(tokens, [])
        if solution is not None:
            tt = Timetable(self.dataset, solution, is_approved=False)
            approved, conflicts = tt.mark_approved()
            if approved:
                return ScheduleResult(
                    success=True,
                    timetable=tt,
                    backtracks=self._backtracks,
                )
            return ScheduleResult(
                success=False,
                timetable=tt,
                errors=[str(c) for c in conflicts],
                backtracks=self._backtracks,
            )

        assigned_ids = {e.entry_id for e in best_partial}
        unscheduled = [t.entry_id for t in tokens if t.entry_id not in assigned_ids]
        partial_tt = Timetable(self.dataset, best_partial, is_approved=False)
        return ScheduleResult(
            success=False,
            timetable=partial_tt,
            unscheduled_sessions=unscheduled,
            errors=[
                "Could not schedule all sessions without conflicts. "
                f"Unscheduled ({len(unscheduled)}): {', '.join(unscheduled)}. "
                "Try expanding instructor availability, adding rooms, or adding time slots."
            ],
            backtracks=self._backtracks,
        )

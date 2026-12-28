"""Google Gemini free API integration for the AI Timetable Assistant.

Safety Boundary (AI Correctness Rule):
- Gemini ONLY translates natural-language requests into structured JSON edit proposals.
- This module NEVER mutates the timetable automatically.
- Every AI proposal is checked against schema rules and `Timetable.validate_edit()`
  before it can be shown as valid or applied after explicit user confirmation.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any

from .paths import app_dir
from .timeslot import format_minutes
from .timetable import Conflict, Timetable, TimetableEntry

try:
    from dotenv import load_dotenv

    load_dotenv(app_dir() / ".env")
    load_dotenv()
except ImportError:
    pass

DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


@dataclass
class AIProposal:
    """Validated result of an AI natural-language edit request."""

    request_text: str
    action: str  # "edit_entry" | "clarify" | "cannot_fulfill" | "error"
    is_valid: bool
    entry_id: str | None = None
    before_entry: TimetableEntry | None = None
    after_entry: TimetableEntry | None = None
    conflicts: list[Conflict] = field(default_factory=list)
    reasoning: str = ""
    ambiguity_note: str = ""
    raw_proposal: dict[str, Any] = field(default_factory=dict)
    error_message: str = ""
    model_used: str = ""

    def summary_diff(self) -> str:
        """Return a concise human-readable before/after comparison."""
        if not self.before_entry or not self.after_entry:
            return self.reasoning or self.error_message or "No edit proposed."
        changes: list[str] = []
        b, a = self.before_entry, self.after_entry
        if b.day != a.day:
            changes.append(f"Day: {b.day} → {a.day}")
        if (b.start_minutes, b.end_minutes) != (a.start_minutes, a.end_minutes):
            changes.append(f"Time: {b.time_label} → {a.time_label}")
        if b.room_number != a.room_number:
            changes.append(f"Room: {b.room_number} → {a.room_number}")
        if b.instructor_id != a.instructor_id:
            changes.append(f"Instructor: {b.instructor_id} → {a.instructor_id}")
        if not changes:
            return f"No change proposed for {b.entry_id}."
        return f"Entry {b.entry_id} ({b.course_code}, {b.section_id}): " + " | ".join(changes)


class GeminiTimetableAssistant:
    """Natural-language timetable edit assistant powered by Google Gemini free API."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        timeout_seconds: int = 30,
    ) -> None:
        self.api_key = (api_key if api_key is not None else os.getenv("GEMINI_API_KEY", "")).strip()
        raw_model = (model if model is not None else os.getenv("GEMINI_MODEL", DEFAULT_GEMINI_MODEL)).strip()
        self.model = raw_model.removeprefix("models/") or DEFAULT_GEMINI_MODEL
        self.timeout_seconds = timeout_seconds

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _build_prompt(self, user_request: str, timetable: Timetable) -> str:
        ds = timetable.dataset
        slot_lines = [
            f"- {s.slot_id}: {s.start_time}–{s.end_time} ({s.start_minutes}–{s.end_minutes} mins)"
            for s in ds.sorted_slots
        ]
        room_lines = [
            f"- {r.room_number}: capacity={r.capacity}, type={r.room_type}"
            for r in ds.classrooms.values()
        ]
        inst_lines = [
            f"- {i.instructor_id}: {i.name}, available={json.dumps(i.available_slots)}"
            for i in ds.instructors.values()
        ]
        course_lines = [
            f"- {c.course_code}: {c.title}, section={c.section_id}, instructor={c.instructor_id}, "
            f"requires_lab={c.requires_lab}, duration_slots={c.duration_slots}"
            for c in ds.courses.values()
        ]
        entry_lines = [
            f"- entry_id={e.entry_id} | course={e.course_code} | section={e.section_id} | "
            f"instructor={e.instructor_id} | room={e.room_number} | day={e.day} | time={e.time_label} "
            f"({e.start_minutes}–{e.end_minutes})"
            for e in timetable.sorted_entries()
        ]

        return (
            "You are an AI Timetable Assistant for a university scheduling desktop app.\n"
            "Your ONLY job is to interpret the user's natural-language edit request and return "
            "a single JSON object proposing a structured change to ONE timetable entry.\n"
            "The application's deterministic validator will strictly verify ALL constraints after you respond.\n\n"
            "STRICT RULES:\n"
            "1. Respond with valid JSON ONLY — no markdown fences or extra prose.\n"
            "2. Use exact IDs from the lists below (never invent entry_id, day, slot_id, room_number, or instructor_id).\n"
            "3. Prefer conflict-free slots/rooms matching instructor availability, capacity, and room type.\n"
            "4. If the request is ambiguous (e.g., multiple courses match without specifying which session/section), "
            "either choose the best candidate and mention alternatives in ambiguity_note, OR return action='clarify'.\n"
            "5. If the user asks something impossible or unrelated to editing the timetable, return action='cannot_fulfill'.\n"
            "6. For fields that should stay unchanged, keep the entry's current value or set them to null.\n\n"
            f"WORKING DAYS: {json.dumps(ds.working_days)}\n\n"
            "TIME SLOTS:\n" + "\n".join(slot_lines) + "\n\n"
            "CLASSROOMS:\n" + "\n".join(room_lines) + "\n\n"
            "INSTRUCTORS:\n" + "\n".join(inst_lines) + "\n\n"
            "COURSES:\n" + "\n".join(course_lines) + "\n\n"
            "CURRENT TIMETABLE ENTRIES:\n" + ("\n".join(entry_lines) if entry_lines else "(empty)") + "\n\n"
            "EXPECTED JSON SCHEMA:\n"
            "{\n"
            '  "action": "edit_entry" | "clarify" | "cannot_fulfill",\n'
            '  "entry_id": "string or null",\n'
            '  "new_day": "string or null",\n'
            '  "new_slot_id": "string (starting slot_id) or null",\n'
            '  "new_room_number": "string or null",\n'
            '  "new_instructor_id": "string or null",\n'
            '  "reasoning": "brief explanation of your suggestion",\n'
            '  "ambiguity_note": "optional note if multiple entries could match"\n'
            "}\n\n"
            f"USER REQUEST: {user_request.strip()}\n"
        )

    @staticmethod
    def _extract_json_object(raw_text: str) -> dict[str, Any]:
        text = raw_text.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:json)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ValueError("Gemini response did not contain a valid JSON object.")
        parsed = json.loads(text[start : end + 1])
        if not isinstance(parsed, dict):
            raise ValueError("Gemini JSON response must be an object.")
        return parsed

    def _call_gemini(self, prompt: str) -> str:
        url = f"{GEMINI_API_BASE}/{self.model}:generateContent?key={self.api_key}"
        payload = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
            },
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            try:
                err_msg = json.loads(detail).get("error", {}).get("message", detail)
            except json.JSONDecodeError:
                err_msg = detail
            if exc.code in (401, 403):
                raise RuntimeError(f"Gemini API authentication failed (HTTP {exc.code}): {err_msg}") from exc
            if exc.code == 429:
                raise RuntimeError(f"Gemini free-tier quota or rate limit exceeded (HTTP 429): {err_msg}") from exc
            raise RuntimeError(f"Gemini API error (HTTP {exc.code}): {err_msg}") from exc
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Network error contacting Gemini API: {exc.reason}") from exc

        candidates = body.get("candidates") or []
        if not candidates:
            raise RuntimeError("Gemini API returned no candidate responses.")
        parts = candidates[0].get("content", {}).get("parts") or []
        text = "".join(
            p.get("text", "")
            for p in parts
            if isinstance(p, dict) and not p.get("thought")
        ).strip()
        if not text:
            raise RuntimeError("Gemini API returned an empty response.")
        return text

    def validate_raw_proposal(
        self,
        raw_proposal: dict[str, Any],
        timetable: Timetable,
        request_text: str,
    ) -> AIProposal:
        """Strictly validate a parsed JSON proposal against schema & hard constraints."""
        action = str(raw_proposal.get("action", "")).strip()
        reasoning = str(raw_proposal.get("reasoning", "")).strip()
        ambiguity_note = str(raw_proposal.get("ambiguity_note", "")).strip()

        if action in ("clarify", "cannot_fulfill"):
            return AIProposal(
                request_text=request_text,
                action=action,
                is_valid=False,
                reasoning=reasoning or "Please provide more details about which class to change.",
                ambiguity_note=ambiguity_note,
                raw_proposal=raw_proposal,
                model_used=self.model,
            )

        if action != "edit_entry":
            return AIProposal(
                request_text=request_text,
                action="error",
                is_valid=False,
                reasoning=reasoning,
                raw_proposal=raw_proposal,
                error_message=f"Unsupported AI proposal action '{action}'. Expected 'edit_entry'.",
                model_used=self.model,
            )

        entry_id = raw_proposal.get("entry_id")
        if not entry_id or not isinstance(entry_id, str):
            return AIProposal(
                request_text=request_text,
                action="error",
                is_valid=False,
                reasoning=reasoning,
                raw_proposal=raw_proposal,
                error_message="AI proposal is missing a valid 'entry_id'.",
                model_used=self.model,
            )

        entry_id = entry_id.strip()
        existing = timetable.get_entry(entry_id)
        if existing is None:
            return AIProposal(
                request_text=request_text,
                action="edit_entry",
                is_valid=False,
                entry_id=entry_id,
                conflicts=[
                    Conflict(
                        "ENTRY_NOT_FOUND",
                        f"AI referenced unknown timetable entry '{entry_id}'.",
                        [entry_id],
                    )
                ],
                reasoning=reasoning,
                raw_proposal=raw_proposal,
                error_message=f"Unknown entry_id '{entry_id}' returned by AI.",
                model_used=self.model,
            )

        ds = timetable.dataset
        new_day = raw_proposal.get("new_day")
        new_day = str(new_day).strip() if new_day not in (None, "") else existing.day

        new_room = raw_proposal.get("new_room_number")
        new_room = str(new_room).strip() if new_room not in (None, "") else existing.room_number

        new_instructor = raw_proposal.get("new_instructor_id")
        new_instructor = (
            str(new_instructor).strip()
            if new_instructor not in (None, "")
            else existing.instructor_id
        )

        new_start = existing.start_minutes
        new_end = existing.end_minutes
        new_slot_id = raw_proposal.get("new_slot_id")
        if new_slot_id not in (None, ""):
            slot_id = str(new_slot_id).strip()
            ordered_slots = ds.sorted_slots
            slot_idx = next((idx for idx, s in enumerate(ordered_slots) if s.slot_id == slot_id), None)
            if slot_idx is None:
                return AIProposal(
                    request_text=request_text,
                    action="edit_entry",
                    is_valid=False,
                    entry_id=entry_id,
                    before_entry=existing.clone(),
                    conflicts=[
                        Conflict(
                            "INVALID_SLOT_ID",
                            f"AI referenced unknown time slot '{slot_id}'.",
                            [entry_id],
                        )
                    ],
                    reasoning=reasoning,
                    raw_proposal=raw_proposal,
                    error_message=f"Unknown slot ID '{slot_id}' returned by AI.",
                    model_used=self.model,
                )
            course = ds.courses.get(existing.course_code)
            duration_slots = course.duration_slots if course else 1
            if slot_idx + duration_slots > len(ordered_slots):
                return AIProposal(
                    request_text=request_text,
                    action="edit_entry",
                    is_valid=False,
                    entry_id=entry_id,
                    before_entry=existing.clone(),
                    conflicts=[
                        Conflict(
                            "INVALID_TIME_RANGE",
                            f"Starting at {slot_id} ({ordered_slots[slot_idx].start_time}) does not leave "
                            f"{duration_slots} consecutive slot(s) for {existing.course_code}.",
                            [entry_id],
                        )
                    ],
                    reasoning=reasoning,
                    raw_proposal=raw_proposal,
                    error_message="Proposed slot cannot fit multi-slot session duration.",
                    model_used=self.model,
                )
            span = ordered_slots[slot_idx : slot_idx + duration_slots]
            if not all(span[i].end_minutes == span[i + 1].start_minutes for i in range(len(span) - 1)):
                return AIProposal(
                    request_text=request_text,
                    action="edit_entry",
                    is_valid=False,
                    entry_id=entry_id,
                    before_entry=existing.clone(),
                    conflicts=[
                        Conflict(
                            "INVALID_TIME_RANGE",
                            f"Slots starting at {slot_id} are not contiguous for a {duration_slots}-slot session.",
                            [entry_id],
                        )
                    ],
                    reasoning=reasoning,
                    raw_proposal=raw_proposal,
                    error_message="Non-contiguous slots cannot host this multi-slot session.",
                    model_used=self.model,
                )
            new_start = span[0].start_minutes
            new_end = span[-1].end_minutes

        proposed_entry, conflicts = timetable.validate_edit(
            entry_id,
            new_day=new_day,
            new_start_minutes=new_start,
            new_end_minutes=new_end,
            new_room_number=new_room,
            new_instructor_id=new_instructor,
        )
        return AIProposal(
            request_text=request_text,
            action="edit_entry",
            is_valid=bool(proposed_entry is not None and not conflicts),
            entry_id=entry_id,
            before_entry=existing.clone(),
            after_entry=proposed_entry,
            conflicts=conflicts,
            reasoning=reasoning,
            ambiguity_note=ambiguity_note,
            raw_proposal=raw_proposal,
            model_used=self.model,
            error_message=(
                ""
                if not conflicts
                else f"Proposal rejected by validator: {len(conflicts)} conflict(s) detected."
            ),
        )

    def propose_edit(self, user_request: str, timetable: Timetable) -> AIProposal:
        """Send a natural-language request to Google Gemini and validate its proposal."""
        cleaned = user_request.strip()
        if not cleaned:
            return AIProposal(
                request_text=user_request,
                action="error",
                is_valid=False,
                error_message="Please enter a natural-language scheduling request.",
                model_used=self.model,
            )
        if not timetable.entries:
            return AIProposal(
                request_text=cleaned,
                action="error",
                is_valid=False,
                error_message="Generate or load a timetable first before requesting AI edits.",
                model_used=self.model,
            )
        if not self.is_configured:
            return AIProposal(
                request_text=cleaned,
                action="error",
                is_valid=False,
                error_message=(
                    "GEMINI_API_KEY is not configured. Copy .env.example to .env, add your free "
                    "Google Gemini API key from Google AI Studio, or enter it in the AI Assistant tab."
                ),
                model_used=self.model,
            )

        prompt = self._build_prompt(cleaned, timetable)
        try:
            raw_text = self._call_gemini(prompt)
            raw_proposal = self._extract_json_object(raw_text)
        except Exception as exc:
            return AIProposal(
                request_text=cleaned,
                action="error",
                is_valid=False,
                error_message=str(exc),
                model_used=self.model,
            )

        return self.validate_raw_proposal(raw_proposal, timetable, cleaned)

    @staticmethod
    def apply_proposal(proposal: AIProposal, timetable: Timetable) -> tuple[bool, list[Conflict]]:
        """Re-validate and apply an approved AI proposal. Never applies invalid proposals."""
        if proposal.action != "edit_entry" or not proposal.is_valid or proposal.after_entry is None:
            return (
                False,
                proposal.conflicts
                or [
                    Conflict(
                        "INVALID_AI_PROPOSAL",
                        proposal.error_message or "AI proposal cannot be applied because it is not valid.",
                        [proposal.entry_id] if proposal.entry_id else [],
                    )
                ],
            )
        a = proposal.after_entry
        return timetable.apply_edit(
            a.entry_id,
            new_day=a.day,
            new_start_minutes=a.start_minutes,
            new_end_minutes=a.end_minutes,
            new_room_number=a.room_number,
            new_instructor_id=a.instructor_id,
        )


def describe_entry(entry: TimetableEntry) -> str:
    return (
        f"{entry.entry_id} | {entry.course_code} | {entry.section_id} | "
        f"{entry.instructor_id} | {entry.room_number} | "
        f"{entry.day} {format_minutes(entry.start_minutes)}–{format_minutes(entry.end_minutes)}"
    )

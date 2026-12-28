"""Unit tests verifying AI Timetable Assistant schema parsing and mandatory validation gate."""

from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from src.ai_assistant import GeminiTimetableAssistant
from src.storage import DatabaseStorage
from src.timetable import Timetable, TimetableEntry

SAMPLE_PATH = Path(__file__).resolve().parent.parent / "data" / "sample_data.json"


class TestAIAssistantSafetyGate(unittest.TestCase):
    def setUp(self) -> None:
        self.dataset, _ = DatabaseStorage.load_json_file(SAMPLE_PATH)
        self.tt = Timetable(
            self.dataset,
            [
                TimetableEntry("SCD-6A-1", "SCD-6A", 1, "INS-01", "SE-6A", "R-101", "Monday", 540, 600),
                TimetableEntry("COAL-6A-1", "COAL-6A", 1, "INS-04", "SE-6A", "R-103", "Tuesday", 540, 600),
            ],
            is_approved=True,
        )
        self.assistant = GeminiTimetableAssistant(api_key="dummy-key-for-unit-test")

    def test_valid_ai_proposal_is_reviewable_and_not_auto_applied(self) -> None:
        """Valid proposal passes validation but NEVER mutates timetable until explicitly applied."""
        raw = {
            "action": "edit_entry",
            "entry_id": "SCD-6A-1",
            "new_day": "Wednesday",
            "new_slot_id": "S2",
            "new_room_number": "R-101",
            "new_instructor_id": "INS-01",
            "reasoning": "Wednesday 10:00–11:00 is free and INS-01 is available.",
        }
        with patch.object(self.assistant, "_call_gemini", return_value=json.dumps(raw)):
            proposal = self.assistant.propose_edit("Move SCD lecture to Wednesday 10am", self.tt)

        self.assertTrue(proposal.is_valid)
        self.assertEqual(proposal.conflicts, [])
        # Original timetable must NOT be silently overwritten!
        self.assertEqual(self.tt.get_entry("SCD-6A-1").day, "Monday")

        # Only after explicit confirmation does it apply.
        ok, conflicts = self.assistant.apply_proposal(proposal, self.tt)
        self.assertTrue(ok)
        self.assertEqual(conflicts, [])
        self.assertEqual(self.tt.get_entry("SCD-6A-1").day, "Wednesday")
        self.assertEqual(self.tt.get_entry("SCD-6A-1").start_minutes, 600)

    def test_conflicting_ai_proposal_is_blocked_by_validator(self) -> None:
        """Even if Gemini suggests a double-booked slot, our validator rejects it."""
        bad_raw = {
            "action": "edit_entry",
            "entry_id": "SCD-6A-1",
            "new_day": "Tuesday",
            "new_slot_id": "S1",  # Overlaps COAL-6A-1 for section SE-6A!
            "new_room_number": "R-103",  # Also overlaps room R-103!
            "new_instructor_id": "INS-01",
            "reasoning": "Tuesday morning slot.",
        }
        proposal = self.assistant.validate_raw_proposal(bad_raw, self.tt, "Move SCD to Tuesday morning")
        self.assertFalse(proposal.is_valid)
        types = {c.conflict_type for c in proposal.conflicts}
        self.assertIn("SECTION_CONFLICT", types)
        self.assertIn("ROOM_CONFLICT", types)

        ok, _ = self.assistant.apply_proposal(proposal, self.tt)
        self.assertFalse(ok)
        self.assertEqual(self.tt.get_entry("SCD-6A-1").day, "Monday")

    def test_hallucinated_slot_and_entry_ids_are_rejected(self) -> None:
        """Hallucinated IDs from an LLM are safely rejected."""
        bad_slot = {
            "action": "edit_entry",
            "entry_id": "SCD-6A-1",
            "new_day": "Tuesday",
            "new_slot_id": "S99",
        }
        p1 = self.assistant.validate_raw_proposal(bad_slot, self.tt, "test")
        self.assertFalse(p1.is_valid)
        self.assertTrue(any(c.conflict_type == "INVALID_SLOT_ID" for c in p1.conflicts))

        bad_entry = {
            "action": "edit_entry",
            "entry_id": "FAKE-101-1",
            "new_day": "Tuesday",
            "new_slot_id": "S2",
        }
        p2 = self.assistant.validate_raw_proposal(bad_entry, self.tt, "test")
        self.assertFalse(p2.is_valid)
        self.assertTrue(any(c.conflict_type == "ENTRY_NOT_FOUND" for c in p2.conflicts))

    def test_missing_api_key_reports_clear_error(self) -> None:
        """Assistant without GEMINI_API_KEY fails cleanly with setup instructions."""
        unconfigured = GeminiTimetableAssistant(api_key="")
        proposal = unconfigured.propose_edit("Move SCD to Friday", self.tt)
        self.assertFalse(proposal.is_valid)
        self.assertEqual(proposal.action, "error")
        self.assertIn("GEMINI_API_KEY", proposal.error_message)

    def test_model_default_prefix_and_request_payload(self) -> None:
        """Default model is gemini-3.5-flash-lite, strips models/ prefix, and skips thought parts."""
        self.assertEqual(self.assistant.model, "gemini-3.5-flash-lite")
        prefixed = GeminiTimetableAssistant(api_key="k", model="models/gemini-3.5-flash-lite")
        self.assertEqual(prefixed.model, "gemini-3.5-flash-lite")

        captured = {}

        class DummyResp:
            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps(
                    {
                        "candidates": [
                            {
                                "content": {
                                    "parts": [
                                        {"thought": True, "text": "thinking..."},
                                        {"text": '{"action": "clarify", "reasoning": "ok"}'},
                                    ]
                                }
                            }
                        ]
                    }
                ).encode("utf-8")

        def fake_urlopen(req, timeout=30):
            captured["url"] = req.full_url
            captured["body"] = json.loads(req.data.decode("utf-8"))
            return DummyResp()

        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            text = prefixed._call_gemini("hello")

        self.assertIn("models/gemini-3.5-flash-lite:generateContent", captured["url"])
        self.assertEqual(captured["body"]["contents"][0]["role"], "user")
        self.assertNotIn("temperature", captured["body"]["generationConfig"])
        self.assertEqual(json.loads(text)["action"], "clarify")


if __name__ == "__main__":
    unittest.main()

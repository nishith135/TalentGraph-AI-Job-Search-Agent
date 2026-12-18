import unittest

from agents.tailoring_agent import _parse_tailoring_response, _sanitize_text


class TailoringHardeningTests(unittest.TestCase):
    def test_parser_normalizes_object_and_ignores_malformed_entries(self) -> None:
        raw = '''```json
[
  {"tailored_summary": "Python profile", "tailored_bullets": ["Built APIs", 7]},
  "not an object",
  {"tailored_summary": 42, "skill_gaps": "django"}
]
```'''

        parsed = _parse_tailoring_response(raw)

        self.assertEqual(len(parsed), 3)
        self.assertEqual(parsed[0].tailored_bullets, ["Built APIs"])
        self.assertEqual(parsed[1].tailored_summary, "")
        self.assertEqual(parsed[2].skill_gaps, [])

    def test_parser_returns_empty_for_non_json_output(self) -> None:
        self.assertEqual(_parse_tailoring_response("not json"), [])

    def test_sanitizer_removes_forbidden_skill_phrases(self) -> None:
        text = "Python is supported. Experience with Node.js is required."

        self.assertEqual(
            _sanitize_text(text, ["node.js"]),
            "Python is supported.",
        )


if __name__ == "__main__":
    unittest.main()

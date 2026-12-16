import io
import unittest
from contextlib import redirect_stdout
from datetime import datetime, timezone
from unittest.mock import patch

import alumni
from interview_monitor.sources import Item


class AlumniTests(unittest.TestCase):
    @patch("alumni.time.sleep")
    @patch("alumni.public_results")
    def test_search_and_report(self, search, sleep):
        row = dict(title="Alex Doe - Founder at Example Labs | Bio",
                   description="Dallas startup. Stanford University and Jesuit Dallas graduate.",
                   url="https://example.org/bio")
        search.return_value = [row, dict(row, description="Stanford University in Boston")]
        leads = list(alumni.discover("fake"))
        self.assertEqual({r["school"] for r in leads}, set(alumni.SCHOOLS))
        self.assertEqual(len(leads), 4)
        item = Item("0", "Interview with Alex Doe", "https://example.org/interview",
                    "apple", published=datetime.now(timezone.utc))
        transcript = ("Host: I made a terrible mistake with my first business.\n"
                      "Alex Doe: We grew because we listened to our first customers.")
        output = io.StringIO()
        with patch("alumni.crawl", return_value=([item], 1, [], 0)) as crawl, redirect_stdout(output):
            alumni.report(leads, {item.url: transcript}, 10)
        crawl.assert_called_once()
        person = crawl.call_args.args[0].executives[0]
        self.assertEqual(person.company_match, "require")
        self.assertEqual(person.company, "Example Labs")
        self.assertIn("Transcript line 2", output.getvalue())
        self.assertNotIn("terrible mistake", output.getvalue())
        self.assertIn("Subject: Internship at Example Labs", output.getvalue())

    def test_summary_is_not_a_quote(self):
        person = alumni.Executive("0", "Alex Doe")
        item = Item("0", "Title", "https://example.org", "apple",
                    summary="Alex explains how the team found its first 100 customers.")
        notes = list(alumni.highlights(person, item))
        self.assertIn("Description excerpt", notes[0])

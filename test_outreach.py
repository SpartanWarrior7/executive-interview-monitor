import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from interview_monitor.config import Executive
from interview_monitor.sources import Item, YouTubeSource
from outreach import pick, render

NOW = datetime.now(timezone.utc)


def video(days=1, **kwargs):
    return Item("alex", "Building a startup", "https://www.youtube.com/watch?v=abc",
                "youtube", published=NOW - timedelta(days=days), **kwargs)


class OutreachTests(unittest.TestCase):
    def test_window(self):
        good = video(365)
        undated = video()
        undated.published = None
        invalid = [undated, video(-1), video(366), video(slop=True)]
        self.assertIsNone(pick(invalid, NOW))
        self.assertIs(pick(invalid + [good], NOW), good)

    @patch("interview_monitor.sources._fetch", return_value=(
        b'{"items":[{"id":"abc","statistics":{"viewCount":"4200"},'
        b'"contentDetails":{"duration":"PT13M"}}]}'))
    def test_views(self, fetch):
        hit = video()
        YouTubeSource("test")._attach_durations([hit])
        self.assertIn("statistics", fetch.call_args.args[0])
        self.assertEqual(hit.duration_seconds, 780)
        self.assertEqual(hit.view_count, 4200)
        self.assertIs(pick([video(score=10), video(view_count=12), hit], NOW), hit)

    def test_review(self):
        hit = video(score=7, summary='Host: "We started with three customers."')
        self.assertIs(pick([video(score=5), hit], NOW), hit)
        person = Executive("alex", "Alex Doe", "Acme")
        notes, draft = render(person, hit, "Sam", "I code.").split("Subject:")
        self.assertIn("three customers", notes)
        self.assertNotIn("three customers", draft)
        self.assertIn("Hi Alex,", draft)
        self.assertNotIn("Subject:", render(person, None, "", ""))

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
        b'{"items":[{"id":"abc","statistics":{"viewCount":"142000"},'
        b'"contentDetails":{"duration":"PT13M"}}]}'))
    def test_views(self, fetch):
        hit = video()
        YouTubeSource("test")._attach_durations([hit])
        self.assertIn("statistics", fetch.call_args.args[0])
        self.assertEqual(hit.duration_seconds, 780)
        self.assertEqual(hit.view_count, 142000)
        self.assertIs(pick([video(score=10), video(view_count=12), hit], NOW), hit)

    def test_prominent_media(self):
        clip = video(view_count=900, score=9)
        popular = video(view_count=200000, score=7)
        podcast = video(publisher="How I Built This with Guy Raz", score=8)
        podcast.media_type = "podcast"
        article = video(publisher="Bloomberg Technology", score=8)
        article.media_type = "article"
        for item in (podcast, article):
            self.assertIs(pick([clip, popular, item], NOW), item)
        self.assertIs(pick([clip, popular], NOW), popular)
        local = video(publisher="Dallas Founders", score=10)
        self.assertIs(pick([popular, local], NOW, ["dallas founders"]), local)

    def test_review(self):
        hit = video(score=7, summary='Host: "We started with three customers."')
        self.assertIs(pick([video(score=5), hit], NOW), hit)
        person = Executive("alex", "Alex Doe", "Acme")
        notes, draft = render(person, hit, "Sam", "I code.").split("Subject:")
        self.assertIn("three customers", notes)
        self.assertNotIn("three customers", draft)
        self.assertIn("Hi Alex,", draft)
        self.assertNotIn("Subject:", render(person, None, "", ""))

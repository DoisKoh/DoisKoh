import hashlib
import json
import shutil
import tempfile
import unittest
from datetime import date
from pathlib import Path
from typing import Any
from unittest.mock import patch

from scripts.refresh_chart import ROOT
from scripts.refresh_task_horizon import (
    DATA,
    DOWNLOAD,
    IMAGE,
    SUITE,
    TABLE,
    publish,
    refresh,
    source_from_feed,
)

REPORT = "https://metr.org/blog/2026-11-20-q4-2026-capability-update/"
FIGURE = "https://metr.org/assets/images/q4-2026-capability-update/1dfa453dcd603b2d.json"
PUBLISHED = date(2026, 11, 20)


def feed(link: str = FIGURE, *, date_header: str = "Fri, 20 Nov 2026 00:00:00 -0800") -> bytes:
    return f"""<rss xmlns:content="http://purl.org/rss/1.0/modules/content/">
    <channel><item><link>{REPORT}</link><pubDate>{date_header}</pubDate>
    <content:encoded><![CDATA[<a download="{DOWNLOAD}" href="{link}">Data</a>]]></content:encoded>
    </item></channel></rss>""".encode()


class TaskHorizonTests(unittest.TestCase):
    def test_feed_extracts_hashed_figure_without_scraping_the_article(self) -> None:
        self.assertEqual(
            source_from_feed(feed(), None),
            {"published": PUBLISHED.isoformat(), "report": REPORT, "figure": FIGURE},
        )
        self.assertIsNone(source_from_feed(feed(), date(2026, 11, 21)))
        with self.assertRaisesRegex(ValueError, "compatible"):
            source_from_feed(feed("https://another.example/data.json"), None)
        with self.assertRaisesRegex(ValueError, "compatible"):
            source_from_feed(feed().replace(DOWNLOAD.encode(), b"other.json"), None)

    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        assets = self.root / "assets"
        assets.mkdir()
        self.files = [self.root / "README.md", assets / DATA, assets / IMAGE, assets / TABLE]
        shutil.copy(ROOT / "assets/intelligence-vs-cost.png", self.files[2])
        self.files[0].write_text(
            "<!-- task-horizon-updated -->original<!-- /task-horizon-updated -->"
        )
        self.current: dict[str, Any] = {
            "published": PUBLISHED.isoformat(),
            "report": REPORT,
            "figure": FIGURE,
            "suite": SUITE,
            "fetched_at": "2026-11-24T07:00:00+00:00",
            "models": [
                {
                    "model": model,
                    "released": f"2026-09-{day:02}",
                    "frontier": True,
                    "horizon_minutes": horizon,
                    "horizon_minutes_low_80": horizon / 2,
                    "horizon_minutes_high_80": horizon * 2,
                }
                for day, model, horizon in [(1, "GPT-1", 50), (2, "Claude 1", 60), (3, "GPT-2", 70)]
            ],
            "sha256": hashlib.sha256(self.files[2].read_bytes()).hexdigest(),
        }
        self.files[1].write_text(json.dumps(self.current))
        self.files[3].write_text("Original text table\n")
        self.original = [path.read_bytes() for path in self.files]

    def assert_unchanged(self) -> None:
        self.assertEqual([path.read_bytes() for path in self.files], self.original)

    def upstream_figure(self) -> bytes:
        return json.dumps(
            {
                "chart": "th_trends/separate_task_sets_p80",
                "panels": [
                    {
                        "y": {"label": "80% time horizon", "unit": "minutes"},
                        "tables": [
                            {
                                "name": "models",
                                "rows": [
                                    {"series": self.current["suite"], **r}
                                    for r in self.current["models"]
                                ],
                            }
                        ],
                    }
                ],
            }
        ).encode()

    def test_same_observations_leave_the_chart_and_caption_untouched(self) -> None:
        with patch(
            "scripts.refresh_task_horizon.download", side_effect=[feed(), self.upstream_figure()]
        ) as request:
            refresh(self.root)
        self.assertEqual(request.call_count, 2)
        self.assert_unchanged()

    def test_invalid_result_and_network_failure_preserve_the_bundle(self) -> None:
        cases = (
            OSError("source unavailable"),
            b"{}",
            self.upstream_figure().replace(b'"horizon_minutes": 50', b'"horizon_minutes": 1e99'),
        )
        for result in cases:
            with (
                self.subTest(result=type(result)),
                patch("scripts.refresh_task_horizon.download", side_effect=[feed(), result]),
                self.assertRaises((OSError, ValueError)),
            ):
                refresh(self.root)
            self.assert_unchanged()

    def test_partial_refresh_cannot_drop_a_model_from_the_same_report(self) -> None:
        self.current["models"].pop(0)
        with (
            patch(
                "scripts.refresh_task_horizon.download",
                side_effect=[feed(), self.upstream_figure()],
            ),
            self.assertRaisesRegex(ValueError, "omitted previously published models"),
        ):
            refresh(self.root)
        self.assert_unchanged()

    def test_successful_refresh_publishes_source_date_and_model(self) -> None:
        self.current["models"].append(
            {
                **self.current["models"][-1],
                "model": "New model",
                "released": "2026-11-23",
            }
        )
        with patch(
            "scripts.refresh_task_horizon.download",
            side_effect=[
                feed(date_header="Tue, 24 Nov 2026 00:00:00 -0800"),
                self.upstream_figure(),
            ],
        ):
            refresh(self.root)
        self.assertIn("Data updated 2026-11-24.", self.files[0].read_text())
        self.assertIn("New model", self.files[1].read_text())
        self.assertIn(f"](assets/{TABLE})", self.files[0].read_text())
        self.assertIn("mostly estimated human task times", self.files[0].read_text())
        self.assertIn("short TH1.1 tasks", self.files[0].read_text())
        self.assertIn("latest is 1.2 hours (New model)", self.files[0].read_text())
        self.assertIn("| New model | 2026-11-23 | 70.0 | 35.0–140.0 |", self.files[3].read_text())
        self.assertNotEqual(self.files[2].read_bytes(), self.original[2])

    def test_publish_updates_only_the_horizon_caption(self) -> None:
        capture = self.root / "capture"
        capture.mkdir()
        (capture / IMAGE).write_bytes(self.original[2])
        (capture / DATA).write_text(json.dumps(self.current))
        aa_stamp = "<!-- chart-updated -->_Captured: 2026-11-28 UTC_<!-- /chart-updated -->"
        self.files[0].write_text(self.files[0].read_text() + "\n" + aa_stamp)
        publish(capture, self.root)
        self.assertIn(f"Data updated {PUBLISHED}.", self.files[0].read_text())
        self.assertTrue(self.files[0].read_text().endswith(aa_stamp))

    def test_partial_artifact_cannot_replace_a_published_bundle(self) -> None:
        capture = self.root / "capture"
        capture.mkdir()
        (capture / IMAGE).write_bytes(self.original[2])
        self.current["models"].pop(0)
        (capture / DATA).write_text(json.dumps(self.current))
        with self.assertRaisesRegex(ValueError, "omitted previously published models"):
            publish(capture, self.root)
        self.assert_unchanged()

    def test_publish_rejects_regressions_and_checksum_mismatch(self) -> None:
        capture = self.root / "capture"
        capture.mkdir()
        (capture / IMAGE).write_bytes(self.original[2])
        cases = (
            ({"published": "2026-11-19"}, "predates"),
            ({"models": self.current["models"][:-1]}, "predates"),
            ({"fetched_at": "2026-11-23T07:00:00+00:00"}, "predates"),
            ({"sha256": "0" * 64}, "checksum"),
        )
        for change, message in cases:
            with self.subTest(change=change.keys()), self.assertRaisesRegex(ValueError, message):
                (capture / DATA).write_text(json.dumps({**self.current, **change}))
                publish(capture, self.root)
            self.assert_unchanged()


if __name__ == "__main__":
    unittest.main()

import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

from scripts.prepare_chart_publication import prepare_publication
from scripts.refresh_chart import CHARTS, ROOT
from scripts.refresh_task_horizon import DATA, IMAGE, TABLE

AA_FILES = (*CHARTS, "captured.json")
METR_FILES = (DATA, IMAGE, TABLE)


class PrepareChartPublicationTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        base = Path(directory.name)
        self.root = base / "profile"
        self.aa = base / "aa-artifact"
        self.metr = base / "metr-artifact"
        assets = self.root / "assets"
        assets.mkdir(parents=True)
        self.aa.mkdir()
        self.metr.mkdir()
        shutil.copyfile(ROOT / "README.md", self.root / "README.md")
        for filename in (*AA_FILES, *METR_FILES):
            shutil.copyfile(ROOT / "assets" / filename, assets / filename)
        for artifact, filenames in ((self.aa, AA_FILES), (self.metr, METR_FILES)):
            for filename in filenames:
                shutil.copyfile(assets / filename, artifact / filename)

        self.readme = self.root / "README.md"
        self.assets = assets

        aa_metadata = json.loads((self.aa / "captured.json").read_text())
        aa_metadata["captured_at"] = "2040-01-01T05:00:00+00:00"
        (self.aa / "captured.json").write_text(json.dumps(aa_metadata))
        metadata = json.loads((self.metr / DATA).read_text())
        metadata.update(published="2026-11-20", fetched_at="2026-11-22T05:00:00+00:00")
        metadata["models"] = [
            {
                "model": model,
                "released": day,
                "frontier": True,
                "horizon_minutes": minutes,
                "horizon_minutes_low_80": 20.0,
                "horizon_minutes_high_80": 400.0,
            }
            for model, day, minutes in (
                ("First", "2026-09-01", 40.0),
                ("Last", "2026-09-02", 180.0),
            )
        ]
        (assets / DATA).write_text(json.dumps(metadata))
        (self.metr / DATA).write_text(json.dumps(metadata))
        self.assertTrue(prepare_publication(None, self.metr, self.root))
        self.original = self.readme.read_text()
        metadata["models"][-1]["horizon_minutes"] = 190.0
        metadata["fetched_at"] = "2026-11-23T05:00:00+00:00"
        (self.metr / DATA).write_text(json.dumps(metadata))
        self.original_metr = {file: (assets / file).read_bytes() for file in METR_FILES}

    def test_invalid_metr_bundle_leaves_aa_ready_for_commit(self) -> None:
        (self.metr / IMAGE).write_bytes(b"bad PNG")
        with (
            patch("scripts.prepare_chart_publication.traceback.print_exc"),
            redirect_stdout(StringIO()) as log,
        ):
            self.assertFalse(prepare_publication(self.aa, self.metr, self.root))
        self.assertIn("::error::METR artifact", log.getvalue())
        self.assertIn("Captured: 2040-01-01 UTC", self.readme.read_text())
        self.assertIn("3.0 hours (Last)", self.readme.read_text())
        for filename in METR_FILES:
            self.assertEqual((self.assets / filename).read_bytes(), self.original_metr[filename])

    def test_missing_aa_bundle_leaves_metr_ready_for_commit(self) -> None:
        (self.aa / "captured.json").unlink()
        with (
            patch("scripts.prepare_chart_publication.traceback.print_exc"),
            redirect_stdout(StringIO()) as log,
        ):
            self.assertFalse(prepare_publication(self.aa, self.metr, self.root))
        self.assertIn("::error::Artificial Analysis artifact", log.getvalue())
        self.assertIn("3.2 hours (Last)", self.readme.read_text())
        self.assertIn("| Last | 2026-09-02 | 190.0 |", (self.assets / TABLE).read_text())
        for filename in AA_FILES:
            self.assertEqual(
                (self.assets / filename).read_bytes(), (ROOT / "assets" / filename).read_bytes()
            )

    def test_both_valid_bundles_keep_both_readme_updates(self) -> None:
        self.assertTrue(prepare_publication(self.aa, self.metr, self.root))
        readme = self.readme.read_text()
        self.assertIn("Captured: 2040-01-01 UTC", readme)
        self.assertIn("3.2 hours (Last)", readme)

    def test_a_failed_download_can_be_omitted(self) -> None:
        self.assertTrue(prepare_publication(None, self.metr, self.root))
        self.assertIn("3.2 hours (Last)", self.readme.read_text())
        self.assertIn(self.original.split("<!-- chart-updated -->")[1], self.readme.read_text())


if __name__ == "__main__":
    unittest.main()

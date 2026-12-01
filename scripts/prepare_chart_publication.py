"""Apply each validated chart bundle in isolation before the workflow commits."""

import os
import shutil
import tempfile
import traceback
from collections.abc import Callable
from pathlib import Path

from scripts.refresh_chart import CHARTS, ROOT
from scripts.refresh_chart import publish as publish_aa
from scripts.refresh_task_horizon import DATA, IMAGE, TABLE
from scripts.refresh_task_horizon import publish as publish_metr


def prepare_bundle(
    artifact: Path,
    root: Path,
    publish: Callable[[Path, Path], None],
    filenames: tuple[str, ...],
    source: str,
) -> bool:
    paths = [Path("README.md"), *(Path("assets") / name for name in filenames)]
    with tempfile.TemporaryDirectory(prefix="chart-publication-") as temporary:
        staged = Path(temporary)
        (staged / "assets").mkdir()
        try:
            for path in paths:
                shutil.copyfile(root / path, staged / path)
            publish(artifact, staged)
        except Exception:
            print(f"::error::{source} artifact could not be prepared for publication", flush=True)
            traceback.print_exc()
            return False
        for path in paths:
            shutil.copyfile(staged / path, root / path)
    return True


def prepare_publication(aa: Path | None, metr: Path | None, root: Path = ROOT) -> bool:
    aa_ok = aa is None or prepare_bundle(
        aa, root, publish_aa, (*CHARTS, "captured.json"), "Artificial Analysis"
    )
    metr_ok = metr is None or prepare_bundle(metr, root, publish_metr, (IMAGE, DATA, TABLE), "METR")
    return aa_ok and metr_ok


if __name__ == "__main__":
    aa = os.environ.get("AA_ARTIFACT")
    metr = os.environ.get("METR_ARTIFACT")
    # A rejected artifact leaves successful changes ready for the workflow to commit.
    raise SystemExit(
        0 if prepare_publication(Path(aa) if aa else None, Path(metr) if metr else None) else 2
    )

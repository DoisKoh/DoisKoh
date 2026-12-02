"""Refresh the profile's 80% task horizon from METR's published figure data."""

import argparse
import hashlib
import json
import re
import subprocess
import xml.etree.ElementTree as ET
from collections.abc import Sequence
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, TypedDict
from urllib.parse import urljoin

from scripts.refresh_chart import ROOT, validate_png

FEED = "https://metr.org/feed.xml"
DOWNLOAD = "th-trends-separate-task-sets-p80.json"
SUITE = "TH2 (Verifiable)"
IMAGE = "task-horizon.png"
DATA = "task-horizon.json"
TABLE = "task-horizon.md"
STAMP = re.compile(r"<!-- task-horizon-updated -->.*?<!-- /task-horizon-updated -->", re.DOTALL)
REPORT_URL = re.compile(r"https://metr\.org/blog/\d{4}-\d{1,2}-\d{1,2}-[a-z0-9-]+/")
ASSET_URL = re.compile(r"https://metr\.org/assets/images/[a-z0-9-]+/[a-z0-9-]+\.json")
ENCODED = "{http://purl.org/rss/1.0/modules/content/}encoded"


def download(url: str, limit: int) -> bytes:
    return subprocess.run(
        [
            "curl",
            "--disable",
            "--fail",
            "--silent",
            "--show-error",
            "--proto",
            "=https",
            "--max-time",
            "25",
            "--max-filesize",
            str(limit),
            "--user-agent",
            "DoisKoh-profile-chart (+https://github.com/DoisKoh/DoisKoh)",
            url,
        ],
        check=True,
        stdout=subprocess.PIPE,
        timeout=30,
    ).stdout


class FigureLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "a" and attributes.get("download") == DOWNLOAD:
            self.links.append(urljoin(FEED, attributes.get("href") or ""))


def iso_date(value: Any) -> date:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("Expected an ISO date")
    return date.fromisoformat(value)


def source_from_feed(feed: bytes, since: date | None) -> dict[str, str] | None:
    root = ET.fromstring(feed)
    items = root.findall("./channel/item")
    if root.tag != "rss" or not items:
        raise ValueError("METR RSS feed has no items")

    reports = []
    for item in items:
        report_url = item.findtext("link", "")
        if not REPORT_URL.fullmatch(report_url):
            continue
        report_date = parsedate_to_datetime(item.findtext("pubDate", "")).date()
        if since is not None and report_date < since:
            continue
        body = item.findtext(ENCODED, "")
        if DOWNLOAD not in body and not report_url.endswith("-capability-update/"):
            continue
        parser = FigureLinks()
        parser.feed(body)
        reports.append((report_date, report_url, parser.links))

    if not reports:
        return None
    report_date, report_url, links = max(reports)
    if len(set(links)) != 1 or not ASSET_URL.fullmatch(links[0]):
        raise ValueError(f"Expected a compatible 80% horizon JSON link in {report_url}")
    return {"published": report_date.isoformat(), "report": report_url, "figure": links[0]}


class Model(TypedDict):
    model: str
    released: str
    frontier: bool
    horizon_minutes: float
    horizon_minutes_low_80: float
    horizon_minutes_high_80: float


def checked_minutes(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("Expected a numeric task horizon in minutes")
    if not 0.001 <= value <= 10_000_000:
        raise ValueError("Task horizon outside plausible range")
    return float(value)


def checked_rows(rows: object, published: date) -> list[Model]:
    if not isinstance(rows, list) or not 2 <= len(rows) <= 500:
        raise ValueError("Expected at least two models in the TH2 verifiable series")
    seen: set[str] = set()
    clean: list[Model] = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Expected a model row")
        model = row.get("model")
        released = iso_date(row.get("released"))
        frontier = row.get("frontier")
        horizon = checked_minutes(row.get("horizon_minutes"))
        low = checked_minutes(row.get("horizon_minutes_low_80"))
        high = checked_minutes(row.get("horizon_minutes_high_80"))
        if (
            not isinstance(model, str)
            or not model.strip()
            or len(model) > 120
            or not model.isprintable()
            or model in seen
            or not date(2018, 1, 1) <= released <= published
            or type(frontier) is not bool
            or not low <= horizon <= high
        ):
            raise ValueError(f"Invalid TH2 model data for {model!r}")
        seen.add(model)
        clean.append(
            {
                "model": model,
                "released": released.isoformat(),
                "frontier": frontier,
                "horizon_minutes": horizon,
                "horizon_minutes_low_80": low,
                "horizon_minutes_high_80": high,
            }
        )
    if len({row["released"] for row in clean}) < 2 or not any(row["frontier"] for row in clean):
        raise ValueError("TH2 series must span multiple dates and contain a frontier model")
    return sorted(clean, key=lambda row: (row["released"], row["model"]))


def figure_rows(data: bytes, published: date) -> list[Model]:
    figure = json.loads(data)
    if not isinstance(figure, dict) or figure.get("chart") != "th_trends/separate_task_sets_p80":
        raise ValueError("Expected METR's per-suite 80% horizon figure")
    tables = [
        table["rows"]
        for panel in figure["panels"]
        if panel["y"]["label"] == "80% time horizon" and panel["y"]["unit"] == "minutes"
        for table in panel["tables"]
        if table["name"] == "models"
    ]
    if len(tables) != 1 or not isinstance(tables[0], list):
        raise ValueError("Expected one 80% horizon model table")
    return checked_rows([row for row in tables[0] if row["series"] == SUITE], published)


def checked_bundle(folder: Path) -> tuple[dict[str, Any], bytes]:
    metadata = json.loads((folder / DATA).read_bytes())
    published = iso_date(metadata["published"])
    fetched = datetime.fromisoformat(metadata["fetched_at"])
    if (
        not REPORT_URL.fullmatch(metadata["report"])
        or not ASSET_URL.fullmatch(metadata["figure"])
        or fetched.utcoffset() != UTC.utcoffset(fetched)
        or not published <= fetched.date() <= datetime.now(UTC).date()
        or metadata["suite"] != SUITE
        or checked_rows(metadata["models"], published) != metadata["models"]
    ):
        raise ValueError("Invalid task-horizon snapshot")
    chart = (folder / IMAGE).read_bytes()
    validate_png(chart)
    if hashlib.sha256(chart).hexdigest() != metadata["sha256"]:
        raise ValueError("Task-horizon image checksum mismatch")
    return metadata, chart


def require_fresh(next_snapshot: dict[str, Any], current: dict[str, Any]) -> None:
    if (
        next_snapshot["published"] < current["published"]
        or next_snapshot["models"][-1]["released"] < current["models"][-1]["released"]
        or datetime.fromisoformat(next_snapshot["fetched_at"])
        < datetime.fromisoformat(current["fetched_at"])
    ):
        raise ValueError("METR report or newest model predates the published chart")

    if next_snapshot["report"] == current["report"]:
        previous = {(row["model"], row["released"]) for row in current["models"]}
        present = {(row["model"], row["released"]) for row in next_snapshot["models"]}
        missing = ", ".join(f"{name} ({released})" for name, released in sorted(previous - present))
        if missing:
            raise ValueError(f"METR report omitted previously published models: {missing}")


def markdown_text(value: str) -> str:
    return re.sub(r"([\\`*_\[\]|~])", r"\\\1", escape(value, quote=False))


def point_summary(row: Model) -> str:
    minutes = row["horizon_minutes"]
    if minutes < 1:
        duration = f"{minutes * 60:.2g} seconds"
    elif minutes < 60:
        duration = f"{minutes:.2g} minutes"
    else:
        duration = f"{minutes / 60:.1f} hours"
    return f"{duration} ({markdown_text(row['model'])})"


def model_table(models: list[Model], report: str, published: str) -> str:
    lines = [
        "# AI Task Horizon by model",
        "",
        "Estimates and 80% confidence intervals are in minutes of human task time.",
        f"[METR report]({report}) · Data updated {published}.",
        "",
        "| Model | Release date | Estimate (min) | 80% confidence interval (min) |",
        "| --- | --- | ---: | ---: |",
    ]
    for row in models:
        estimate = row["horizon_minutes"]
        low, high = row["horizon_minutes_low_80"], row["horizon_minutes_high_80"]
        lines.append(
            f"| {markdown_text(row['model'])} | {row['released']} | {estimate} | {low}–{high} |"
        )
    return "\n".join(lines) + "\n"


def write_bundle(root: Path, snapshot: dict[str, Any], chart: bytes) -> None:
    readme = root / "README.md"
    previous = readme.read_text()
    if len(STAMP.findall(previous)) != 1:
        raise ValueError("README must contain exactly one task-horizon caption marker")
    models: list[Model] = snapshot["models"]
    report = snapshot["report"]
    published = snapshot["published"]
    highest = max(models, key=lambda row: row["horizon_minutes"])
    caption = (
        f"[METR]({report}) estimates human task duration at 80% AI success from model runs "
        "on verifiable TH2 tasks. METR uses mostly estimated human task times and includes short "
        "TH1.1 tasks to constrain the fit. "
        f"Data updated {published}."
    )
    summary = (
        f"The earliest estimate is {point_summary(models[0])} and the latest is "
        f"{point_summary(models[-1])}. The highest is {point_summary(highest)}. "
        f"[Model estimates and confidence intervals](assets/{TABLE})."
    )
    updated = STAMP.sub(
        lambda _: (
            f"<!-- task-horizon-updated -->\n\n{caption}\n\n{summary}\n\n"
            "<!-- /task-horizon-updated -->"
        ),
        previous,
    )
    validate_png(chart)
    assets = root / "assets"
    (assets / IMAGE).write_bytes(chart)
    (assets / DATA).write_text(json.dumps(snapshot, indent=2) + "\n")
    (assets / TABLE).write_text(model_table(models, report, published))
    readme.write_text(updated)


def publish(capture: Path, root: Path = ROOT) -> None:
    snapshot, chart = checked_bundle(capture)
    current, _ = checked_bundle(root / "assets")
    require_fresh(snapshot, current)
    write_bundle(root, snapshot, chart)


def refresh(root: Path = ROOT) -> None:
    assets = root / "assets"
    current = checked_bundle(assets)[0] if (assets / DATA).exists() else None
    since = iso_date(current["published"]) if current is not None else None
    source = source_from_feed(download(FEED, 8 * 1024 * 1024), since)
    if source is None:
        if current is None:
            raise ValueError("No compatible METR report in the feed")
        print(f"No newer compatible METR report; data remains at {current['published']}")
        return

    published = iso_date(source["published"])
    if published > datetime.now(UTC).date():
        raise ValueError("METR report has a future publication date")
    models = figure_rows(download(source["figure"], 512 * 1024), published)
    snapshot: dict[str, Any] = {**source, "suite": SUITE, "models": models}
    if current is not None and all(current[key] == value for key, value in snapshot.items()):
        print(f"METR data unchanged since {published}")
        return
    snapshot["fetched_at"] = datetime.now(UTC).isoformat()
    if current is not None:
        require_fresh(snapshot, current)

    from scripts.render_task_horizon import render

    chart = render(models)
    snapshot["sha256"] = hashlib.sha256(chart).hexdigest()
    write_bundle(root, snapshot, chart)
    print(f"Updated task horizon from {source['report']} ({published})")


def main(argv: Sequence[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", type=Path, help="Publish a validated capture bundle")
    args = parser.parse_args(argv)
    if args.publish:
        publish(args.publish)
    else:
        refresh()


if __name__ == "__main__":
    main()

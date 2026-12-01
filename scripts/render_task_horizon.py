"""Draw the METR task-horizon chart in the profile's chart style."""

from datetime import date
from io import BytesIO

import matplotlib as mpl
from matplotlib import dates, ticker
from matplotlib.axes import Axes
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from scripts.refresh_task_horizon import Model

EPOCH = date(1970, 1, 1).toordinal()
COLORS = {"Anthropic": "#b75436", "OpenAI": "#252a35", "Other": "#3671a9"}


def maker(name: str) -> str:
    if name.startswith("Claude "):
        return "Anthropic"
    if name.startswith(("GPT-", "o1", "o3", "o4")):
        return "OpenAI"
    return "Other"


def plot_date(day: str) -> int:
    return date.fromisoformat(day).toordinal() - EPOCH


def render(models: list[Model]) -> bytes:
    with mpl.rc_context(
        {
            "text.usetex": False,
            "text.parse_math": False,
            "font.family": "DejaVu Sans",
            "font.size": 16,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.edgecolor": "#c8ccd4",
            "axes.labelcolor": "#333944",
            "date.epoch": "1970-01-01T00:00:00",
            "xtick.color": "#49515e",
            "ytick.color": "#49515e",
        }
    ):
        figure = Figure(figsize=(11.2, 6.4), dpi=220, facecolor="white")
        FigureCanvasAgg(figure)
        axes = figure.add_axes((0.145, 0.174, 0.815, 0.590))
        frontier = [row for row in models if row["frontier"]]
        axes.plot(
            [plot_date(row["released"]) for row in frontier],
            [row["horizon_minutes"] / 60 for row in frontier],
            color="#626b77",
            linestyle=":",
            linewidth=1.8,
            label="METR frontier",
        )

        for label, color in COLORS.items():
            rows = [row for row in models if maker(row["model"]) == label]
            if rows:
                plot_models(axes, rows, label, color)

        axes.set_yscale("log")
        axes.yaxis.set_major_locator(ticker.LogLocator(base=2, numticks=9))
        axes.yaxis.set_major_formatter(ticker.FuncFormatter(format_duration))
        axes.yaxis.set_minor_locator(ticker.NullLocator())
        axes.yaxis.grid(color="#e6e9ee", linewidth=0.8)
        axes.set_axisbelow(True)
        locator = dates.AutoDateLocator(minticks=4, maxticks=5)  # type: ignore[no-untyped-call]
        axes.xaxis.set_major_locator(locator)
        formatter = dates.DateFormatter("%b %Y")  # type: ignore[no-untyped-call]
        axes.xaxis.set_major_formatter(formatter)
        axes.set_xlabel("Model release date", labelpad=12)
        axes.set_ylabel("Human task duration", labelpad=10)
        axes.margins(x=0.08, y=0.08)
        axes.legend(
            loc="lower left",
            bbox_to_anchor=(-0.01, 1.025),
            ncol=4,
            frameon=False,
            borderaxespad=0,
            fontsize=14,
        )
        figure.text(0.035, 0.93, "AI Task Horizon", family="DejaVu Serif", size=28, color="#20232a")
        figure.text(
            0.035,
            0.87,
            "80% success · METR Time Horizon 2 (verifiable tasks)",
            size=16,
            color="#49515e",
        )
        figure.text(
            0.035,
            0.036,
            "Each dot is a model. Bars show 80% confidence intervals.",
            size=12,
            color="#49515e",
        )
        figure.text(0.96, 0.036, "Data: METR", size=12, color="#49515e", ha="right")
        output = BytesIO()
        figure.savefig(output, format="png", metadata={"Software": "DoisKoh profile charts"})
        return output.getvalue()


def plot_models(axes: Axes, rows: list[Model], label: str, color: str) -> None:
    minutes = [row["horizon_minutes"] for row in rows]
    axes.errorbar(
        [plot_date(row["released"]) for row in rows],
        [value / 60 for value in minutes],
        yerr=[
            [
                (value - row["horizon_minutes_low_80"]) / 60
                for value, row in zip(minutes, rows, strict=True)
            ],
            [
                (row["horizon_minutes_high_80"] - value) / 60
                for value, row in zip(minutes, rows, strict=True)
            ],
        ],
        fmt="o",
        color=color,
        elinewidth=1.05,
        capsize=3,
        markersize=6,
        label=label,
        zorder=3,
    )


def format_duration(hours: float, _: int | None = None) -> str:
    if hours < 1 / 60:
        return f"{hours * 3600:g} s"
    if hours < 1:
        return f"{hours * 60:g} m"
    return f"{hours:g} h"

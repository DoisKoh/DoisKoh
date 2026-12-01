# Profile charts

The profile displays Artificial Analysis' native **Intelligence Index vs. Cost per
Task** and **Capability Index Comparison** image exports. The first retains its
logarithmic USD task-cost axis and Pareto line. The second compares ranks among
the selected models across all six capability indexes. Both retain the source's
default model selection, reasoning settings, and attribution. We do not
recalculate scores or substitute token pricing for task cost.

Source: <https://artificialanalysis.ai/#intelligence-index-vs-cost-per-task-chart>.
Capability source: <https://artificialanalysis.ai/#capability-index-comparison-chart>.
Chart sharing guidance: <https://artificialanalysis.ai/brand-kit>.

## AI Task Horizon

The first chart shows METR's 80% task horizon for the **TH2 (Verifiable)**
series. A point is the estimated human task duration at which a model succeeds
80% of the time. The horizontal axis is model release date. The dotted line
connects METR's frontier points and the bars show the published 80% confidence
intervals. METR included TH1.1 tasks under ten minutes to constrain the fit.
Most TH2 human task durations are researchers' estimates. The current source is [METR's November 2026 capability update,
figure 28](https://metr.org/blog/2026-11-20-q4-2026-capability-update/#80-time-horizon).
The profile chart redraws attributed numeric results from
[METR's figure JSON](https://metr.org/assets/images/q4-2026-capability-update/1dfa453dcd603b2d.json).

The workflow checks the [METR RSS feed](https://metr.org/feed.xml) on Mondays at
06:17 Singapore time and on manual and pull request runs. The feed includes
METR's own figure download links. The script makes one feed request and at most
one figure request per check. METR publishes capability results periodically
without a fixed cadence. The README date is the publication date of the
selected report. The [retired TH1.1 series](https://metr.org/time-horizons/)
used a different suite. Review a future change in metric or download format
before adopting it.

`assets/task-horizon.json` stores the selected model rows, source URLs, publication
and retrieval times, and chart checksum. The same snapshot generates the
README summary and `assets/task-horizon.md`, which lists every model, release
date, estimate and confidence interval in text. The script validates the task suite, dates,
durations, and confidence intervals before rendering. Publication checks the
bundle again against the current `main` snapshot. An invalid download,
corrupt bundle, or older report, model, or retrieval time fails the job.
An update to the same report must retain every published model and release
date. If METR intentionally removes or renames one, confirm the correction
with the source and update the snapshot through a PR. When METR has
no new compatible results, the chart and date stay as published. A newer
capability-update post without the expected figure link fails with the report
URL so the maintainer can inspect the source.

## Daily refresh

The `Refresh AI charts` GitHub Actions workflow runs daily at 22:17 UTC
(06:17 Singapore time). GitHub may delay scheduled jobs. You can also run it from
the repository's Actions tab using **Run workflow** on `main`.

It uses `agent-browser` 0.26.0 to click each chart's **Download chart as image**
button in a fresh browser session. It checks for plotted models, the dotted
Pareto path, logarithmic task-cost labels, all six capability columns, loaded
fonts, and complete PNGs of the expected size. The browser session closes on
success or failure. A failed capture leaves both published images and their date
unchanged; failures appear in Actions. The date below the charts lets visitors
judge freshness.

The workflow allows up to three attempts, each with a fresh session, for transient
source-page loading failures. Exhausted attempts fail the job without publishing.
Timeout logs include font, plotted-model, Pareto-path, and axis readiness details.

`assets/captured.json` records the actual capture time, the Intelligence Index
version read from the source page, and both image checksums. Publication validates
the entire bundle before updating anything. Retrying publication of an old
artifact retains its actual capture date instead of falsely reporting a new one.
Publication also skips bundles older than the currently published capture, so an
old job retry cannot roll the profile back after a newer refresh succeeds.

The two capture jobs have read-only repository permissions and no stored checkout
credentials. A source failure leaves its capture job red and the other source's
capture can proceed. A separate publishing job downloads and validates each
successful bundle independently. It commits the valid chart files and README
captions, then reports any download or validation failure in Actions. The index version remains in `assets/captured.json`. It
checks out the latest `main` and uses a normal push, so concurrent changes cannot
be overwritten. Pull request runs verify and capture a preview artifact; they
never publish.

Dois explicitly authorized daily generated chart and capture-metadata updates
without a PR for this task. This exception applies only to those generated
updates. Changes to the script, workflow, profile copy, or other files still go
through reviewed PRs. No API key or extra service is required.

GitHub can disable scheduled workflows in public repositories after 60 days of
inactivity. Check Actions if the displayed capture date falls behind; re-enable
the workflow if needed.

## Local work

Use a dedicated git worktree. Install Python 3.12+, `uv`, `actionlint` 1.7.12, Node
24, and `agent-browser` 0.26.0. Load the browser guide before using it:

```sh
agent-browser skills get core --full
agent-browser install
make check
make refresh
```

`make check` runs Ruff lint and formatting, mypy in strict mode, unit tests, and
workflow validation. `make refresh` checks METR and performs the Artificial
Analysis browser capture. To refresh just the first chart, run
`uv run --locked python -m scripts.refresh_task_horizon`. Inspect the PNGs in
`assets/` before opening a PR. If the site changes its
chart markup, labels, export dimensions, or default display settings, fix and
review the capture checks instead of publishing an unverified replacement.

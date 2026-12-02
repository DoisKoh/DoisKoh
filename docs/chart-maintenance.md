# Archived profile charts

The Artificial Analysis chart exports, capture metadata, and refresh script are
archived in this repository. The profile used the native image exports with
their source defaults and attribution. The former daily workflow captured the
charts, verified the bundle, and updated the README's capture date.

- [Intelligence Index vs. Cost per Task](https://artificialanalysis.ai/#intelligence-index-vs-cost-per-task-chart)
- [Capability Index Comparison](https://artificialanalysis.ai/#capability-index-comparison-chart)
- [Artificial Analysis chart sharing guidance](https://artificialanalysis.ai/brand-kit)

Changes go through a pull request. The `Verify profile` workflow runs the
repository checks on pull requests. Use a dedicated git worktree with Python
3.12+, `uv`, and `actionlint` 1.7.12 to run the same checks locally.

```sh
make check
```

The checks cover Ruff lint and formatting, strict mypy, unit tests, and workflow
validation.

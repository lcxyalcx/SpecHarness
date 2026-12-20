# SpecHarness

English | [简体中文](README.zh-CN.md)

SpecHarness is an open-source coding workspace that runs locally and connects to your own model APIs. A small model drafts changes, and a large model reviews selected edits or takes over complex steps.

An independent agent turns your requirements into tests. Once they pass, SpecHarness uses the change, test results and your preference to decide when to probe for missed cases. The delivery report shows what triggered extra checks and which tests passed before and after a fix.

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/specharness-replay.png">
  <img alt="Offline replay from reading the tests to correcting triple(n) and running the suite" src="assets/specharness-demo.webp" width="100%">
</picture>

*In this offline demo, the reviewer keeps `double(n)` and changes the multiplier in `triple(n)` from 2 to 3.*

## Quick start

Install [uv](https://docs.astral.sh/uv/) and run the latest workspace from source.

```sh
git clone https://github.com/lcxyalcx/SpecHarness.git
cd SpecHarness
uv sync --locked --python 3.11
uv run --locked specharness
```

Open the [local workspace](http://127.0.0.1:18765/) and choose **Chat → Offline demo**. No API key is required for the demo.

## Use your own project

Connect two Chat Completions models in **Model settings**. Start a new chat, choose **Attach project**, select a trusted folder and describe your task. Open **Outputs → Checks** for the delivery report.

Tests execute project code on your machine. Model providers may receive prompts, file contents and tool results. Live calls can incur charges.

## Documentation

- [User guide](docs/guide.md) — model setup, permissions, CLI and API
- [Workspace tour](docs/tour.md) — follow a change from routing to verification
- [Adaptive checks and paired evaluation](docs/adaptive-study.md) — compare four strategies on 50 tasks offline or run a live pilot with your models

## License

[MIT](LICENSE) · [Third-party notices](NOTICE)

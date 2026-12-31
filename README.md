# WindyHarness 0.3.0-beta.2 · Public prerelease

[Start here](00-START.html) · [简体中文](README.zh-CN.md) · [Codex 快速接入](docs/first-project.zh-CN.md) · [Protocol](PROTOCOL.md) · [Feedback](FEEDBACK.md)

Keep project evidence, counterexamples and checkpoints together. Resume a project in another chat and find downstream decisions affected by a changed file. Offline by default, with a Chinese workbench and a scriptable CLI.

**中文体验包**　[下载 ZIP](https://github.com/BabelCytus/WindyHarness/releases/download/v0.3.0-beta.2/WindyHarness-0.3.0-beta.2-Trial.zip) · [20 页中文教程](https://github.com/BabelCytus/WindyHarness/releases/download/v0.3.0-beta.2/WindyHarness-0.3.0-beta.2-zh-CN.pdf) · [中文上手指南](README.zh-CN.md)

Extract the trial and open `WH-Trial/00-先读我.html` to explore a fictional garden project in your browser, even without Python. To run the tools, extract the enclosed **WindyHarness-0.3.0-beta.2.zip** or [get the standalone kit](https://github.com/BabelCytus/WindyHarness/releases/download/v0.3.0-beta.2/WindyHarness-0.3.0-beta.2.zip). [All downloads and checksums](https://github.com/BabelCytus/WindyHarness/releases/tag/v0.3.0-beta.2). The automatic GitHub source archives omit the wheel.

## What you can do in 0.3

- **Pick up a project in a new chat.** Record the initial assessment, counterexamples and failed attempts. Run `handoff` to find the next step.
- **Find decisions affected by changed inputs.** Use `impact` to follow recorded dependencies and `audit` to check evidence.
- **Review progress and usage.** Switch between tasks, evidence and usage in the offline workbench. Export reports when needed. No session log is selected by default.
- **Plan a review.** Start solo or replay two roles locally. A live second model requires a separately configured Linux isolation environment, a compatible adapter and explicit approval.

The kit includes a wheel labeled `0.3.0b2`. Python 3.11+ and its standard library are sufficient for the core, offline exercises and printable HTML. No paid service or account is required for those paths.

## Try the garden

Extract the entire ZIP into a short, private local path. Avoid shared or synced folders and links. Open a terminal beside `wh.py`.

| Goal | Windows PowerShell | macOS or Linux |
|---|---|---|
| Check prerequisites | `py -3 -IB wh.py doctor` | `python3 -IB wh.py doctor` |
| Open the exercise | `py -3 -IB wh.py demo --board` | `python3 -IB wh.py demo --board` |
| Replay two roles | `py -3 -IB wh.py demo twin --duet --board` | `python3 -IB wh.py demo twin --duet --board` |

If the Windows launcher is unavailable, verify `python --version` and replace `py -3` with `python`. If opening the page fails, use the printed HTML path. Each demo requires a new directory. Specify another name after `demo` to repeat it.

The first exercise creates `night-garden`. Look for ivy on line 4 of garden.csv, 11 lx against a limit of 8 lx. Moss meets the limit exactly. The example shows 350 simulated tokens and one counterexample. The second creates `twin`. Select the review to see two replay steps and one scripted report. Neither exercise calls a model.

From the new `night-garden` directory try `python3 -IB ../wh.py handoff`, `python3 -IB ../wh.py report --details --format html` and `python3 -IB ../wh.py board --watch --open --samples usage.json`. The last command refreshes a local file every four seconds. Stop it with **Ctrl+C** or `board --stop` from the same project in another terminal. Closing a browser tab leaves the foreground writer running.

## One sentence in Codex

From the extracted kit run `py -3 -IB connect.py demo` on Windows or `python3 -IB connect.py demo` on macOS / Linux. Open the printed **WH-Lab** folder as a local Codex project. Sign in separately. If using the desktop skill picker, type `@`, choose windy-research and enter just the text following the skill name. Set WH-Lab as the primary folder when working with multiple folders.

> $windy-research In solo mode, check whether every plot in garden.csv is at or below 8 lx, seal the hypothesis before measuring, log counterexamples, save a checkpoint and leave the task open.

In a new chat in that same project, ask the skill to resume the garden task, inspect the original rows and checkpoint, verify the inclusive boundary, decide, save and audit. Check for the same full task ID. Review any changed evidence before continuing. Codex uses your account and its own data settings.

For an existing project run `python3 -IB connect.py install PROJECT` in the kit directory, replacing PROJECT with a quoted local path. On Windows substitute `py -3` for `python3`. Use `status`, `rollback` or `uninstall` in place of `install`. Rollback exchanges two managed builds. The installer also recognizes the original 0.2.1 project skill and restores its matching instructions. Save your work and back up the whole project first. Uninstall keeps project files, the journal and coordination files. To monitor progress from the project run `python3 -IB .agents/skills/windy-research/bin/current.pyz watch`. Add `--samples usage.json` in WH-Lab for simulated numbers. Use `panel --out progress.json` to write a new UTF-8 snapshot.

## Resume, review and measure

- Use `handoff` to choose one task, `memory WORDS --history` to find prior checks, and `impact --file FILE` to follow changes across pinned decisions and registered jobs. A closed task can require review.
- Use `board --deep` for a full evidence check. Add `--details` to include locally authored notes. The [source guide](docs/watch.md) explains task-scoped counters, receipts and unknown fields.
- `report --day today --format html` exports a local daily report. Omit the day for the full project. Add `--details` for goals, evidence references and open issues. Print HTML to PDF in a browser. Direct PDF export is optional and requires local ReportLab.
- `compare --demo trial-weeks` creates fictional paired weeks. Treat its percentages as a formula check. Actual savings require comparable complete observed weeks with matching quality reviews.

## Optional installation

For a stable command, create a dedicated environment in the extracted kit and install the included wheel offline. No activation or shell edits are required. If pip or venv is missing, use the source command above.

Windows PowerShell

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-index --no-deps .\wheels\windyharness-0.3.0b2-py3-none-any.whl
.\.venv\Scripts\windyharness.exe --version
.\.venv\Scripts\python.exe -IB -m windyharness overview
```

Linux / macOS

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --no-index --no-deps wheels/windyharness-0.3.0b2-py3-none-any.whl
.venv/bin/windyharness --version
.venv/bin/python -IB -m windyharness overview
```

Use the same environment's Python with `-m pip uninstall windyharness` to remove the command. Keep a verified older wheel for rollback via `-m pip install --no-index --no-deps --force-reinstall PATH_TO_OLD_WHEEL`. Source builds also support `-m pip install --no-index --no-deps .`. Use the executable's full path from your project unless the environment is on PATH.

### Optional zipapp with one-command rollback

Use a dedicated, user-owned prefix. These examples assume a fixed working directory. When upgrading from another kit, pass the absolute path to the same prefix. On Windows substitute `py -3` for `python3`.

```bash
python3 -IB install.py install --prefix local-bin
python3 -IB local-bin/current.pyz --version
```

Checkpoint active work and close users of the binary before upgrading. Install a different verified version into the same prefix to enable `python3 -IB install.py rollback --prefix local-bin`. This swaps the current and previous builds. A single build has no fallback. If interrupted, repeat the same action. Check the active version after a recovery message.

Run `python3 -IB install.py uninstall --prefix local-bin` to remove managed entry points and state. Other files and project records remain. Windows retains a coordination file named `.lock`. A verified legacy POSIX link installation can be upgraded in place. Its old digest-named archives remain. Continue managing it with the 0.2 installer. Binary rollback leaves project data unchanged. Keep the original program for tasks with different protocol versions.

Direct source use needs no uninstall. Move any projects or checkpoints you want to keep before removing the extracted folder.

## Your own project

Run from the project root. Prefix each subcommand below with the installed command or `python3 -IB /path/to/wh.py`.

1. Start with `overview` for journal issues, locks and jobs. Use `recall`, `brief TASK` and `audit TASK` with the full task ID. A claim may outlive its process. Verify delivery before any further action if the receipt is uncertain.
2. Freeze the hypothesis, controls, criteria and stop conditions. Use the garden's plan as a template for `start plan.json`, then `seal TASK initial.json`. Inspect data with `view first garden.csv --field lux --threshold 8`. Use a new scope for each reader. Use project-relative evidence paths with forward slashes.
3. Register expensive work with `claim owner job.json`. Start only on a new claim. Follow with `finish owner KEY result.json` and add `--failed` on failure. Save a [checkpoint](examples/checkpoint.json) via `save TASK checkpoint.json`. Record the finding and open questions with `decide TASK decision.json`. An audit verifies integrity. Review the underlying evidence yourself.
4. The default `watch` shows progress only. Select one source with `--samples usage.json`, `--codex FILE`, `--project-usage` or `--receipts`. For a JSON snapshot use `panel`, optionally with `--source project` or `--source receipts`. See [measurement rules](docs/watch.md).

## Codex and optional collaboration

Ask Codex to use the [optional skill](skills/windy-research/SKILL.md) in solo mode, inspect evidence before resuming, retain failed cases and finish with a checkpoint and audit. No skill is automatically installed. The CLI leaves host settings and reasoning choices alone.

The protocol follows the pstack division of work. The primary thread handles solo tasks. A blind reviewer sees the question, engineering reviews trace the implementation, and research reviews can inspect approved evidence. Seal assessments separately before exchange. Challenge only with new evidence. The standalone kit provides local and replay paths. Only an explicitly approved, separately provisioned host can perform real reviews through the [bounded adapter](PROTOCOL.md). The parcel example (`python3 -IB examples/demo.py parcel-demo`) and `benchmark` use scripted participants. They cannot measure model quality or subscription savings.

A real second seat such as Neon needs a separately trusted host adapter, account checks and current consent. The optional bridge checks a specific pair of pstack scripts on Linux. See `doctor --pstack ABSOLUTE_DISPATCH_PATH`. A matching digest alone cannot establish account or isolation readiness. No pstack installation is required here. Only cleared public or synthetic materials belong under `share/`. Exclude answers, credentials and private data. Review and separately approve any proposed program. Execution requires Linux, system Python, Bubblewrap, libseccomp and successful isolation. There is no fallback to host execution.

## Privacy and testing

Local records live in `private/pstack/windy-v1/`. The tool uploads no logs, starts no web service and changes no user-level settings. Keep snapshots and redirected output private. POSIX checks ledger ownership and mode. Windows relies on inherited private directory permissions without a full ACL audit. Use a project root shorter than 70 characters on systems with legacy path limits. The local account is trusted. Digests cannot protect against a same-user rewrite of the whole journal.

The [test matrix](.github/workflows/portable.yml) covers Windows, macOS and Linux with Python 3.11–3.15. See [individual GitHub Actions runs](https://github.com/BabelCytus/WindyHarness/actions/workflows/portable.yml). Hosted checks cover the CLI, packaging and exercises. Desktop sign-in and live model integrations require separate verification. Run `python3 -IB -m unittest discover -s tests -v` locally, optionally with `WH_TEST_SANDBOX=1` on compatible Linux hosts. Run `python3 -IB tools/check_kit.py` with venv and pip for a disposable installation check. To build locally, review [RELEASE.txt](RELEASE.txt) and run `python3 -IB tools/package_trial.py EMPTY_DIRECTORY`. The kit adds a wheel and internal SHA256SUMS to those sources. Keep LF line endings. Fixed ZIP metadata and stored entries avoid host-specific compression differences. See [MIT license and attribution](NOTICE.md). [Send only redacted reproduction steps](FEEDBACK.md).

# WindyHarness 0.2.1 · Local trial

[Download ZIP](https://github.com/BabelCytus/WindyHarness/releases/tag/v0.2.1) · [中文 PDF 教程](https://github.com/BabelCytus/WindyHarness/releases/download/v0.2.1/WindyHarness-0.2.1-zh-CN.pdf) · [Codex 快速接入](docs/first-project.zh-CN.md)

Choose **WindyHarness-0.2.1.zip** under Assets. GitHub's automatic source archives omit the prebuilt wheel.

[Start here](00-START.html) · [简体中文](README.zh-CN.md) · [Usage monitor](docs/watch.md) · [Protocol](PROTOCOL.md) · [Feedback](FEEDBACK.md)

Keep the question, initial assessment, counterexamples and evidence versions in the project. Resume from a checkpoint and check whether the original evidence changed. The CLI and examples use Python 3.11+ and the standard library. No account, model, plugin or paid service is required.

## Try it in a minute

Extract the full ZIP into a short, private local path. Avoid shared or synced folders and links. Open a terminal beside `wh.py`.

| System | First run |
|---|---|
| Windows PowerShell | `py -3 -IB wh.py demo --watch` |
| Linux or macOS | `python3 -IB wh.py demo --watch` |

If the Windows launcher is unavailable, check `python --version` and use `python` in place of `py -3`.

The fictional night garden has a limit of 8 lx. In `night-garden/garden.csv`, ivy on line 4 measures 11 lx and moss meets the limit exactly. The demo seals a hypothesis, checks column counts against individual rows and saves the result. The Chinese terminal monitor shows one closed task, one counterexample and 350 simulated tokens. **Ctrl+C** stops it. Existing directories are preserved. Use `demo garden-2 --watch` for another run or `demo --json` for a machine-readable result.

For a chart, open [panel.html](panel.html) and select `night-garden/panel.json`. The browser displays a local snapshot. The terminal refreshes live.

## One sentence in Codex

From the extracted kit run `py -3 -IB connect.py demo` on Windows or `python3 -IB connect.py demo` on macOS / Linux. Open the printed **WH-Lab** folder as a local Codex project. Sign in separately. If using the desktop skill picker, type `@`, choose windy-research and enter just the text following the skill name. Set WH-Lab as the primary folder when working with multiple folders.

> $windy-research In solo mode, check whether every plot in garden.csv is at or below 8 lx, seal the hypothesis before measuring, log counterexamples, save a checkpoint and leave the task open.

In a new chat in that same project, ask the skill to resume the garden task, inspect the original rows and checkpoint, verify the inclusive boundary, decide, save and audit. Check for the same full task ID. Review any changed evidence before continuing. Codex uses your account and its own data settings.

For an existing project run `python3 -IB connect.py install PROJECT` in the kit directory, replacing PROJECT with a quoted local path. On Windows substitute `py -3` for `python3`. Use `status`, `rollback` or `uninstall` in place of `install`. Rollback exchanges two distinct managed builds with matching skill text. Save your work and back up the whole project first. Uninstall keeps project files, the journal and coordination files. To monitor progress from the project run `python3 -IB .agents/skills/windy-research/bin/current.pyz watch`. Add `--samples usage.json` in WH-Lab for simulated numbers. Use `panel --out progress.json` to write a new UTF-8 snapshot.

## Optional installation

For a stable command, create a dedicated environment in the extracted kit and install the included wheel offline. No activation or shell edits are required. If pip or venv is missing, use the source command above.

Windows PowerShell

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --no-index --no-deps .\wheels\windyharness-0.2.1-py3-none-any.whl
.\.venv\Scripts\windyharness.exe --version
.\.venv\Scripts\python.exe -IB -m windyharness overview
```

Linux / macOS

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --no-index --no-deps wheels/windyharness-0.2.1-py3-none-any.whl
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

The protocol follows the pstack division of work. The primary thread handles solo tasks. A blind reviewer sees the question, engineering reviews trace the implementation, and research reviews can inspect approved evidence. Seal assessments separately before exchange. Challenge only with new evidence. The standalone CLI cannot send requests. The parcel example (`python3 -IB examples/demo.py parcel-demo`) and `benchmark` use scripted participants. They cannot measure model quality or subscription savings.

A real second seat such as Neon needs a separately trusted host adapter, account checks and current consent. If a host provides `dispatch.py duet`, verify the version and project location first. No pstack installation is required here. Only cleared public or synthetic materials belong under `share/`. Exclude answers, credentials and private data. Review and separately approve any proposed program. Execution requires Linux, system Python, Bubblewrap, libseccomp and successful isolation. There is no fallback to host execution.

## Privacy and testing

Local records live in `private/pstack/windy-v1/`. The tool uploads no logs, starts no web service and changes no user-level settings. Keep snapshots and redirected output private. POSIX checks ledger ownership and mode. Windows relies on inherited private directory permissions without a full ACL audit. Use a project root shorter than 70 characters on systems with legacy path limits. The local account is trusted. Digests cannot protect against a same-user rewrite of the whole journal.

See [GitHub Actions](https://github.com/BabelCytus/WindyHarness/actions) for results by revision. The [manual matrix](.github/workflows/portable.yml) covers all three systems with Python 3.11–3.15. Run `python3 -IB -m unittest discover -s tests -v` locally, optionally with `WH_TEST_SANDBOX=1` on compatible Linux hosts. Run `python3 -IB tools/check_kit.py` with venv and pip for a disposable installation check. To build locally, review [RELEASE.txt](RELEASE.txt) and run `python3 -IB tools/package_trial.py EMPTY_DIRECTORY`. The kit adds a wheel and internal SHA256SUMS to those sources. Keep LF line endings. Fixed ZIP metadata and stored entries avoid host-specific compression differences. See [MIT license and attribution](NOTICE.md). [Send only redacted reproduction steps](FEEDBACK.md).

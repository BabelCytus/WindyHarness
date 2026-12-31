---
name: windy-research
description: "Use WindyHarness for a local evidence check, project handoff or research checkpoint. Keep private data local and work solo unless the user has approved another arrangement."
---

# WindyHarness

Follow the current project's instructions. Use the actual local CLI. From the selected project root call `python3 -IB .agents/skills/windy-research/bin/current.pyz` on macOS/Linux or `py -3 -IB .agents/skills/windy-research/bin/current.pyz` in Windows PowerShell. Use an available Python 3.11+ executable if the launcher is missing. When reading this file directly from the source kit, call that kit's absolute `wh.py` instead. Never change the current project directory to the tool directory.

## Start or resume

1. Run `overview` first. Check issues, outstanding claims and locks. Use full task IDs from the output. For a matching task run `brief ID`, `audit ID`, and `recall --task ID`. Review `changed`, `stale`, the assumptions and open questions. If ambiguous, ask which task. Do not duplicate an active task or reopen a closed decision.
2. For new work record a measurable criterion, controls, counterexample and stop conditions. Use a fresh project-relative folder for each revision. Keep JSON files UTF-8, use forward slashes for evidence. Do not overwrite earlier inputs or edit the journal directly.
3. For a solo synthetic exercise, write a plan such as `{"mode":"solo","goal":"Check the night garden illuminance limit","revision":"v1","classification":"synthetic"}` and run `start plan.json`. For real work use a cleared public description only. Never mislabel private data as public or synthetic. Keep secrets, answers and confidential files out of the plan and share directory. No account or host integration is needed. A real external review requires the separate permit path below.
4. Before measuring, write an initial assessment and `seal ID initial.json`. Example schema:
   `{"hypothesis":"Every plot is within the limit","assumptions":["inclusive upper bound in lx"],"evidence":[["garden.csv",1,5]],"finding":"Test the entire column","failures":[],"open":["Which plots exceed the limit?"],"experiments":["Compare statistics and rows"]}`.
5. Use `view reader garden.csv --field lux --threshold 8` for the garden exercise. Inspect source rows independently. Use `--force` when needed. Save actual findings, controls and failed cases to a local file. Use `claim OWNER job.json` and `finish OWNER KEY results.json` for expensive jobs. Add `--failed` when appropriate. A claim is not proof of progress.
6. Run `save ID checkpoint.json` before leaving the project. Use exactly these keys and replace the sample values with measured facts:
   `{"hypothesis":"...","criteria":"...","evidence":["garden.csv","findings.json"],"failures":[],"open":[],"resume":"...","scope":"...","invalidate":"...","running":[]}`.
   If asked to pause, leave the task in local_review. Do not decide yet.
7. When ready to close, independently recheck originals. Run `decide ID decision.json` with `{"method":"experiment","finding":"...","evidence":["findings.json"],"unresolved":[]}`. Save a final checkpoint reflecting outstanding work. Run `audit ID` and `recall --task ID` again. Return the full task ID, phase, key readings, evidence names, checkpoint ID, failures, unresolved issues and next step. Report incomplete or failed commands honestly. Integrity checks alone cannot establish scientific validity.

## Boundaries

Use `watch --once` for progress only. Never search for, import or display a user's session logs automatically. Let the user select the source in their own terminal. Simulated readings cannot establish real savings. Do not change account settings, use extra models or send material without separate current authorization. For independent reviews, seal both assessments before exchange. Never run a model reply directly. An uncertain delivery must not be resent. The `resume` command is for held or interrupted transport, not for ordinary new chats.

## Workbench, evidence and handoff in 0.3

Use the project runner above for all commands. A one-sentence goal is enough. Generate routine JSON inputs yourself, explain what would refute the claim and test it. Never infer authorization from a local file or from a previous review. Work solo by default. Where installed, pstack can organize separate roles. Do not claim work by another model without a real verified receipt and an independent report.

- First use `doctor` for local readiness. Use `doctor --deep` to inspect originals at a milestone. Use `handoff` before taking over, then select by full task ID. Locate related claims with `memory` and inspect dependencies with `impact`. A stale upstream decision invalidates reuse downstream. Preserve the earlier revision.
- Use `board` to produce an offline progress page. For live viewing explain how to run `board --watch --open` in a foreground terminal. Do not open or select any account logs on the user's behalf. Keep snapshots and local reports out of source control. Record short explicitly supplied notes separately from measured events.
- On pause, record all nine checkpoint fields, including failed experiments and pending receipts. Use `report` for local Markdown or HTML, or a printable document. Never include private report bodies or identifiers in a shared artifact without review. Historical cost observations do not establish savings.


## Optional pstack workflow

1. Confirm the requested roles. `plan SPEC --route solo|poteto|swarm|arena|interrogate|engineering|research` chooses a single route and creates the matching task. A spec contains only goal, revision, classification and files. Use explicit delegation only where requested and supported by the host. Label role templates, local replay and actual participants accurately. Use `demo twin --duet --board` only for a new, synthetic training exercise.
2. When a real second seat has been requested, check the local pstack bridge with `doctor --pstack ABSOLUTE_DISPATCH_PATH`. If unavailable, continue the independent parts and preserve unreviewed items. Never fetch a substitute or change host settings. `--external` on plan records intent only. Keep the human-approved query and synthetic or verified public fragments separate from local evidence.
3. After seal, use `permit preview TASK`. The user must approve the actual recipient, complete materials, allowed read-only continuations, call budget and expiration. No prior permission carries over. Use the identical options on grant, then a separate `permit send` for each authorized request. Stop on report, failure or uncertainty. Do not auto-resume a paused permission. No proposal inherits execution rights. A challenge always requires fresh explicit review. The host and project boundaries still apply.
4. Check `permit status` and `overview` after interruption. Preserve an unknown delivery. Use `recover` only for the documented local read-only cases. It cannot send or count as another report. Exchange sealed assessments only after both are available. Test disagreements against original evidence and retain unresolved issues. In a decision, add the full upstream task IDs in `depends_on` and any verified job IDs in `jobs` when actually relied on. Explicit opposing positions on one scope can use `claim` with topic, scope and position (supports or refutes).

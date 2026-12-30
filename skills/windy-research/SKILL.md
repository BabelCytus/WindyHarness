---
name: windy-research
description: "Use WindyHarness for a local evidence check, project handoff or research checkpoint. Keep private data local and work solo unless the user has approved another arrangement."
---

# WindyHarness

Follow the current project's instructions. Use the actual local CLI. From the selected project root call `python3 -IB .agents/skills/windy-research/bin/current.pyz` on macOS/Linux or `py -3 -IB .agents/skills/windy-research/bin/current.pyz` in Windows PowerShell. Use an available Python 3.11+ executable if the launcher is missing. When reading this file directly from the source kit, call that kit's absolute `wh.py` instead. Never change the current project directory to the tool directory.

## Start or resume

1. Run `overview` first. Check issues, outstanding claims and locks. Use full task IDs from the output. For a matching task run `brief ID`, `audit ID`, and `recall --task ID`. Review `changed`, `stale`, the assumptions and open questions. If ambiguous, ask which task. Do not duplicate an active task or reopen a closed decision.
2. For new work record a measurable criterion, controls, counterexample and stop conditions. Use a fresh project-relative folder for each revision. Keep JSON files UTF-8, use forward slashes for evidence. Do not overwrite earlier inputs or edit the journal directly.
3. For a solo synthetic exercise, write a plan such as `{"mode":"solo","goal":"Check the night garden illuminance limit","revision":"v1","classification":"synthetic"}` and run `start plan.json`. For real work use a cleared public description only. Never mislabel private data as public or synthetic. Keep secrets, answers and confidential files out of the plan and share directory. The standalone CLI cannot send model requests.
4. Before measuring, write an initial assessment and `seal ID initial.json`. Example schema:
   `{"hypothesis":"Every plot is within the limit","assumptions":["inclusive upper bound in lx"],"evidence":[["garden.csv",1,5]],"finding":"Test the entire column","failures":[],"open":["Which plots exceed the limit?"],"experiments":["Compare statistics and rows"]}`.
5. Use `view reader garden.csv --field lux --threshold 8` for the garden exercise. Inspect source rows independently. Use `--force` when needed. Save actual findings, controls and failed cases to a local file. Use `claim OWNER job.json` and `finish OWNER KEY results.json` for expensive jobs. Add `--failed` when appropriate. A claim is not proof of progress.
6. Run `save ID checkpoint.json` before leaving the project. Use exactly these keys and replace the sample values with measured facts:
   `{"hypothesis":"...","criteria":"...","evidence":["garden.csv","findings.json"],"failures":[],"open":[],"resume":"...","scope":"...","invalidate":"...","running":[]}`.
   If asked to pause, leave the task in local_review. Do not decide yet.
7. When ready to close, independently recheck originals. Run `decide ID decision.json` with `{"method":"experiment","finding":"...","evidence":["findings.json"],"unresolved":[]}`. Save a final checkpoint reflecting outstanding work. Run `audit ID` and `recall --task ID` again. Return the full task ID, phase, key readings, evidence names, checkpoint ID, failures, unresolved issues and next step. Report incomplete or failed commands honestly. Integrity checks alone cannot establish scientific validity.

## Boundaries

Use `watch --once` for progress only. Never search for, import or display a user's session logs automatically. Let the user select the source in their own terminal. Simulated readings cannot establish real savings. Do not change account settings, use extra models or send material without separate current authorization. For independent reviews, seal both assessments before exchange. Never run a model reply directly. An uncertain delivery must not be resent. The `resume` command is for held or interrupted transport, not for ordinary new chats.

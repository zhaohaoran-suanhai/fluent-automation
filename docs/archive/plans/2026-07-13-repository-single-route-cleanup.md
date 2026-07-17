# Fluent Automation Single Route Cleanup Implementation Plan

> **For agentic workers:** Execute inline in the current user-approved working tree. Do not create commits.

**Goal:** Remove abandoned and physically incorrect routes while retaining one reusable Fluent launch architecture and validated examples.

**Architecture:** Keep `fluent_automation.runtime` as the only application-level Fluent session launcher. Preserve Journal/TUI only as an in-session operation mechanism; remove every direct CLI compatibility launcher.

**Tech Stack:** Python 3.11, PyFluent 0.37.0, PowerShell, pytest, ruff.

## Global Constraints

- Do not commit, push, reset, or overwrite unrelated user changes.
- Preserve `.env`, `.venv`, `.vscode`, runtime/workflow modules, and validated steel artifacts.
- Delete only paths listed in this plan after resolving them under the repository root.

---

### Task 1: Remove abandoned route source material

**Files:**
- Delete: `docs/guides/2026-07-08-batterie-preprocess-runbook.md`
- Delete: `docs/plans/2026-07-07-batterie-semi-auto-preprocess-mvp.md`
- Delete: `docs/designs/2026-07-07-cae-preprocess-semi-auto-loop-design.md`
- Delete: `examples/preprocess_cases/batterie_heat_exchanger/`
- Delete: `src/fluent_automation/preprocess/`
- Delete: `tests/preprocess/`
- Delete: `scripts/start_fluent_launcher_zh.cmd`
- Delete: `scripts/start_fluent_solver_zh.cmd`
- Delete: `scripts/introspect_cavity.py`
- Delete: `scripts/probe_cavity_bc.py`
- Delete: `src/fluent_automation/run_journal.py`
- Modify: `examples/steadytest_001/steadytest_001.py`
- Create: `src/fluent_automation/runtime/journal.py`

- [x] Delete the exact paths, migrate steadytest journal execution into the unified runtime
  session, and verify no import points at `fluent_automation.preprocess`.

### Task 2: Remove generated residue and duplicate results

**Files:**
- Delete: `.sab`, `FM_tanggu_12068/`, `FM_tanggu_24760/`, `l_height-m2.out`
- Delete: root `fluent-*.trn`, `fluent-*-error.log`, `cleanup-fluent-*.bat`
- Delete: Python/test/tool caches and `src/fluent_automation.egg-info/`
- Delete: `examples/results/preprocess/`, old cavity/readiness/steadytest/transcript outputs
- Delete: `examples/results/steel_filling_001/full_workflow/20260712_234321_corrected/`
- Preserve: `20260712_212118/` and `20260713_094213_runtime-validation/`

- [x] Resolve each target beneath the repository root, delete it, and check preserved paths still exist.

### Task 3: Repair repository navigation and ignore rules

**Files:**
- Modify: `.gitignore`
- Modify: `README.md`
- Modify: `docs/README.md`

- [x] Add ignore rules for `.sab`, `FM_*/`, and Fluent report output files.
- [x] Remove obsolete Batterie/preprocess documentation entry points.
- [x] State the single runtime launch rule and the internal-tube-domain prerequisite for future exchanger work.

### Task 4: Verify the cleaned repository

- [x] Search for abandoned Batterie enclosure instructions and direct Fluent launch scripts.
- [x] Run `python -m pytest` and require zero failures.
- [x] Run `python -m ruff check .` and require zero findings.
- [x] Run `git diff --check` and require exit code 0.
- [x] Inspect `git status --short --ignored` and confirm no commit was created.

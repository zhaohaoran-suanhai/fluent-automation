# Remove Legacy Import Routes Implementation Plan

> **For agentic workers:** Execute this plan inline. Do not commit unless the user separately authorizes it.

**Goal:** Remove the `runtime`, `workflow`, and `workflows` legacy routes while preserving useful behavior behind the single trusted Ansys Job Runner route.

**Architecture:** The only host entry remains `scripts/windows/run-ansys-job.ps1`, which calls `fluent_automation.cli.ansys_job`, then `workflow_catalog`, then registered workflows in `local_ansys` or `cases`. Old direct-launch and generic-journal entry points are removed instead of retained as compatibility wrappers.

**Tech Stack:** Python 3.11, PyFluent, pytest, Ruff, PowerShell.

## Global Constraints

- Do not change Ansys licensing, user processes, source geometry, or existing result evidence.
- Preserve unrelated working-tree changes and `fluenterror.log`.
- Use tests before structural implementation changes.
- Do not commit in this task.

---

### Task 1: Lock the single-route architecture

**Files:**
- Modify: `tests/architecture/test_local_ansys_boundaries.py`
- Delete: `tests/architecture/test_compatibility_shims.py`

- [x] Add assertions that the three legacy package directories do not exist and production code contains no imports from them.
- [x] Run the focused architecture test and confirm it fails while the legacy directories still exist.

### Task 2: Migrate useful behavior and remove bypasses

**Files:**
- Modify: `pyproject.toml`
- Modify: `src/fluent_automation/workflow_catalog.py`
- Modify: `src/fluent_automation/cases/steel_filling/workflow.py`
- Modify: `src/fluent_automation/cases/steel_filling/registration.py`
- Create: `src/fluent_automation/cases/cgns_validation/`
- Delete: `src/fluent_automation/runtime/`
- Delete: `src/fluent_automation/workflow/`
- Delete: `src/fluent_automation/workflows/`
- Delete obsolete direct-launch scripts and compatibility tests.

- [x] Register steel meshing and CGNS validation as named workflows rather than direct launch scripts.
- [x] Point the preflight console script directly at `local_ansys`.
- [x] Migrate retained tests to canonical imports and delete only compatibility/dead-abstraction tests.
- [x] Run focused workflow and architecture tests until green.

### Task 3: Make documentation portable and locally discoverable

**Files:**
- Modify: `docs/plans/2026-07-13-ansys-trusted-job-runner.md`
- Create: README files in each retained module directory.
- Modify: root and guide documentation that mentions legacy routes.

- [x] Replace the five machine-specific paths with `<repo-root>`, `<ansys-install-root>`, `<allowed-input-root>`, and `<results-root>` placeholders.
- [x] Add concise role, dependency, structure, and extension guidance to every retained module README.
- [x] Remove documentation that advertises deleted direct-launch routes.

### Task 4: Verify the milestone tree

- [x] Run the complete pytest suite.
- [x] Run Ruff and `git diff --check`.
- [x] Search source, tests, examples, scripts, and active guides for legacy imports and the five removed absolute paths.
- [x] Review `git status` and report the exact deletion/migration scope without committing.

## Host Regression Evidence

The migrated `steel_filling.mesh` workflow was executed through the fixed PowerShell Runner on
2026-07-13. It produced 142,848 cells in one `fluid` cell zone, minimum Orthogonal Quality
0.18386958, a 4,210,077-byte `.msh.h5`, successful acceptance/checkpoint reports, and no remaining
owned Ansys processes. Runtime evidence remains under the ignored append-only results tree.

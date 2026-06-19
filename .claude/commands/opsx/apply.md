---
description: Implement the tasks from an OpenSpec change
argument-hint: [change-name]
allowed-tools: Bash(openspec:*), Read, Write, Edit, Glob, Grep, AskUserQuestion
---

Implement the tasks from an OpenSpec change.

**Input:** `$ARGUMENTS` may name a change. If omitted, infer from conversation; auto-select if only one active change exists; if ambiguous, run `openspec list --json` and use AskUserQuestion. Always announce: "Using change: <name>".

## Steps

1. **Understand the schema:**
   ```bash
   openspec status --change "<name>" --json
   ```
   Parse `schemaName`, `planningHome`, `changeRoot`, `actionContext`, and which artifact holds the tasks (typically `tasks` for spec-driven).

2. **Get apply instructions:**
   ```bash
   openspec instructions apply --change "<name>" --json
   ```
   Returns `contextFiles` (artifact id → file paths), progress, task list, dynamic instruction.
   - `state: "blocked"` (missing artifacts) → report, suggest `/opsx:propose` to finish artifacts.
   - `state: "all_done"` → congratulate, suggest `/opsx:archive`.
   - **Workspace guard:** if `actionContext.mode: "workspace-planning"` and `allowedEditRoots` is empty, explain full-workspace apply isn't supported here; treat linked repos as read-only and STOP before editing.

3. **Read every file listed under `contextFiles`** (spec-driven: proposal, specs, design, tasks).

4. **Show progress:** schema, "N/M tasks complete", remaining tasks, the dynamic instruction.

5. **Implement tasks (loop until done or blocked).** For each pending task: show which task, make minimal focused changes, then mark it complete in the tasks file (`- [ ]` → `- [x]`), continue.
   **Pause if:** task unclear (ask), implementation reveals a design issue (suggest updating artifacts), or an error/blocker (report and wait).

6. **On completion or pause, show status:** tasks done this session, overall "N/M complete". If all done, suggest `/opsx:archive`.

## Guardrails
- Always read context files before starting; use `contextFiles` from the CLI, don't assume filenames.
- Keep changes minimal and scoped per task; update the checkbox immediately after each.
- Pause on errors/blockers/ambiguity — don't guess.
- Not phase-locked: if implementation reveals a design issue, suggest artifact updates and work fluidly.

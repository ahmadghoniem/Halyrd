---
name: opsx-archive
description: Archive a completed OpenSpec change (with optional spec sync)
type: prompt
whenToUse: When the user asks to archive, close out, or finish up a completed OpenSpec change
disableModelInvocation: false
---

Archive a completed change.

**Input:** whatever the user typed after the skill name may name a change. If omitted/ambiguous, run `openspec list --json` and ask the user to pick (active changes only). Do NOT auto-select.

## Steps

1. **Check artifact status:** `openspec status --change "<name>" --json`. Parse `schemaName`, `planningHome`, `changeRoot`, `artifactPaths`, `actionContext`, `artifacts`. If `actionContext.mode: "workspace-planning"`, explain workspace archive isn't supported here and STOP. If any artifact isn't `done`, warn (list them) and ask to confirm.

2. **Check task completion:** read the tasks file; count `- [ ]` vs `- [x]`. If incomplete tasks exist, warn with the count and ask to confirm.

3. **Assess delta-spec sync.** Use `artifactPaths.specs.existingOutputPaths`. If delta specs exist, compare each with `openspec/specs/<capability>/spec.md`, summarize the adds/mods/removes/renames, then ask: "Sync now (recommended)" vs "Archive without syncing". If the user chooses sync, run the sync logic from the `opsx-sync` skill for this change, then proceed.

4. **Perform the archive:**
   ```bash
   mkdir -p "<planningHome.changesDir>/archive"
   mv "<changeRoot>" "<planningHome.changesDir>/archive/YYYY-MM-DD-<name>"
   ```
   Use today's date. If the target already exists, fail and suggest renaming/removing the existing archive or using a different date.

5. **Summary:** change name, schema, archive location, sync status (synced / skipped / no deltas), and any warnings.

## Guardrails
- Always prompt for selection if not provided; don't block on warnings — inform and confirm.
- `.openspec.yaml` moves with the directory.
- Sync is intelligent merging (partial updates), not wholesale copy.

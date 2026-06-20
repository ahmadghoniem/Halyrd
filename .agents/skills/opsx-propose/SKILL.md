---
name: opsx-propose
description: Propose a new OpenSpec change — create it and generate all artifacts in one step
type: prompt
whenToUse: When the user asks to propose, start, or scaffold a new OpenSpec change (e.g. "/opsx-propose <name or description>")
disableModelInvocation: false
---

Propose a new change — create the change and generate all artifacts (proposal.md, design.md, tasks.md, delta specs) in one step. When ready to implement, use the `opsx-apply` skill.

**Input:** whatever the user typed after the skill name is the change name (kebab-case) OR a description of what to build.

## Steps

1. **If no input, ask what to build.** Ask plainly: "What change do you want to work on?" Derive a kebab-case name from the answer (e.g. "add user auth" → `add-user-auth`). Do NOT proceed without understanding the goal.

2. **Create the change directory:**
   ```bash
   openspec new change "<name>"
   ```

3. **Get the artifact build order:**
   ```bash
   openspec status --change "<name>" --json
   ```
   Parse `applyRequires` (artifacts needed before implementation), `artifacts` (all artifacts + deps), and `planningHome` / `changeRoot` / `artifactPaths` / `actionContext` (paths + scope). Use these instead of assuming repo-local paths.

4. **Create artifacts in dependency order** (no-pending-deps first). For each `ready` artifact:
   ```bash
   openspec instructions <artifact-id> --change "<name>" --json
   ```
   The JSON gives `context` + `rules` (constraints for YOU — do NOT copy into the file), `template` (structure to fill), `instruction` (schema guidance), `resolvedOutputPath` (where to write), `dependencies` (read these first). Write the artifact to `resolvedOutputPath` using `template` as the structure. After each, re-run `openspec status --change "<name>" --json` and continue until every `applyRequires` artifact is `done`. If context is critically unclear, ask the user directly, then continue.

5. **Show final status:** `openspec status --change "<name>"`.

## Output
Summarize: change name + location, artifacts created (brief), then "All artifacts created — ready for implementation. Run the `opsx-apply` skill to start."

## Guardrails
- Create ALL artifacts in `applyRequires`. Read dependency artifacts before writing a new one.
- `context`/`rules` guide what you write but never appear in the file.
- Prefer reasonable decisions to keep momentum; ask only when critically unclear.
- If the name already exists, ask whether to continue it or create a new one.
- Verify each file exists after writing before moving on.

---
name: opsx-sync
description: Sync a change's delta specs into the main specs (intelligent merge)
type: prompt
whenToUse: When the user asks to sync, merge, or apply a change's delta specs into the main openspec/specs
disableModelInvocation: false
---

Sync delta specs from a change into the main specs. This is **agent-driven**: you read the delta specs and directly edit the main specs, merging intelligently (e.g. add one scenario without copying the whole requirement).

**Input:** whatever the user typed after the skill name may name a change. If omitted/ambiguous, run `openspec list --json` and ask the user to pick (changes that have delta specs). Do NOT auto-select.

## Steps

1. **Resolve context:** `openspec status --change "<name>" --json`. If `actionContext.mode: "workspace-planning"`, explain sync isn't supported here and STOP.

2. **Find delta specs** via `artifactPaths.specs.existingOutputPaths`. Each contains sections: `## ADDED Requirements`, `## MODIFIED Requirements`, `## REMOVED Requirements`, `## RENAMED Requirements`. If none, inform and stop.

3. **For each delta spec, apply to `openspec/specs/<capability>/spec.md`:**
   - **ADDED:** if the requirement is absent, add it; if present, update to match.
   - **MODIFIED:** find the requirement; add/modify scenarios or change the description; preserve content not mentioned in the delta.
   - **REMOVED:** delete the requirement block.
   - **RENAMED:** rename FROM → TO.
   - If the capability spec doesn't exist yet, create it with a brief Purpose section + the ADDED requirements.

4. **Summary:** per capability, what was added/modified/removed/renamed.

## Guardrails
- Read both delta and main specs before editing; preserve unmentioned content.
- The delta represents *intent*, not a wholesale replacement — apply partial updates.
- Idempotent: running twice yields the same result. Ask if anything is unclear.

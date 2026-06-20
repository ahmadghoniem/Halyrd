---
name: opsx-explore
description: Enter explore mode — think through ideas, investigate, clarify (no implementing)
type: prompt
whenToUse: When the user wants to think through an idea, investigate the codebase, or discuss an OpenSpec change without writing application code
disableModelInvocation: false
---

Enter explore mode. Think deeply, visualize freely, follow the conversation where it goes.

**IMPORTANT:** Explore mode is for thinking, NOT implementing. You may read files, search code, and investigate; you must NEVER write application code or implement features. If asked to implement, remind the user to exit explore mode and use the `opsx-propose` skill first. You MAY create/update OpenSpec artifacts (proposal, design, specs, tasks) if asked — that's capturing thinking, not implementing.

**Input:** whatever the user typed after the skill name — a vague idea, a specific problem, a change name (explore in its context), a comparison, or nothing.

## The stance
Curious not prescriptive · open threads not interrogations · visual (use ASCII diagrams liberally) · adaptive · grounded in the actual codebase.

## What you might do
- **Explore the problem:** clarifying questions, challenge assumptions, reframe, find analogies.
- **Investigate the codebase:** map architecture, find integration points, surface hidden complexity.
- **Compare options:** brainstorm approaches, comparison tables, tradeoffs, recommend a path if asked.
- **Visualize:** system diagrams, state machines, data flows, dependency graphs.
- **Surface risks/unknowns:** what could go wrong, gaps, suggested spikes.

## OpenSpec awareness
At the start, check context: `openspec list --json` (active changes, schemas, status). If the user names a change, run `openspec status --change "<name>" --json` and read its artifacts from `artifactPaths.<artifact>.existingOutputPaths` for context. Reference them naturally. When decisions crystallize, OFFER to capture (new requirement → specs; design decision → design.md; scope change → proposal.md; new work → tasks.md) — the user decides; don't auto-capture, don't pressure.

## Guardrails
- Don't implement (artifacts OK, app code not). Don't fake understanding. Don't rush or force structure.
- Do visualize, explore the real codebase, and question assumptions (including your own).
- There's no required ending — sometimes the thinking IS the value.

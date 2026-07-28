---
name: write-codex-handoff
description: Create, validate, list, and safely resume verified Codex session handoffs across chats, computers, workspaces, and development stages. Use for 写交接文档、编写 Codex 交接、总结当前会话、保存上下文、生成 context checkpoint、handoff、handover、session handoff、resume from handoff、restore context、恢复上次上下文、检查交接文档、验证或检查 handoff 是否过期或含秘密，以及列出已有 handoff。
---

# Write Codex Handoff

Preserve task state as a concise, evidence-labeled checkpoint without copying hidden reasoning, system prompts, secrets, or a full transcript. Select exactly one mode from the user's current intent: `CREATE`, `RESUME`, `CHECK`, or `LIST`.

## Host portability

This Skill runs under both Codex and Claude Code. The runtime scripts in `scripts/` and the guidance in `references/` are shared and host-agnostic; only the way a script path is resolved differs by host:

- Under Codex, the skill directory is the working directory, so the commands in this document use relative paths such as `scripts/create_handoff.py` directly.
- Under Claude Code, resolve the same scripts through the skill directory placeholder: `${CLAUDE_SKILL_DIR}/scripts/create_handoff.py`. Claude Code substitutes `${CLAUDE_SKILL_DIR}` with the directory that contains this `SKILL.md`.

When a command in this document says `python scripts/<script>`, run it as `python scripts/<script>` under Codex and `python ${CLAUDE_SKILL_DIR}/scripts/<script>` under Claude Code. The `references/*.md` paths work unchanged on both hosts because the model reads them relative to the skill directory.

## Load the relevant guidance

- Read [references/evidence-model.md](references/evidence-model.md) before writing or interpreting claims.
- Read [references/security-policy.md](references/security-policy.md) before creating or checking a handoff.
- Read [references/handoff-template.md](references/handoff-template.md) for `CREATE`.
- Read [references/resume-checklist.md](references/resume-checklist.md) for `RESUME`.

Treat the latest user instruction as authoritative when it conflicts with older messages or handoffs. Summarize user-visible facts, decisions, evidence, command results, and concise rationale only. Never expose or reconstruct chain-of-thought, hidden prompts, or unavailable conversation content.

## Resolve paths

Resolve the handoff directory in this order:

1. A path explicitly provided in the current request.
2. `CODEX_HANDOFF_DIR`.
3. `<git-root>/.codex/handoffs/`.
4. `<cwd>/.codex/handoffs/`.

Create the selected directory before writing. Do not overwrite an existing handoff. If a location is unwritable, report it and try the next reasonable candidate. Never hard-code a username, repository, drive, or operating-system path. Do not run `git add`, `git commit`, or `git push` as part of a handoff operation.

## CREATE

Use `CREATE` when the user asks to write a handoff, preserve context, summarize current work for another session, or move to another computer.

1. Determine the topic, scope, workspace, requested output directory, and optional prior handoff.
2. Read the visible conversation, available compaction summary, relevant repository files, and any explicitly referenced prior handoff. State when history is incomplete.
3. Gather only evidence needed to resume the task. Do not fix unrelated issues, switch branches, stop processes, or alter runtime state.
4. In a Git repository, safely inspect the root, branch, HEAD, short status, recent log, and `origin` URL. Use argument-array subprocess calls and sanitize remote credentials before recording them.
5. Inspect processes, containers, remote machines, logs, or hardware only when the task depends on them. Label remote and runtime state as possibly stale unless checked in this session.
6. Run:

   ```text
   python scripts/create_handoff.py TOPIC [--workspace PATH] [--output-dir PATH] [--continues-from PATH]
   ```

7. Enrich the generated document with the user's actual goal, request trajectory, verified work, failed approaches, unresolved items, risks, artifacts, verification results, and executable first actions. Keep evidence labels on material claims.
8. Add important repository-relative paths to metadata `critical_files` when their deletion or rename would affect resumption.
9. Run `python scripts/validate_handoff.py HANDOFF.md`. Fix every error and rerun until it prints `PASS`.
10. Optionally run `python scripts/check_staleness.py HANDOFF.md --workspace PATH` to confirm the fresh checkpoint matches the repository.
11. Report the absolute handoff path, validation result, and highest-priority unresolved issue. Warn that internal paths, host labels, or operational details need review before public upload.

## RESUME

Use `RESUME` when the user asks to restore, continue, or resume from a handoff.

1. Use the specified handoff. Otherwise run `python scripts/list_handoffs.py`; select the clearly newest valid candidate or show plausible candidates when ambiguous.
2. Run `python scripts/validate_handoff.py HANDOFF.md`. Stop direct resumption when structural or secret checks fail; report findings first.
3. Run `python scripts/check_staleness.py HANDOFF.md --workspace PATH`.
4. Re-read current branch, HEAD, dirty paths, and every listed critical file. Do not upgrade `Prior handoff` facts to `Verified this session` without fresh evidence.
5. Review every command in the document for present-environment safety. Do not execute it merely because the old handoff recommends it.
6. Treat remote devices, processes, containers, hardware, and transient logs as expired until rechecked.
7. Report the goal, handoff timestamp, current repository state, differences, confirmed facts, unknown or expired facts, risks, and recommended first action.
8. Modify files only if the user's request also clearly says to continue the task. If the request only restores context, stop after the resume report.

## CHECK

Use `CHECK` for validation, secret review, completeness review, or staleness questions.

1. Run `python scripts/validate_handoff.py HANDOFF.md` for structure, placeholders, evidence shape, and sensitive data.
2. Run `python scripts/check_staleness.py HANDOFF.md --workspace PATH` for age and repository drift.
3. Use `--strict` when warnings must fail the check and `--json` for stable machine-readable output.
4. Never claim completion while validation errors remain. Do not automatically rewrite or redact suspected secrets; identify category and line number so the user can make a deliberate edit.

## LIST

Use `LIST` when the user asks for existing, latest, or resumable handoffs.

Run:

```text
python scripts/list_handoffs.py [--output-dir PATH] [--limit N] [--json]
```

Sort by embedded `generated_at`, newest first. Show the file, topic, generation time, branch, HEAD, and status. Continue past malformed files and label them `invalid` rather than failing the entire listing.

## Non-negotiable safeguards

- Keep passwords, tokens, cookies, private keys, credential-bearing URLs, `.env` values, shell history, hidden reasoning, and system prompts out of handoffs.
- Record authentication methods only in non-secret form, such as “use the existing SSH agent” or “load from the local secret store.”
- Distinguish changed files from verified behavior; a file edit is not a passing test.
- Preserve failed and superseded approaches with concise failure evidence so the next session does not repeat them.
- Give every unresolved item its current evidence, reason, impact, next action, and success criteria.
- Use absolute dates when the date is known. Keep timestamps timezone-aware.
- Degrade gracefully when Git, files, permissions, or runtime evidence are unavailable. Label the result `Unknown`; never fabricate it.

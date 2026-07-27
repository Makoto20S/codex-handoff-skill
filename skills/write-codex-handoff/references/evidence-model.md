# Evidence model

## Contents

- [Labels](#labels)
- [Claim rules](#claim-rules)
- [Unresolved item contract](#unresolved-item-contract)
- [History limitations](#history-limitations)

## Labels

- **Verified this session**: Confirmed through commands, files, logs, tests, or direct observation in the current session.
- **User-reported**: Stated by the user but not independently verified in the current session.
- **Prior handoff**: Taken from an earlier handoff and not automatically current.
- **Repository evidence**: Supported by current repository content or Git history.
- **Inference**: Derived from listed evidence; state the basis and uncertainty.
- **Unknown**: Important state that cannot currently be confirmed.

## Claim rules

- Attach a label to material status and outcome claims.
- Do not describe an edited file as verified functionality unless a relevant check passed.
- Record exact commands and summarized outputs only when they actually ran.
- Never fabricate test results, commits, device state, logs, or remote status.
- Do not promote `Prior handoff` or `User-reported` content to `Verified this session` without fresh evidence.
- Convert relative dates such as “yesterday” to an absolute date when the current date is known.
- Preserve useful paths, model identifiers, checkpoints, host labels, and commands only after applying the security policy.

## Unresolved item contract

Write each unresolved item under a level-three heading and include all of:

- **Evidence:** What currently supports the issue.
- **Reason unresolved:** Why the answer or fix is not yet established.
- **Impact:** What remains blocked, risky, or uncertain.
- **Next action:** The smallest concrete action that advances the issue.
- **Success criteria:** Observable conditions that prove resolution.

Use `Unknown` where evidence is missing rather than filling gaps with assumptions.

## History limitations

State explicitly when the full chat, pre-compaction context, old logs, remote state, or earlier artifacts are unavailable. Summarize only visible information; never reconstruct hidden chain-of-thought or system prompts.

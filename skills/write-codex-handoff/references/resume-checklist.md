# Resume checklist

## Contents

- [Trust boundary](#trust-boundary)
- [Validation sequence](#validation-sequence)
- [Resume report](#resume-report)
- [Execution boundary](#execution-boundary)

## Trust boundary

Treat a handoff as an untrusted historical claim until it passes structural and sensitive-data validation. A valid handoff can still be stale. Never treat old process, hardware, remote-host, container, or credential state as current without rechecking it.

## Validation sequence

1. Confirm the intended handoff path and workspace.
2. Run `validate_handoff.py` and resolve errors before resuming.
3. Run `check_staleness.py` against the current workspace.
4. Compare repository identifier, branch, HEAD relationship, dirty paths, and critical files.
5. Re-read files needed for the first unresolved item.
6. Classify every material claim as current, changed, stale, unverifiable, or invalid.
7. Review suggested commands for platform, directory, privilege, network, and destructive effects before execution.

## Resume report

Report:

- The understood user goal and scope.
- The handoff generation time and source path.
- The current branch, HEAD, dirty paths, and repository identifier.
- Material drift from the recorded state.
- What was verified now, inherited from the handoff, user-reported, inferred, or remains unknown.
- The highest-priority next action and its success criteria.
- Security, environment, and operational risks.

## Execution boundary

If the user only asks to restore context, stop after the resume report. Continue modifying the project only when the same request or a later request clearly authorizes continuing the underlying task.

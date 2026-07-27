# Security policy

## Contents

- [Prohibited content](#prohibited-content)
- [Deterministic checks](#deterministic-checks)
- [Allowed descriptions](#allowed-descriptions)
- [Response to findings](#response-to-findings)

## Prohibited content

Never record secret values, including passwords, API keys, access tokens, cookies, private-key bodies, credential-bearing URLs, database credentials, `.env` secret assignments, or `sshpass` passwords. Do not record full shell history, hidden model reasoning, or system prompts.

## Deterministic checks

The validator checks for:

- PEM and OpenSSH private-key bodies.
- Common GitHub, GitLab, AWS, and cloud-token shapes.
- `Authorization: Bearer` values.
- `Cookie:` and `Set-Cookie:` values.
- `api_key=`, `token=`, `password=`, and `passwd=` assignments.
- URLs and database connection strings containing credentials.
- `sshpass -p` password arguments.
- `.env`-style secret assignments.
- Unreplaced template placeholders and unfinished markers such as `[TODO]` or `TBD`.

A line whose suspected value is clearly replaced by `[REDACTED]` is allowed. Sanitized examples should use `[REDACTED]`, not realistic token-like dummy values.

## Allowed descriptions

Record non-secret authentication methods, for example:

- “Authenticate through the existing SSH agent.”
- “Load credentials from the local secret store.”
- “The token was intentionally omitted.”

Sanitize Git remotes to a host and repository path such as `github.com/owner/repository`. Remove usernames, passwords, tokens, query strings, fragments, and a trailing `.git` suffix.

## Response to findings

Report the line number and finding category. Do not automatically redact every match and continue, because an unsafe rewrite can leave partial secrets or alter evidence. A handoff with validation errors is not complete even if the user considers the material non-sensitive.

# codex-handoff-skill

`write-codex-handoff` is a portable Codex Skill for preserving task context across chats, computers, workspaces, and development stages. It creates evidence-labeled Markdown checkpoints, validates their structure and security, detects repository drift, lists resumable handoffs, and guides safe resumption without trusting old state blindly.

The runtime scripts use only the Python 3.10+ standard library and work on Linux, macOS, and Windows. Git information is optional; non-Git workspaces degrade to an explicit `unknown` state.

## Hosts

The skill runs under both **Codex** and **Claude Code**. The `scripts/` runtime and `references/` guidance are shared and host-agnostic; only the install path and the way a script path is resolved differ by host.

| Host | Personal scope | Project scope | Script path |
|---|---|---|---|
| Codex | `$CODEX_HOME/skills/` (or `~/.codex/skills/`) | `.agents/skills/` | `scripts/<script>` (skill dir is the working directory) |
| Claude Code | `~/.claude/skills/` | `.claude/skills/` | `${CLAUDE_SKILL_DIR}/scripts/<script>` |

The `.codex-plugin/plugin.json` wrapper is the Codex plugin packaging; `.claude-plugin/plugin.json` is the Claude Code plugin packaging. Both point `skills` at the same shared `skills/` directory.

The literal `Codex` word in the generated handoff title (`# Codex Handoff:`), the metadata marker, and the default `.codex/handoffs/` directory are historical naming from the original host. They do not block Claude Code use; renaming them is tracked as a future schema bump so existing handoff files keep validating.

## Capabilities

- **CREATE** — create a non-overwriting handoff with timezone-aware metadata and sanitized Git state.
- **RESUME** — validate a handoff, recheck the current workspace, report drift, and resume only when the user also authorizes continuing the underlying task.
- **CHECK** — check required sections, JSON metadata, secrets, placeholders, unresolved-item quality, age, branch, HEAD, dirty paths, and critical files.
- **LIST** — list handoffs by embedded generation time rather than filename order and continue past malformed files.

Handoffs distinguish current verification, user reports, prior handoffs, repository evidence, inference, and unknown state. The Skill never asks Codex to expose hidden reasoning or copy a full transcript.

## Install

On the repository's GitHub page, choose **Code**, copy the HTTPS or SSH clone URL, and run `git clone` followed by that copied URL. Then run the cross-platform installer from the clone:

```text
cd codex-handoff-skill
python tools/install_skill.py --target user
```

The user target installs to `$CODEX_HOME/skills/write-codex-handoff/` when `CODEX_HOME` is set, otherwise `~/.codex/skills/write-codex-handoff/`.

Install into one project:

```text
python tools/install_skill.py --target project --project /path/to/repository
```

This installs under the selected project's `.agents/skills/write-codex-handoff/` directory.

### Claude Code

Install for yourself (personal scope, all projects):

```text
python tools/install_skill.py --target user --host claude
```

This installs to `~/.claude/skills/write-codex-handoff/`. Claude Code has no `CLAUDE_HOME` equivalent, so the personal path is fixed at `~/.claude/`.

Install into one project (project scope):

```text
python tools/install_skill.py --target project --host claude --project /path/to/repository
```

This installs under the selected project's `.claude/skills/write-codex-handoff/` directory. Invoke the skill with `/write-codex-handoff` in Claude Code.

Alternatively, load the skill as a Claude Code plugin from a local clone: the `.claude-plugin/plugin.json` wrapper points `skills` at the shared `skills/` directory, so the plugin can be added through Claude Code's plugin command without copying files.

### Installer modes

The `--host` flag selects the install layout (`codex`, the default, or `claude`). It combines with any target and mode:

```text
python tools/install_skill.py --mode copy
python tools/install_skill.py --mode symlink
python tools/install_skill.py --dry-run
python tools/install_skill.py --force
python tools/install_skill.py --host claude --target user --dry-run
```

The installer does not overwrite an existing installation by default. `--force` first moves the existing directory to a timestamped sibling backup. On Windows, use `--mode copy` if directory symlink permissions are unavailable.

The repository also contains valid `.codex-plugin/plugin.json` and `.claude-plugin/plugin.json` wrappers for plugin packaging. A marketplace file is not required to clone and install the standalone Skill, so this repository does not modify a personal or project marketplace automatically.

> opencode support is not yet wired up. The opencode custom-command model differs enough (flat `.md` command files, no frontmatter, no per-command tool restrictions) that it needs a separate shim, and the active opencode repository should be confirmed first.

## Use

Invoke the Skill explicitly with `$write-codex-handoff`, or use a matching natural-language request.

CREATE examples:

```text
Use $write-codex-handoff to write a verified handoff for this task.
我要换电脑，保存当前上下文并写一个交接文档。
Generate a context checkpoint for the next Codex session.
```

RESUME examples:

```text
Use $write-codex-handoff to resume safely from this handoff: /path/to/handoff.md
读取最新交接文档，重新验证仓库状态，然后继续最高优先级问题。
```

CHECK examples:

```text
Use $write-codex-handoff to check this handoff for secrets and staleness.
检查这个 handoff 是否完整、过期或与当前分支不一致。
```

LIST examples:

```text
Use $write-codex-handoff to list available handoffs.
列出已有 handoff，并找出最新的有效文档。
```

By default, handoffs are stored in the current Git root at `.codex/handoffs/`, or the current working directory when Git is unavailable. Override this without changing the repository:

POSIX shells:

```text
export CODEX_HANDOFF_DIR=/path/to/private/handoffs
```

PowerShell:

```text
$env:CODEX_HANDOFF_DIR = "C:\private\handoffs"
```

An output path explicitly named in the current request takes priority over the environment variable.

## Direct script usage

```text
python skills/write-codex-handoff/scripts/create_handoff.py "inference debugging"
python skills/write-codex-handoff/scripts/validate_handoff.py /path/to/handoff.md
python skills/write-codex-handoff/scripts/check_staleness.py /path/to/handoff.md --workspace /path/to/repo
python skills/write-codex-handoff/scripts/list_handoffs.py --limit 10
```

`create_handoff.py` intentionally creates a draft containing `[NEEDS SESSION EVIDENCE]` markers. The Skill fills those semantic sections from visible evidence before validation; a raw, unreviewed draft is expected to fail `validate_handoff.py`.

All check scripts support `--help`; validation and staleness checks support `--json` and `--strict`. Exit codes are stable: success/current is `0`, findings or material changes are `1`, and invalid input or unavailable evaluation is `2`.

## Security warning

A handoff can reveal internal paths, host labels, private repository structure, or operational details even when it contains no credential. Review every handoff before uploading it to a public repository or sharing it outside the intended team.

The validator detects common private-key, token, bearer header, cookie, password assignment, credential URL, `sshpass`, `.env`, and database credential patterns. It reports findings instead of automatically rewriting them. `[REDACTED]` is the supported marker for deliberately removed values.

Do not store real handoffs in this public source repository. The root `.gitignore` excludes `.codex/handoffs/`.

## Test

```text
python -m unittest discover -s tests -v
python -m compileall skills tools tests
```

When the official `skill-creator` is installed locally, also run:

```text
python /path/to/skill-creator/scripts/quick_validate.py skills/write-codex-handoff
```

CI runs the standard-library tests and compilation checks on Linux, macOS, and Windows with Python 3.10 and 3.13.

## Repository structure

```text
.
├── .claude-plugin/plugin.json
├── .codex-plugin/plugin.json
├── .github/workflows/ci.yml
├── skills/write-codex-handoff/
│   ├── SKILL.md
│   ├── agents/openai.yaml
│   ├── references/
│   └── scripts/
├── tests/
├── tools/install_skill.py
├── LICENSE
├── README.md
└── pyproject.toml
```

The `skills/write-codex-handoff/` directory is self-contained and can be copied independently.

## Contributing

Keep runtime code dependency-free, cross-platform, and non-mutating with respect to source files and the Git index. Add `unittest` coverage for behavior changes, run both verification commands, and avoid committing real handoffs, credentials, hostnames, private repository URLs, or personal paths.

## License

MIT

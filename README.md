# agent-skills

Personal agent skills (Claude Code and other agents that read `SKILL.md`), installable with
[`npx skills`](https://github.com/vercel-labs/skills).

| Skill | What it does |
|---|---|
| [trufflehog-scan](skills/trufflehog-scan/SKILL.md) | Scan uncommitted, staged or given files for secrets with trufflehog (installs it into `~/bin` on request). |
| [commit](skills/commit/SKILL.md) | Stage the intended changes, scan the staged content with trufflehog-scan, commit only when clean. Needs trufflehog-scan. |

## Install

```bash
npx skills add cverbiest/agent-skills                    # from GitHub, all skills
npx skills add cverbiest/agent-skills --skill commit --skill trufflehog-scan
npx skills add ~/personal/agent-skills                   # from this local clone
npx skills add ~/personal/agent-skills -g -a claude-code # global, Claude Code only
```

`commit` calls the scan script through `../trufflehog-scan/`, so install both into the same skills
directory.

## Layout

```
skills/<name>/SKILL.md     # frontmatter: name (= folder name), description
skills/<name>/scripts/     # helper scripts, referenced relative to the skill directory
```

Requirements: `git`, Python 3.8+. trufflehog is downloaded from its GitHub releases on request.

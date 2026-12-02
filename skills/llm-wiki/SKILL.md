---
name: llm-wiki
description: Start an LLM wiki (Karpathy's "LLM Wiki" pattern - a persistent, interlinked markdown wiki the agent builds and maintains from curated sources) in a repo or workspace - create the folders, index.md, log.md and the schema section in CLAUDE.md / AGENTS.md. Use when the user asks to start, set up or initialize an LLM wiki / knowledge wiki here.
---

# Start an LLM wiki

The pattern is defined in Karpathy's gist:
https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f

**Read the gist first** (fetch it); it is the source of truth for the idea, the three layers
(raw sources, wiki, schema), `index.md` / `log.md` and the ingest, query and lint operations.
Do not copy it into the repo; link to it. This skill only adds the setup steps.

## 1. Decide (ask only what you cannot infer)

- **Location**: default `llm-wiki/` at the repo/workspace root, with `llm-wiki/raw/` (sources)
  and `llm-wiki/wiki/` (pages). The gist names no folders; these defaults are this skill's.
  Use another place only when the user asks.
- **Domain**: what the wiki is about (the user's research topic, this codebase, this ops workspace,
  ...). For a code or ops repo, the existing files can be the raw sources: then skip
  `llm-wiki/raw/` and point the schema at those paths instead (read-only for ingest).
- **Schema file**: the agent's instruction file already in use (`CLAUDE.md`, `AGENTS.md`, ...).
  If both exist, use the one that is loaded; never create a second one beside it.

## 2. Create

- `llm-wiki/raw/` (unless the repo's own files are the sources), with a `.gitkeep`.
- `llm-wiki/wiki/index.md`: title, one line on the domain, empty category headings.
- `llm-wiki/wiki/log.md`: first entry in the gist's prefix format, e.g. `## [YYYY-MM-DD] init | LLM wiki started`.
- A `## LLM wiki` section in the schema file (append; keep existing content): link to the gist,
  the folder paths, that `llm-wiki/raw/` is read-only and the agent owns `llm-wiki/wiki/`, the domain, the log-entry
  prefix, and one line each for ingest, query and lint as they apply to this domain.
  Keep it short; the gist has the details.

Do not create entity or topic pages yet: they come from the first ingest.

## 3. Finish

- List what was created. If it is a git repo, commit with the `commit` skill (raw sources can
  hold personal data or secrets: the scan matters here). Large binary sources may belong in
  `.gitignore` or Git LFS: ask.
- Offer the first ingest: "drop a source into `llm-wiki/raw/` and ask me to ingest it".

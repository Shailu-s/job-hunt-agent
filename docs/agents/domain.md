# Domain docs

This repository uses a single domain context.

Before implementation, read root `CONTEXT.md` when present and any relevant ADR
under `docs/adr/`. Their terminology and architectural decisions take priority.
If those files do not exist, proceed without creating placeholders.

Tests, plans, and implementation should use the domain names defined in
`CONTEXT.md`. Surface any conflict with an existing ADR instead of silently
overriding it.

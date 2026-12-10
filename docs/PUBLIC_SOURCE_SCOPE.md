# Public source scope (2026-12-10)

This snapshot contains the existing paper/knowledge service implementation, documentation, synthetic examples and tests.
It excludes local API keys, credentials, personal paper collections, SQLite records, vault exports,
runtime output and the recorded Bike state snapshot. Example contexts are illustrative.

The repository's main branch is a selected initial source publication from the local, previously uncommitted
`codex/paper-only-trial-value` working tree. No local research data or private history was pushed.

Validation: 710 tests passed, 2 skipped; five PDF acquisition/screening handoff fixture tests failed before
the run stopped at its configured failure limit. This is a development snapshot, not an all-tests-passing release.
Tests used injected fixtures rather than a paid live-model benchmark.

For the companion app, install this package in its Python environment and set
`RESEARCH_AGENT_KNOWLEDGE_ROOT` to this checkout when repositories are not adjacent.
The constellation design preview is separately preserved in the application repository's
`codex/knowledge-graph-preview` branch, and should not be confused with verified real-data graph integration.

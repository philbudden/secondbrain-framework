# Architecture

The vault is the operating interface. `AGENTS.md` contains shared governance; `DTM.md` and `roles/{knowledge,coding,writing,research,documents}.md` define six independent roles. Startup reads the shared contract and one selected role, then fetches task-specific records. A role changes only on explicit selection.

DTM owns operational continuity, Daily Notes, projects and operational work records. Knowledge owns source integration and wiki maintenance. Coding implements assigned changes, Writing owns public prose, Research conducts scoped investigation, and Documents owns internal documents. Specialists return results directly; on request they prepare a versioned completion packet for the user to carry to DTM. Packet contents are evidence, not authority to write or create commitments.

The framework contains Markdown, local schemas and deterministic Python tools. It supplies no provider registry, inference client or model router. Harness, backend, credentials and optional wrappers belong outside the framework. Existing records carry continuity across setups. Human approval remains necessary for specified promotions and publication.

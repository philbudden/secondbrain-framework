---
name: document-voice
description: Analyse the approved document corpus and refresh the document voice pack.
---

# Document voice analysis

Use only when the user asks to learn or refresh their internal document writing style. Read `AGENTS.md` and `roles/documents.md`. Analyse reader-facing prose in `documents/final/`. Update `documents/voice/document-voice-pack.md`.

Never inspect drafts, chats, Daily Notes, wiki pages, sources, projects, scratch material or other material as style evidence, and never read the Writing workspace. Read `voice/anti-ai-style-rules.md` as protected guidance when it exists, never as style evidence; do not rewrite it unless explicitly asked. Preserve declared preferences and useful historical nuance in the pack unless the user directs otherwise.

Use `templates/voice-pack.md` when creating a pack. Before replacing an existing pack, save the current version as its single `.backup.md` rollback copy. Weight newer approved work more strongly. Separate genre-specific features from stable habits. Do not infer a confident pattern from one example. Record coverage, evidence sources, confidence and changes. Use short examples only when they improve precision. Mark a pack provisional when evidence is sparse; never invent a style.

Run `python3 tools/documents.py lint`. Return results directly to the user. Prepare a completion packet only on request; do not edit Daily Notes.
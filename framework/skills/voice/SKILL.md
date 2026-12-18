---
name: voice
description: Analyse the approved blog or document corpus in the explicitly selected voice mode.
---

# Voice analysis

Use only when the user asks to learn or refresh their writing style. Select one mode explicitly; ask if the request does not make the mode clear.

- **Blog mode:** read `AGENTS.md` and `roles/writing.md`. Analyse reader-facing prose between publish markers in `writing/ready/` and `writing/published/`. Update `writing/voice/blog-voice-pack.md` and its compatibility mirror `writing/voice/voice-pack.md`.
- **Document mode:** read `AGENTS.md` and `roles/documents.md`. Analyse reader-facing prose in `documents/final/`. Update `documents/voice/document-voice-pack.md`.

Never inspect drafts, chats, Daily Notes, wiki pages, sources, projects, scratch material or other material as style evidence. Read `writing/voice/anti-ai-style-rules.md` as protected guidance, never as style evidence; do not rewrite it unless explicitly asked. Preserve declared preferences and useful historical nuance in the selected pack unless the user directs otherwise.

Use `templates/voice-pack.md` when creating a pack. Before replacing an existing pack, save the current version as its single `.backup.md` rollback copy. Weight newer approved work more strongly; weight published blog work more strongly than ready blog work. Separate genre-specific features from stable habits. Do not infer a confident pattern from one example. Record coverage, evidence sources, confidence and changes. Use short examples only when they improve precision. Mark a pack provisional when evidence is sparse; never invent a style.

Record a blog voice update in `writing/log.md`; run `python3 tools/writing.py lint` for blog mode or `python3 tools/documents.py lint` for document mode. Return results directly to the user. Prepare a completion packet only on request; do not edit Daily Notes.

---
name: blog-voice
description: Analyse the approved blog corpus in the Writing workspace and refresh the blog voice pack.
---

# Blog voice analysis

Use only when the user asks to learn or refresh their public blog writing style. Read `AGENTS.md` and `roles/writing.md`. Analyse reader-facing prose between publish markers in `writing/ready/` and `writing/published/`. Update `writing/voice/blog-voice-pack.md` and its compatibility mirror `writing/voice/voice-pack.md`.

Never inspect drafts, chats, Daily Notes, wiki pages, sources, projects, scratch material or other material as style evidence, and never read the Documents workspace. Read `voice/anti-ai-style-rules.md` as protected guidance when it exists, never as style evidence; do not rewrite it unless explicitly asked. Preserve declared preferences and useful historical nuance in the pack unless the user directs otherwise.

Use `templates/voice-pack.md` when creating a pack. Before replacing an existing pack, save the current version as its single `.backup.md` rollback copy. Weight newer approved work more strongly. Separate genre-specific features from stable habits. Do not infer a confident pattern from one example. Record coverage, evidence sources, confidence and changes. Use short examples only when they improve precision. Mark a pack provisional when evidence is sparse; never invent a style.

Record a blog voice update in `writing/log.md`; run `python3 tools/writing.py lint`. Return results directly to the user. Prepare a completion packet only on request; do not edit Daily Notes.
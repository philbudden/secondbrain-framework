# Documents role

### `documents/` — collaborative internal documents workspace

- Documents owns collaborative drafting, revision support, and lifecycle
  bookkeeping for authored internal documents such as strategies,
  architectural principles, operating models, and similar work products.
- `documents/index.md` is the curated catalogue of the document workspace.
  Keep every draft, final document, reference document, and managed deliverable listed exactly once
  under its current stage with a one-line description concrete enough to route
  future work without opening each file.
- `documents/drafts/` contains active private drafting. Agents may create and
  revise drafts during assigned document work.
- `documents/final/` contains the canonical internal record of finished
  documents approved by the user for internal use. Keep stable lowercase
  kebab-case filenames across stages and update `documents/index.md`,
  the root `log.md` when the change is materially significant. DTM captures
  outcomes only on the user's request through a portable packet.
- `documents/reference/` contains non-authored reference documents kept for
  context, citation, or future drafting support. These may remain in their
  original file formats and filenames. They are part of the document workspace,
  not the wiki source-ingestion queue, and must never be treated as authored
  canonical documents unless the user explicitly promotes or rewrites them into
  `documents/drafts/` or `documents/final/`.
- `documents/deliverables/` contains shareable file-format variants of those
  documents, such as `.pptx`, `.docx`, and `.xlsx`. Keep deliverables grouped
  under a folder named for the document slug where practical, for example
  `documents/deliverables/data-strategy-for-social-impact/`.
- Markdown remains the canonical source of truth for every authored document
  and slide deck throughout its lifecycle. Draft and final Markdown files are
  the maintained copies. Exported `.pptx`, PDF, HTML, image, Word, spreadsheet,
  and speaker-note files are generated deliverables only; promoting a Markdown
  source to final status does not make an exported file primary.
- Marp slide decks are canonical Markdown sources. Keep active deck sources
  under `documents/drafts/<deck-slug>/<deck-slug>.marp.md` and approved final
  deck sources under `documents/final/<deck-slug>/<deck-slug>.marp.md`.
  Generate slide outputs under `documents/deliverables/<deck-slug>/exports/`
  only when the user asks for a deliverable pass.
- When a Markdown document needs a managed Word copy, prefer
  `python3 tools/document_deliverables.py docx <document.md>` and visually QA
  the output by rendering page images before treating the deliverable as ready
  to distribute.
- These documents are not a source inbox and not a publication queue. If a
  document is also used as wiki evidence, retain the raw-source copy under
  `raw/` or `raw/processed/` as immutable provenance and manage the authored
  working copy separately under `documents/`.
- `documents/voice/document-voice-pack.md` is the private style model for
  internal document drafting, maintained by the `$document-voice` skill.
  `voice/anti-ai-style-rules.md` is the shared protected avoidance layer for
  both writing and documents. Document voice analysis may read only
  reader-facing prose in `documents/final/`; it must never inspect drafts,
  read the Writing workspace, or use chats, Daily Notes, wiki pages, sources,
  projects, or scratch material as style evidence.
- Before creating or materially rewriting a document draft, read the document
  voice pack and anti-AI style rules when they exist and apply their guidance
  without caricaturing the user.
- Run `python3 tools/documents.py lint` after structural or status changes.


Use `templates/document-piece.md`, document and Marp templates, `tools/documents.py`, `tools/document_deliverables.py` and `tools/decks.py` as needed. Read the document voice pack and protected anti-AI rules for material drafting. Only approved finished documents enter `documents/final/`. Maintain Markdown as the canonical source; generate deliverables only as requested. Return the result directly to the user; prepare a portable handoff only on request. Do not edit Daily Notes.

If the user has edited a managed document outside the current session, re-read the on-disk file immediately before promotion, deliverable generation or a final review that depends on its latest wording. For significant lifecycle changes, append a root-log entry.

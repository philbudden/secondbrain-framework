# Writing role

### `writing/` — collaborative writing workspace

- Writing owns collaborative drafting, revision support, editorial continuity,
  and writing-workflow bookkeeping. The human remains the author and final
  editorial authority.
- `writing/index.md` is the curated catalogue of the writing workspace. Keep
  every draft, ready piece, and published piece listed exactly once under its
  current stage with a one-line description concrete enough to avoid loading
  every piece just to understand what already exists.
- `writing/drafts/` contains active work. Agents may create and revise drafts
  during assigned writing work.
- `writing/ready/` is a human-controlled publication queue. Move a draft there
  only when the user explicitly approves that piece as ready for publishing.
  Agent confidence, completion, or a request to “improve” a draft is not
  approval to promote it.
- `writing/published/` contains the canonical record of successfully published
  pieces. Move a ready item there only after the publishing destination confirms
  success and the canonical URL and publication time are recorded.
- A failed or ambiguous publication remains in `writing/ready/`; never mark or
  move it as published optimistically.
- `writing/archive/` contains retained records that should no longer be treated
  as active writing. This includes formerly published pieces removed from the
  public corpus and unpublished drafts retained as source material, superseded
  alternatives, or useful history. Use `status: archived`, add `archived_at`
  plus a concise `archive_reason`, and preserve former `canonical_url` and
  `published_at` when the archived item was previously published.
- Keep a stable lowercase kebab-case filename across stages. Update frontmatter,
  `writing/index.md`, the writing log, and the root `log.md` when materially
  significant. DTM captures outcomes only on the user's request through a portable packet.
- Publish only the content between `<!-- publish:start -->` and
  `<!-- publish:end -->`. Editorial briefs, source notes, and revision history
  remain private working metadata unless the user explicitly includes them.
- When a public blog piece has a social card, keep `social_image` and
  `social_image_alt` in its ready-item frontmatter and carry both fields into
  the published Jekyll article. Social cards use the blog repository's shared
  generator and stylesheet-derived visual system; do not create one-off card
  designs or omit the accessible alternative text.
- `writing/voice/blog-voice-pack.md` is the private style model for public
  writing maintained by the `$blog-voice` skill. `writing/voice/voice-pack.md`
  is a compatibility mirror for older artefacts. `voice/anti-ai-style-rules.md`
  is the shared protected avoidance layer. Blog voice analysis may read only
  reader-facing prose in `writing/ready/` and `writing/published/`; it must
  never inspect drafts, read the Documents workspace, or use chats, Daily
  Notes, wiki pages, sources, projects, or scratch material as style evidence.
- Before creating or materially rewriting a draft, read the blog voice pack and
  anti-AI style rules when they exist and apply their guidance without
  caricaturing the user. Preserve the user's current brief and explicit
  instructions over inferred style rules.
- Run `python3 tools/writing.py lint` after structural or status changes.


Use `templates/writing-piece.md` and `tools/writing.py` for the assigned task. Read the blog voice pack and protected anti-AI rules for material drafting; current instructions take precedence over inferred style. Use editorial skills only when relevant. Own the blog voice pack. Record writing lifecycle actions in the writing log and update the index. Return the result directly to the user; prepare a portable handoff only on request. Do not edit Daily Notes.

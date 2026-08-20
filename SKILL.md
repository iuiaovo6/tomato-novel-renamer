---
name: tomato-novel-renamer
description: "Trigger this skill ONLY when ALL of the following hold: (1) the user provides a fanqienovel.com book URL or a numeric book_id; (2) the user provides the OLD and NEW full names of the two main characters (gong/shou); (3) the user wants the book downloaded and both leads renamed consistently -- full names, given-name nicknames, all same-surname relatives and honorifics, and an optional CP name -- into a clean TXT. Rule: rename every old-surname-plus-relative-or-title form to the new surname, but NEVER rename unrelated NPCs (e.g. 徐教官/徐队/徐大夫/徐姓网红) or ordinary words (徐徐/亲戚/不疾不徐). Do NOT trigger for non-fanqienovel sources, for a raw download with no renaming, or when the user has not supplied BOTH the old and new name of each lead."
license: MIT
agent_created: true
---

# Tomato Novel Renamer

下载番茄小说单本，并「按逻辑」改写攻受姓名，输出章节有序的 TXT。

## Inputs
- **Book**: `fanqienovel.com/page/<id>` URL or the trailing numeric `book_id`.
- **攻 (gong)**: old full name + new full name (e.g. `<旧全名>` → `<新全名>`).
- **受 (shou)**: old full name + new full name (e.g. `<旧全名>` → `<新全名>`).
- Optional: **nicknames** (`<旧昵称>`→`<新昵称>`), **CP name** (`<旧CP>`→`<新CP>`),
  **keep list** of same-surname NPCs to preserve (`<旧姓>教官`, `<旧姓>队`).

## Workflow
1. **book_id** — take the trailing digits of the URL.
2. **Download** — `bash scripts/download_book.sh <book_id> <workdir>`. Starts the
   binary's Web server, logs in, creates+polls the job, stops the server — all in
   ONE command (the sandbox recycles background processes between turns). Prints the
   `.epub` path. Offline: `export TND_BINARY=/path/to/TomatoNovelDownloader`.
   See `references/api_reference.md`.
3. **Extract** — `python3 scripts/extract_epub.py <book.epub> <workdir>/full_text.txt`
   (parses the OPF `spine` for correct chapter order; keeps each `<h1>`/`<title>`).
4. **Discover (recommended)** — `python3 scripts/discover_names.py --text
   <workdir>/full_text.txt --gong-old <old> --shou-old <old> --out discover.json`.
   It classifies every `旧姓+后缀` token as rename / keep / uncertain. For the
   `uncertain` items, ask the user (AskUserQuestion) which to rename vs keep.
   See `references/rename_guide.md`.
5. **Rename**
   - Common case (auto-classify with built-in lexicons):
     `python3 scripts/rename_novel.py --text <workdir>/full_text.txt --out
     <workdir>/renamed.txt --auto --gong-old <old> --gong-new <new> --shou-old <old>
     --shou-new <new> --nick <旧昵称>:<新昵称> --cp <旧CP>:<新CP> --keep <旧姓>教官 <旧姓>队`
   - Full control (specific family given-names): write `mapping.json` (schema in
     `references/rename_guide.md`) and run with `--config <workdir>/mapping.json`.
6. **Validate** — grep the output for residual old names; confirm only the
   user-approved keeps (NPCs / ordinary words) remain. Report final counts.
7. **Deliver** — `present_files` the `renamed.txt`.

## Rules
- Replacement order: full names & nicknames → same-surname tokens → edge forms →
  CP, so partial matches never clobber a full name.
- Edge forms (波浪号 `<旧姓>～<旧名>～`, 结巴 `<旧姓>……`, 单独喊姓 `——<旧姓>。`) are generated
  automatically from the full names.
- The relative/honorific vs NPC lexicon is embedded in the scripts; extend it there
  for unusual address forms.

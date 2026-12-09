# app-store-aso lessons

Short-lived notes between runs. A lesson lives here until it is folded into SKILL.md or a reference, then it is deleted.

Format, newest last: `- <date> <app> [proposed|confirmed|open]: symptom -> cause -> fix`.

- **proposed**: seen once. Keep it in mind; do not treat it as a rule.
- **confirmed**: seen again on a second app, or the owner agreed. Follow it, and propose folding it into SKILL.md.
- **open**: a question waiting for evidence; say in the audit whether this run answered it.

Rules for this file: an agent appends only `proposed` (or `open`) entries; only the owner's yes makes an entry `confirmed`, folds
it into SKILL.md or deletes it. Keep it under 15 entries: past that, propose to the owner which ones to fold in or drop.
History: the 30 lessons of 2026-11-28..30 (comic_bubble, who_made_this_movie, la_cabine, unrot) were folded into SKILL.md,
the references and `validate_metadata.py` on 2026-12-09; see git history for the original wording.

- 2026-11-28 comic_bubble [open]: ASC help says the keyword field is "100 bytes", other Apple pages say characters, and the
  validator only warns above 100 UTF-8 bytes -> comic_bubble's CJK fields were trimmed to ~33 characters as a precaution, while
  some zh/vi fields of the four apps are still 102-168 bytes (2026-12-09) -> record what ASC accepts on the first
  `asc metadata push` with such a field; if it counts characters, expand the trimmed CJK keywords.

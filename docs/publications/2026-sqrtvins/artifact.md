# Official template fidelity contract

Retained references: `research/papers/conferences-2026/it-standard-template.docx` and `mnn-example.docx`. Official source URLs are recorded in `requirements.md`. The downloaded reference files remain unchanged. SHA256 and byte-for-byte package comparison are recorded by `build_papers.py` in `docx-build-audit.json`.

## IT-Стандарт

Single A5 portrait section, 148.026 × 210.026 mm. Margins 20.0025 mm all sides. Keep section, document styles, theme, numbering, relationships and conference footer byte-for-byte. The first-page footer is the original conference name; no page numbers. Source first two pages were rendered with Word and inspected at `tmp/publications/template-it/`.

Editable slots in `word/document.xml`: all example content and instruction pages. Clone paragraph patterns from the retained source: UDC (index 1, 14 pt), Russian title (2, uppercase bold 14 pt), author names (3, bold 12 pt), affiliations (4, italic 10 pt), abstract (7, bold 10 pt with original borders), keywords (9, 10 pt), English title/names/affiliation/abstract/keywords (11/12/13/16/18), main text (21, 10 pt Times New Roman, justified, 1.15 lines, 1 cm first-line indent). Headings use bold main-text pattern, unindented. Formula and table patterns are new scholarly content with main-text font sizes. Formulas use editable OMML at 10 pt; tables are black and white. No figures, charts or Excel objects are introduced. All 5 references also appear in the Latin references block.

The title block contains the user-supplied record for Vladislav Dmitrievich Rukavishnikov (23 November 2026), institutional affiliation and e-mail. Full authorship and preferred English spelling remain external metadata checks recorded in `author-data.json`; no fictional coauthors or supervisor are added. Replacing old example content and removing its instructions are intentional. `docProps/core.xml` is additionally editable to remove the template authors' personal metadata. All other package parts are preserve-only. New Word sections, replacement styles or an unrelated design system are prohibited.

Final pagination uses natural flow between the Russian and English front matter, without the additional forced break used during drafting. The English abstract has keepLines enabled. Formula (6) uses two populated OMML n-ary sums with limits i=1 to N. Final Word export: 9 pages; every page visually reviewed, including the final bibliography page occupying over two thirds of the text area. Independent final approval and hashes are in `reviews/final-review.md`.

## MNN

Single A4 portrait section, 210.009 × 297.004 mm, 20.0025 mm margins. Actual example: Times New Roman 12 pt, single spacing, 1 cm body first-line indent, right-aligned author/supervisor/affiliation block, centered uppercase title. The information letter's ambiguous «межстрочный интервал — 1 см» differs from the supplied template's single spacing; follow the actual template and record that interpretation.

The public MNN letter forbids generated text. On 23 November 2026 the user reported that the organizers allow AI as a drafting tool provided a human writes/edits the final manuscript; fully autonomous AI production of scientific results is prohibited. This user-reported clarification is the working basis for preparing `mnn-manuscript.md` and the MNN draft, not an independently verified organizer statement. Final human authorship/editing is not yet confirmed. Do not insert fictional authors, supervisor, originality percentage or signatures.

The full MNN draft uses 12 pt body, formulas, table and references, 0 pt paragraph spacing and the retained single-spacing template. Only document.xml/core.xml changed. Final Word export has 2 filled A4 pages, 3 editable OMML formulas and 1 table, 5 references in first-citation order. Both pages were visually inspected and independently approved in `reviews/mnn-final-review.md`; hashes and structural checks are in `mnn-layout-audit.json`. Missing supervisor data remains an explicit placeholder by the user's direct instruction on 23 November. Scientific/layout readiness and author-side submission conditions are reported separately.

`mnn-2026-author-template.docx` is a one-page authoring blank copied from the retained template. It contains supplied author metadata and placeholders only, with no scientific body. It preserves all package parts except document.xml/core.xml, keeps A4/20 mm/TNR12, and was visually checked through Word/PDF/PNG. Its one-page size is intentional for an empty template and does not satisfy the 2–3-page submission requirement; final compliance must be checked after the author supplies text. `mnn-template-audit.json` records its provenance.

## Rendering

Packaged `render_docx.py` was attempted and failed because LibreOffice is absent. Installed Microsoft Word exported both references successfully through read-only COM automation, and Poppler rendered their PDFs. Use the same Word→PDF→PNG path for final artifacts, then inspect every page. No source template is saved by Word.

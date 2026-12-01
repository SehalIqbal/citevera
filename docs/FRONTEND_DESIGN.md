# Frontend design: "Stamp Desk"

Chosen by the team. This file is the spec for the citation-check page.

## Name

- **"citevera" is a working name.** It lives in ONE file,
  [frontend/src/brand.js](../frontend/src/brand.js), so it is easy to rename.
  - The browser tab title and description in `frontend/index.html` cannot read a
    JavaScript file before the page loads, so they hold the same name as plain text.
    Rename them together with `brand.js`.

## Fonts (Google Fonts)

- **Bricolage Grotesque** 400, 600, 800: all normal text and headings.
- **Space Mono** 700: stamps and small labels.

## Colors

| Use | Color |
|---|---|
| paper (page background) | `#F4ECD8` |
| card | `#FFFDF5` |
| ink (main text, borders) | `#1D2B53` |
| secondary text | `#34406B` |
| small-label text | `#5B4A2E` |
| text box fill | `#FBF6E6` |

### Verdict stamps

The border and text color is the stamp; the tint is the note box behind it.

| Stamp | Internal value | Border + text | Note tint |
|---|---|---|---|
| SUPPORTED | `supported` | `#1B6B43` | `#E1F2E6` |
| NEEDS A LOOK | `cannot tell` (the Judge's answer) | `#8A5300` | `#FBEBC0` |
| CONTRADICTED | `contradicted` | `#7A1E5C` | `#F4DDEB` |
| RETRACTED | `retracted = true` (shown instead of the verdict stamp) | `#B3261E` | `#F8DEDB` |
| COULD NOT VERIFY (was NO MATCH) | `could not verify` | `#34406B` | `#E3E7F5` |
| SKIPPED | `not checked: table or fragment` | `#4A5568` | `#ECE8DC` |
| ERROR | `status = error` | the COULD NOT VERIFY style, with the word ERROR | |

**Contrast** (checked; WCAG needs 4.5:1 for normal text):
- every stamp color is at least 5.1:1 on its tint and at least 6.2:1 on the card;
- ink is at least 10.7:1 on every tint;
- white on the red button is 6.5:1;
- the small-label color is 7.2:1 on paper.

## Page, top to bottom

1. **Header:** the logo (a dashed circle with a red check mark), the wordmark, and a
   small "FRIENDS BETA" tag rotated 3deg.
2. **Hero:**
   - Left: the small mono label "CITATION CHECKER", the headline "Every citation gets
     a stamp.", one sentence, and three pills: "1 Is it real?", "2 Was it
     retracted?", "3 Does it back you up?".
   - Right: the draft card, rotated -1deg, with a 3px ink border and an 8px offset ink
     shadow. It holds the labelled text area "Paste your draft and its reference
     list", the outline button "Upload .docx or .txt", and the filled button "Stamp my
     citations" (`#B3261E`, white text, 3px offset shadow).
3. **Summary tiles:** dashed 2px ink border.
4. **"Your stamped citations":** the cards, the ones that need attention first.
5. **Footer:** "Citevera points out citations for a human to check. It never accuses
   anyone."

### Fixed texts (F2)

- **COULD NOT VERIFY note:** "We could not match this reference to a paper. The paper may
  be real: please check the reference. A data source may also have been rate limited
  (see the notes)."
- **Low confidence:** a "supported" verdict with confidence "low" shows the stamp
  "SUPPORTED (LOW CONFIDENCE)" and "We could not fully confirm this: please read the
  paper." (display only; it stays in the Supported filter).
- **Retraction not checked:** for an arXiv DOI, "Not checked: arXiv papers have no
  retraction data in our source. This does not mean the paper is fine or retracted."
  (There are similar sentences for another unknown DOI and for no DOI.)
- **No citations:** "No citations found. Does your draft end with a 'References'
  heading? We read numbered [1] or author-year references after it."
- **"How to read this":** a box that opens and closes, with one line per stamp (in
  verdicts.js, HOW_TO_READ).
- **Summary:** each citation is counted once (Retracted > Contradicted > Could not
  verify > Error > Needs a look > Supported > Skipped), the line "N need attention, M
  look fine", and the run time, model tokens (when reported) and "cost: price not set".
- **Limit:** a visible message when a draft has more citations than the per-run limit;
  those citations show SKIPPED, "over the limit of N per run".

## Citation card

- 2px ink border, radius 14.
- **Top row:** the stamp (rotated -3deg, 3px border, Space Mono 16px, letter-spaced)
  and "CITATION n".
- The citing sentence (19px, weight 600), then the reference line.
- **A tinted note box:** the evidence quote, the retraction line, or the reason it was
  skipped. When the Retraction Checker's note "the DOI in your reference belongs to a
  retracted paper …" exists, it is shown here next to the RETRACTED stamp, not only
  under "Show notes".

## Rules

- Real `<button>`, `<label>` and `<textarea>` elements.
- Contrast at least 4.5:1.
- Touch targets at least 44px.
- No emoji. Icons are inline SVG.
- Works at phone width.

## Behaviour that must stay

Paste and .txt / .docx upload, the progress line, the filters, the order (needs
attention first), the links, "Show notes", the warnings, the TEST MODE banner, and the
same API calls. The internal verdict values (for example `cannot tell`) do not change;
only the words on screen do.

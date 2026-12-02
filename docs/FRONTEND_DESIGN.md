# Frontend design: plain look (F3)

This replaces the earlier "Stamp Desk" design (fancy fonts, tilted stamps, offset
shadows); friends found it too fancy and the output too complicated. The old version
is in Git history.

## Name

- "citevera" is a working name, kept in [frontend/src/brand.js](../frontend/src/brand.js).
  The browser tab title in `frontend/index.html` holds the same name as plain text;
  rename both together.
- The header shows the name and a small plain "Beta".

## Look

- **Font:** the system sans-serif (no web fonts).
- **Colors:**

  | Use | Color |
  |---|---|
  | page background | `#F5F6F8` |
  | cards | `#FFFFFF` |
  | 1px borders | `#D0D5DD` |
  | text | `#1F2937` |
  | grey text | `#4B5563` |
  | primary button and links | `#1D4ED8` |
  | focus outline | `#2563EB` |

- 8px corners. No tilt, no offset shadows, no dashed borders.
- **Verdict badges:** plain, solid, white text. All are at least 6.3:1.

  | Badge | Color |
  |---|---|
  | SUPPORTED | `#1B6B43` |
  | NEEDS A LOOK | `#8A5300` |
  | CONTRADICTED | `#7A1E5C` |
  | RETRACTED | `#B3261E` |
  | COULD NOT VERIFY | `#34406B` |
  | ERROR | `#34406B`, the COULD NOT VERIFY color |
  | SKIPPED | `#4A5568` |

- **Rules:**
  - all text at least 4.5:1, and control borders at least 3:1 (`#6B7280`);
  - a visible keyboard focus outline;
  - buttons and links at least 44px high;
  - it works at phone width;
  - real `<button>`, `<label>`, `<textarea>` and `<details>` elements.

## Page

1. **Title and intro:** a one-line title ("Check the citations in your draft") and one
   short line saying what the tool does.
2. **The draft box:**
   - a large plain textarea, full width, `max(360px, 50vh)` high, vertical resize,
     16px text, a 1px grey border and a blue focus outline;
   - long text scrolls inside the box;
   - placeholder: "Paste your draft with its reference list here, or upload a file."
3. **Under the box:** "Upload .docx or .txt" (secondary), "Clear" (a text button, shown
   when there is text or a file label), the word count, and on the right "Check
   citations" (primary). A chosen file's text is put into the box with its paragraph
   breaks kept.
4. **Results:**
   - one summary sentence ("9 citations checked: 7 need attention, 1 look fine, 1
     skipped.");
   - a small grey line with the run time, the model tokens and "price not set";
   - warnings as a plain yellow notice;
   - one row of filter buttons with counts: All, plus each badge that has at least one
     card. A card is in the filter of its badge;
   - "How to read this", closed at first.
5. **Cards** (needs attention first):
   - the badge, the user's sentence, and one line "Why: …" (the review reason);
   - everything else is under "Show details", closed at first: the evidence (the
     retraction text, why it was skipped, could-not-verify, low confidence, the
     quote), the matched paper and links, the retraction line, the support check,
     confidence, rounds and notes.
6. **Kept:** the "No citations found" message, the over-the-limit message and the TEST
   MODE notice.

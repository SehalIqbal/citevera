# Frontend design: Stamp Desk colours, F3 layout, no tilt (F4)

F4 puts the Stamp Desk colours back on the simple F3 layout. Friends found the
first Stamp Desk page hard to read (tilted stamps, mono letters, offset shadows)
but liked its colours, and found the plain F3 look too plain. The layout below is
unchanged from F3; only the look changed. Older versions are in Git history.

## Name

- "citevera" is a working name, kept in [frontend/src/brand.js](../frontend/src/brand.js).
  The browser tab title in `frontend/index.html` holds the same name as plain text;
  rename both together.
- The header shows the logo (a dotted circle with a red check), the name, and a small
  plain "Friends beta" pill (not tilted).

## Look

- **Fonts:** Bricolage Grotesque (Google Fonts, 600 and 800) for the title, headings
  and the name only; body text uses the system sans-serif. No Space Mono, no small
  all-caps labels. All text at least 14px, except the word count.
- **Colours:**

  | Use | Colour |
  |---|---|
  | page (cream) | `#F4ECD8` |
  | cards | `#FFFDF5` |
  | text box | `#FBF6E6` |
  | ink: main text, 2px borders, primary button, links | `#1D2B53` |
  | secondary text | `#34406B` |
  | label text (detail labels, "Friends beta") | `#5B4A2E` |
  | focus outline (3px, 2px outside the border) | `#B3261E` |

- **Boxes:** the draft box, cards, buttons, filters and "How to read this" have a 2px
  navy border and 12px corners. Cards have a soft shadow only. No tilt, no hard offset
  shadows, no dashed borders.
- **Verdict badges:** stamp-style: the stamp colour for the text and a 2px border, on
  its tint; bold, 14px; not rotated.

  | Badge | Text and border | Tint | Contrast |
  |---|---|---|---|
  | SUPPORTED | `#1B6B43` | `#E1F2E6` | 5.6:1 |
  | NEEDS A LOOK | `#8A5300` | `#FBEBC0` | 5.3:1 |
  | CONTRADICTED | `#7A1E5C` | `#F4DDEB` | 7.6:1 |
  | RETRACTED | `#B3261E` | `#F8DEDB` | 5.1:1 |
  | COULD NOT VERIFY (and ERROR) | `#34406B` | `#E3E7F5` | 8.1:1 |
  | SKIPPED | `#4A5568` | `#ECE8DC` | 6.1:1 |

- **Notices:** warnings on the NEEDS A LOOK tint, errors on the RETRACTED tint.
- **Rules:**
  - all text at least 4.5:1, and borders and the focus outline at least 3:1;
  - a visible keyboard focus outline;
  - buttons and links at least 44px high;
  - it works at phone width;
  - real `<button>`, `<label>`, `<textarea>` and `<details>` elements.

## Page

1. **Title and intro:** a one-line title ("Check the citations in your draft") and one
   short line saying what the tool does.
2. **The draft box:**
   - a large plain textarea, full width, `max(360px, 50vh)` high, vertical resize,
     16px text, the cream text-box colour, a 2px navy border, 12px corners and a red
     focus outline;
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
     card. A card is in the filter of its badge, except that a SUPPORTED (LOW
     CONFIDENCE) card is in "Needs a look", as the summary sentence counts it (F5);
   - "How to read this", closed at first.
5. **Cards** (needs attention first):
   - the badge, the user's sentence, and one line "Why: …" (the review reason);
   - everything else is under "Show details", closed at first: the evidence (the
     retraction text, why it was skipped, could-not-verify, low confidence, the
     quote), the matched paper and links, the retraction line, the support check,
     confidence, rounds and notes.
6. **Kept:** the "No citations found" message, the over-the-limit message and the TEST
   MODE notice.

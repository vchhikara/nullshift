# Board package: internal files

The folder above holds the four files for the board: the deck, the brief, the one-page summary and the question sheet. This folder holds what is needed to check and rebuild them. The board does not need it.

| Path | Purpose |
|---|---|
| `fact-check.md` | Each number or claim, its source file and line, and the check result |
| `src/` | HTML and CSS sources of the three PDFs |
| `build_pdfs.py` | Renders the PDFs and clears the tool metadata. Run `uv run --with weasyprint --with pypdf python docs/board/internal/build_pdfs.py` |
| `deck/` | Deck sources: `build.js` (the slides and speaker notes), `make_art.py` (background art), `icons.js` (icons), `preview.py` (text-fit check), `art/` (generated images) |
| `img/` | Screenshots of the review screens used on slide 6 |

## Rebuild the deck

In a scratch folder run `npm install pptxgenjs react-icons react react-dom sharp`. Copy `deck/` there, set `NODE_PATH` to its `node_modules`, then run `node build.js`. The script writes `docs/board/NullShift-board-deck.pptx`. It reads the pptx tool folder for the theme step. Adjust the `SK` path at the top.

## How to present

- **10 minutes:** slides 1, 2, 3, 5, 9, 10, 11. Say the limits on slides 9 and 11 aloud.
- **20 minutes:** add slides 4, 6, 7, 8.
- **30 minutes:** all 12 slides and 5 minutes for questions from the question sheet.

## Rules used

- Only facts that the repository shows. No cost, date, customer or market figure.
- Plain words. Each term is explained on first use. The brief ends with a glossary.
- No eyebrow labels. No slide asks for a decision.
- The package files carry no file paths, no source columns and no tool metadata. The sources are in `fact-check.md`.

## Limits

- The deck was checked with a script that measures text fit and draws a rough layout from the file. It was never opened in PowerPoint or LibreOffice, because this computer has no Impress component. Open the deck once and page through it before the meeting. Shadows, arrows and the charts were not seen in a real renderer.
- The PDFs were rendered with WeasyPrint and looked at as images.
- All data behind the results is synthetic.

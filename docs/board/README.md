# Board materials

Information only. The materials ask the board for no decision. Every number is listed with its source in `fact-check.md`.

| File | Purpose |
|---|---|
| `NullShift-board-deck.pptx` | 12 slides with speaker notes on every slide |
| `NullShift-board-brief.pdf` | Brief for the board to read before the meeting (5 pages with the cover) |
| `NullShift-one-page-summary.pdf` | One page: problem, solution, results, status, risks, options |
| `NullShift-board-questions.pdf` | 20 likely questions with honest answers and the evidence file for each |
| `fact-check.md` | Each claim, its source file and line, and the check result |
| `src/` | HTML and CSS sources of the three PDFs |
| `build_pdfs.py` | Renders the PDFs. Run `uv run --with weasyprint python docs/board/build_pdfs.py` |
| `img/` | Screenshots used on slide 6 |

## How to present

- **10 minutes:** slides 1, 2, 3, 5, 9, 10, 11. Say the limits on slides 9 and 11 aloud.
- **20 minutes:** add slides 4, 6, 7, 8.
- **30 minutes:** all 12 slides and 5 minutes for questions from the question sheet.

## Rules used

- Only facts that the repository shows. No cost, date, customer or market figure.
- Plain words. Each term is explained on first use. The brief ends with a glossary.
- The deck has no eyebrow labels. No slide asks for a decision.

## Limits

- The deck was checked with a script that measures text fit and draws a rough layout. It was not opened in PowerPoint or LibreOffice (this computer has no Impress component). Open the deck once and page through it before the meeting. The charts and arrows on slides 2, 4, 8 and 9 were not seen in a real renderer.
- The three PDFs were rendered with WeasyPrint and looked at as images.
- All data behind the results is synthetic.

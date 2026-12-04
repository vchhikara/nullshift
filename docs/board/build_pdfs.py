"""Render the three board PDFs from src/*.html. Run: uv run --with weasyprint python docs/board/build_pdfs.py"""
from pathlib import Path
import weasyprint

here = Path(__file__).parent
for name, out in (("brief", "NullShift-board-brief.pdf"), ("summary", "NullShift-one-page-summary.pdf"), ("qa", "NullShift-board-questions.pdf")):
    weasyprint.HTML(str(here / "src" / f"{name}.html")).write_pdf(str(here / out))
    print("wrote", out)

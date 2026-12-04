"""Render the three board PDFs from src/*.html and clear the tool metadata.
Run: uv run --with weasyprint --with pypdf python docs/board/internal/build_pdfs.py"""
from pathlib import Path
import io
import weasyprint
from pypdf import PdfReader, PdfWriter

here = Path(__file__).parent
out_dir = here.parent
for name, out, title in (("brief", "NullShift-board-brief.pdf", "NullShift board brief"),
                         ("summary", "NullShift-one-page-summary.pdf", "NullShift one-page summary"),
                         ("qa", "NullShift-board-questions.pdf", "NullShift board questions")):
    raw = weasyprint.HTML(str(here / "src" / f"{name}.html")).write_pdf()
    reader = PdfReader(io.BytesIO(raw))
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    writer.add_metadata({"/Title": title, "/Author": "NullShift", "/Producer": "", "/Creator": ""})
    with open(out_dir / out, "wb") as f:
        writer.write(f)
    print("wrote", out)

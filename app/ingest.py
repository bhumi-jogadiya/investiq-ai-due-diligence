"""PDF to text (per page) and text to chunks."""
import pymupdf


def extract_pages(data: bytes) -> list[str]:
    """Return one string per page, with words on the same visual row joined.

    Plain get_text() often puts every table cell on its own line, which loses
    which number belongs to which label. Grouping words by their vertical
    position rebuilds the rows.
    """
    pages = []
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        if doc.needs_pass:
            raise ValueError("The PDF is password protected.")
        for page in doc:
            words = sorted(page.get_text("words"), key=lambda w: ((w[1] + w[3]) / 2, w[0]))
            rows, current, last_y = [], [], None
            for w in words:
                y = (w[1] + w[3]) / 2
                if last_y is not None and abs(y - last_y) > 3:
                    rows.append(current)
                    current = []
                current.append(w)
                last_y = y
            if current:
                rows.append(current)
            pages.append("\n".join(" ".join(w[4] for w in sorted(r, key=lambda w: w[0])) for r in rows))
    if not any(p.strip() for p in pages):
        raise ValueError("No text found. This looks like a scanned PDF; run OCR on it first.")
    return pages


def chunk_pages(pages: list[str], size: int = 150, overlap: int = 30) -> list[tuple[int, str]]:
    """Split into (page_number, text). A chunk never crosses a page, so citations stay exact."""
    chunks = []
    for number, text in enumerate(pages, start=1):
        words = text.split(" ")
        start = 0
        while start < len(words):
            piece = " ".join(words[start:start + size]).strip()
            if piece:
                chunks.append((number, piece))
            if start + size >= len(words):
                break
            start += size - overlap
    return chunks

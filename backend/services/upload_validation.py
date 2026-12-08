"""Content checks for exhibitor uploads (research R7): the extension alone proves nothing."""

import io
import zipfile

from pypdf import PdfReader

MAX_PDF_PAGES = 300


class InvalidUpload(ValueError):
    """The file's content does not match its type; the message is safe to show."""


def check_pdf(content: bytes) -> None:
    if not content.startswith(b"%PDF-"):
        raise InvalidUpload("File is not a valid PDF.")
    try:
        pages = len(PdfReader(io.BytesIO(content)).pages)
    except Exception as exc:  # pypdf raises many types for damaged files
        raise InvalidUpload("File is not a valid PDF.") from exc
    if pages == 0:
        raise InvalidUpload("File is not a valid PDF.")
    if pages > MAX_PDF_PAGES:
        raise InvalidUpload(f"PDF has more than {MAX_PDF_PAGES} pages ({pages}).")


def check_docx(content: bytes) -> None:
    buffer = io.BytesIO(content)
    if not zipfile.is_zipfile(buffer):
        raise InvalidUpload("File is not a valid Word document.")
    try:
        with zipfile.ZipFile(buffer) as archive:
            names = set(archive.namelist())
    except zipfile.BadZipFile as exc:
        raise InvalidUpload("File is not a valid Word document.") from exc
    if "word/document.xml" not in names:
        raise InvalidUpload("File is not a valid Word document.")


def check_txt(content: bytes) -> None:
    try:
        content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InvalidUpload("Text file must be UTF-8.") from exc


CHECKS = {".pdf": check_pdf, ".docx": check_docx, ".txt": check_txt}


def check_content(ext: str, content: bytes) -> None:
    """Run the check for this extension; the caller has already limited the extensions."""
    CHECKS[ext](content)

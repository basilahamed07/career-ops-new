"""Read the text out of an uploaded resume (PDF, DOCX, TXT, MD). No shell, no XML parser, strict size caps."""
import html
import io
import os
import re
import shutil
import subprocess
import tempfile
import zipfile

DEFAULT_TYPES = ["pdf", "docx", "txt", "md"]
DOCX_PART_MAX = 8 * 1024 * 1024   # biggest word/document.xml we will read (uncompressed)


class ResumeFileError(Exception):
    """The file cannot be used; the message is in plain words."""


def _ext(filename):
    return os.path.splitext(os.path.basename(filename or ""))[1].lower().lstrip(".")


def _is_docx(data):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return "word/document.xml" in z.namelist()
    except (zipfile.BadZipFile, OSError, ValueError, NotImplementedError):
        return False


def _decode(data):
    if b"\x00" in data:
        return None
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None


def sniff(data, filename, allowed=None):
    """Return "pdf"|"docx"|"txt"|"md" by CONTENT; the extension must agree. Raises ResumeFileError."""
    allowed = [a.lower() for a in (allowed or DEFAULT_TYPES)]
    ext = _ext(filename)
    if not data:
        raise ResumeFileError("The file is empty.")
    if ext == "doc":
        raise ResumeFileError("Old .doc files are not supported. Save it as DOCX, PDF or TXT and upload again.")
    if data[:5] == b"%PDF-":
        kind = "pdf"
    elif data[:4] == b"PK\x03\x04":
        if not _is_docx(data):
            raise ResumeFileError("This looks like a zip file, not a Word (DOCX) resume.")
        kind = "docx"
    elif _decode(data) is not None:
        kind = "md" if ext == "md" else "txt"
        if ext not in ("txt", "md"):
            raise ResumeFileError("The file name ends in .%s but it holds plain text. Rename it to .txt." % (ext or "?"))
    else:
        raise ResumeFileError("This file is not a PDF, DOCX, TXT or MD resume.")
    if kind in ("pdf", "docx") and ext != kind:
        raise ResumeFileError("The file name (.%s) does not match its content (%s). Please check the file." % (ext or "none", kind.upper()))
    if kind not in allowed:
        raise ResumeFileError("This file type is not allowed. Use: %s." % ", ".join(a.upper() for a in allowed))
    return kind


def _pdf_text(data, timeout):
    exe = shutil.which("pdftotext")
    if not exe:
        raise ResumeFileError("This server can't read PDFs. Upload DOCX or TXT.")
    fd, tmp = tempfile.mkstemp(suffix=".pdf", prefix="resume-")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
        try:
            p = subprocess.run([exe, "-enc", "UTF-8", "-nopgbrk", tmp, "-"], capture_output=True,
                               timeout=timeout, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            raise ResumeFileError("Reading the PDF took too long. Try a simpler file or upload DOCX or TXT.")
        if p.returncode != 0:
            raise ResumeFileError("This PDF could not be read. Is it damaged or password-protected?")
        return p.stdout.decode("utf-8", "replace")
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass


def _docx_text(data):
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            info = z.getinfo("word/document.xml")
            if info.file_size > DOCX_PART_MAX:
                raise ResumeFileError("This Word file is too large to read safely.")
            with z.open(info) as f:
                xml = f.read(DOCX_PART_MAX + 1)
    except ResumeFileError:
        raise
    except (zipfile.BadZipFile, KeyError, OSError, ValueError, NotImplementedError, RuntimeError):
        raise ResumeFileError("This Word file could not be read.")
    if len(xml) > DOCX_PART_MAX:
        raise ResumeFileError("This Word file is too large to read safely.")
    s = xml.decode("utf-8", "replace")
    s = re.sub(r"<w:tab\s*/>", "\t", s)
    s = re.sub(r"<w:(?:br|cr)\b[^>]*/>", "\n", s)
    s = re.sub(r"</w:p>", "\n", s)
    s = re.sub(r"<w:instrText[^>]*>[^<]*</w:instrText>", "", s)
    s = re.sub(r"<[^>]*>", "", s)
    return html.unescape(s)


def _clean(text):
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = "".join(c for c in text if c in "\n\t" or ord(c) >= 32)
    lines = [re.sub(r"[ \t]+$", "", l) for l in text.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def extract(data, filename, settings):
    """{"text","kind","chars"}; raises ResumeFileError. Uses settings: allowed_types, resume_text_min/max_chars, pdftotext_timeout_secs."""
    settings = settings or {}
    kind = sniff(data, filename, settings.get("allowed_types"))
    if kind == "pdf":
        text = _pdf_text(data, settings.get("pdftotext_timeout_secs", 30))
    elif kind == "docx":
        text = _docx_text(data)
    else:
        text = _decode(data) or ""
    text = _clean(text)
    lo = int(settings.get("resume_text_min_chars", 200))
    hi = int(settings.get("resume_text_max_chars", 60000))
    if len(text) < lo:
        raise ResumeFileError("Almost no text could be read from this file (%d characters; at least %d needed). "
                              "A scanned PDF has no text: upload a DOCX or TXT instead." % (len(text), lo))
    if len(text) > hi:
        raise ResumeFileError("The resume text is too long (%d characters; the limit is %d)." % (len(text), hi))
    return {"text": text, "kind": kind, "chars": len(text)}

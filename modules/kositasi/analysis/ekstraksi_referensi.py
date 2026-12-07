import csv
import hashlib
import logging
import re
from pathlib import Path

import fitz

LOGGER = logging.getLogger(__name__)

REFERENCE_HEADING = re.compile(
    r"^\s*(?:\d+(?:\.\d+)*[.)]?\s+)?"
    r"(?:references|bibliography|works cited|literature cited|daftar pustaka)\s*$",
    re.IGNORECASE,
)
NUMBERED_REFERENCE = re.compile(r"^\s*(?:\[\d{1,4}\]|\d{1,4}[.)])\s*(.*)$")
YEAR_PATTERN = re.compile(r"\b((?:19|20)\d{2})[a-z]?\b", re.IGNORECASE)
DOI_PATTERN = re.compile(
    r"(?:https?://(?:dx\.)?doi\.org/|doi\s*:\s*)?(10\.\d{4,9}/[-._;()/:A-Z0-9]+)",
    re.IGNORECASE,
)

REFERENCE_FIELDS = [
    "source_pdf",
    "source_title",
    "source_year",
    "reference_text",
    "reference_key",
    "reference_title",
    "reference_authors",
    "reference_year",
    "doi",
]
FAILURE_FIELDS = ["source_pdf", "source_title", "error"]


def normalize_reference(reference_text, doi=""):
    if doi:
        return "doi:" + doi.casefold().strip().rstrip(".,;)")
    value = re.sub(r"^\s*(?:\[\d+\]|\d+[.)])\s*", "", reference_text)
    return re.sub(r"[^a-z0-9]+", "", value.casefold())


def _reference_region(text):
    lines = text.splitlines()
    start = None
    for index, line in enumerate(lines):
        if REFERENCE_HEADING.match(line.strip()):
            start = index + 1
            break
    if start is None:
        return ""

    ending = re.compile(
        r"^\s*(?:appendix(?:es)?|acknowledg(?:e)?ments|author contributions|"
        r"conflict of interest|funding|supplementary materials)\s*$",
        re.IGNORECASE,
    )
    end = len(lines)
    for index in range(start, len(lines)):
        if ending.match(lines[index].strip()):
            end = index
            break
    return "\n".join(lines[start:end])


def _split_references(region):
    references = []
    current = ""
    for line in region.splitlines():
        cleaned = re.sub(r"\s+", " ", line).strip()
        if not cleaned:
            continue
        match = NUMBERED_REFERENCE.match(cleaned)
        if match:
            if current.strip():
                references.append(current.strip())
            current = match.group(1).strip()
        elif current:
            current += " " + cleaned
        elif len(cleaned) > 25:
            current = cleaned

    if current.strip():
        references.append(current.strip())

    return [
        re.sub(r"\s+", " ", reference).strip(" \t\r\n")
        for reference in references
        if len(re.sub(r"\s+", " ", reference).strip()) >= 20
    ]


def _parse_metadata(reference_text):
    doi_match = DOI_PATTERN.search(reference_text)
    doi = doi_match.group(1).rstrip(".,;)]") if doi_match else ""
    year_match = YEAR_PATTERN.search(reference_text)
    year = year_match.group(1) if year_match else ""
    authors = ""
    title = ""

    if year_match:
        apa_date = re.search(r"\(((?:19|20)\d{2})[a-z]?\)\.?\s*", reference_text, re.IGNORECASE)
        if apa_date:
            year = apa_date.group(1)
            authors = reference_text[:apa_date.start()].strip(" .,:;()[]")[:240]
            suffix = reference_text[apa_date.end():].strip()
            if suffix and not suffix.lower().startswith(("doi", "https://doi.org")):
                title_candidate = re.split(r"(?<=[.!?])\s+", suffix, maxsplit=1)[0].strip(" .")
                if 8 <= len(title_candidate) <= 240:
                    title = title_candidate

    return title, authors, year, doi


def _source_metadata(status_csv):
    metadata = {}
    with status_csv.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            if (row.get("status_pdf") or "").strip().casefold() != "berhasil":
                continue
            file_name = Path((row.get("file_pdf") or "").replace("\\", "/")).name
            if file_name and file_name not in metadata:
                metadata[file_name] = {
                    "source_title": (row.get("title") or "").strip(),
                    "source_year": (row.get("year") or "").strip(),
                }
    return metadata


def extract_references(data_dir):
    data_dir = Path(data_dir)
    pdf_dir = data_dir / "pdf"
    status_csv = data_dir / "status_pdf.csv"
    output_csv = data_dir / "referensi_ekstraksi.csv"
    failure_csv = data_dir / "pdf_gagal_diproses.csv"

    source_metadata = _source_metadata(status_csv)
    references = []
    failures = []
    seen = set()

    for pdf_path in sorted(pdf_dir.rglob("*.pdf")):
        source = source_metadata.get(pdf_path.name, {})
        try:
            with fitz.open(pdf_path) as document:
                text = "\n".join(page.get_text() for page in document)
            if not text.strip():
                raise ValueError("PDF tidak memiliki teks yang dapat diekstrak")

            region = _reference_region(text)
            if not region.strip():
                raise ValueError("Bagian References/Bibliography tidak ditemukan")

            for citation in _split_references(region):
                title, authors, year, doi = _parse_metadata(citation)
                normalized = normalize_reference(citation, doi)
                if not normalized:
                    continue
                citation_id = (pdf_path.name, normalized)
                if citation_id in seen:
                    continue
                seen.add(citation_id)
                references.append(
                    {
                        "source_pdf": pdf_path.name,
                        "source_title": source.get("source_title", ""),
                        "source_year": source.get("source_year", ""),
                        "reference_text": citation,
                        "reference_key": normalized,
                        "reference_title": title,
                        "reference_authors": authors,
                        "reference_year": year,
                        "doi": doi,
                    }
                )
        except (fitz.FileDataError, fitz.EmptyFileError, OSError, RuntimeError, ValueError) as error:
            LOGGER.warning("Gagal memproses %s: %s", pdf_path.name, error)
            failures.append(
                {
                    "source_pdf": pdf_path.name,
                    "source_title": source.get("source_title", ""),
                    "error": str(error),
                }
            )

    data_dir.mkdir(parents=True, exist_ok=True)
    with output_csv.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=REFERENCE_FIELDS)
        writer.writeheader()
        writer.writerows(references)
    with failure_csv.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FAILURE_FIELDS)
        writer.writeheader()
        writer.writerows(failures)

    LOGGER.info(
        "Ekstraksi selesai: %s referensi dari %s PDF; %s PDF gagal",
        len(references),
        len(list(pdf_dir.rglob("*.pdf"))),
        len(failures),
    )
    return {
        "references": len(references),
        "unique_references": len({row["reference_key"] for row in references}),
        "processed_pdfs": len(list(pdf_dir.rglob("*.pdf"))),
        "failed_pdfs": len(failures),
        "output_path": output_csv,
    }

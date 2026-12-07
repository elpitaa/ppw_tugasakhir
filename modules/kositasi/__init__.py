from functools import lru_cache
from pathlib import Path

import pandas as pd
from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for

from .analysis.analisis_kositasi import cytoscape_elements, graph_summary
from .analysis.ekstraksi_referensi import extract_references


BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
PAGE_SIZE = 20

kositasi_bp = Blueprint(
    "kositasi",
    __name__,
    template_folder="templates",
    static_folder="static",
    static_url_path="/static",
    url_prefix="/kositasi",
)

PAGES = [
    ("dashboard", "Dashboard", "bi-grid-1x2"),
    ("crawling", "Web Crawling", "bi-cloud-download"),
    ("jurnal", "Data Jurnal", "bi-journal-text"),
    ("referensi", "Ekstraksi Referensi", "bi-card-list"),
    ("graf", "Graf Ko-Sitasi", "bi-diagram-3"),
    ("analisis", "Analisis Ko-Sitasi", "bi-bar-chart-line"),
    ("tentang", "Tentang Proyek", "bi-info-circle"),
]


@lru_cache(maxsize=1)
def articles():
    return pd.read_csv(DATA_DIR / "hasil_gabungan.csv", dtype=str, keep_default_na=False)


@lru_cache(maxsize=1)
def pdf_status():
    return pd.read_csv(DATA_DIR / "status_pdf.csv", dtype=str, keep_default_na=False)


@lru_cache(maxsize=1)
def search_log():
    return pd.read_csv(DATA_DIR / "log_pencarian.csv", dtype=str, keep_default_na=False)


@lru_cache(maxsize=1)
def references():
    path = DATA_DIR / "referensi_ekstraksi.csv"
    if not path.exists():
        return pd.DataFrame(
            columns=[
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
        )
    return pd.read_csv(path, dtype=str, keep_default_na=False)


@lru_cache(maxsize=1)
def citation_summary():
    return graph_summary(references())


def _filtered_records(frame, query="", year=""):
    filtered = frame
    query = query.strip().casefold()
    if query:
        searchable = [column for column in ("title", "authors", "doi", "source", "journal") if column in filtered]
        mask = pd.Series(False, index=filtered.index)
        for column in searchable:
            mask |= filtered[column].str.casefold().str.contains(query, regex=False, na=False)
        filtered = filtered[mask]
    if year and "year" in filtered:
        filtered = filtered[filtered["year"].astype(str) == year]
    return filtered


def _paginate(frame, page_number):
    total = len(frame)
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page_number = min(max(page_number, 1), pages)
    first = (page_number - 1) * PAGE_SIZE
    return {
        "rows": frame.iloc[first:first + PAGE_SIZE].to_dict("records"),
        "page": page_number,
        "pages": pages,
        "total": total,
        "page_size": PAGE_SIZE,
    }


def _common(active_page):
    return {"active_page": active_page, "navigation": PAGES}


@kositasi_bp.get("/")
@kositasi_bp.get("/dashboard")
def dashboard():
    journals = articles()
    statuses = pdf_status()
    status_counts = statuses["status_pdf"].str.strip().str.casefold().value_counts()
    years = pd.to_numeric(journals["year"], errors="coerce").dropna().astype(int)
    yearly_counts = years.value_counts().sort_index()
    pdf_files = list((DATA_DIR / "pdf").glob("*.pdf"))
    summary = citation_summary()

    return render_template(
        "dashboard.html",
        **_common("dashboard"),
        total_journals=len(journals),
        pdf_success=int(status_counts.get("berhasil", 0)),
        pdf_failed=int(status_counts.get("gagal", 0)),
        pdf_file_count=len(pdf_files),
        total_references=summary["unique_references"],
        total_nodes=summary["graph"].number_of_nodes(),
        total_edges=summary["graph"].number_of_edges(),
        reference_ready=(DATA_DIR / "referensi_ekstraksi.csv").exists(),
        year_labels=yearly_counts.index.tolist(),
        year_values=yearly_counts.tolist(),
        status_labels=["Berhasil", "Gagal"],
        status_values=[
            int(status_counts.get("berhasil", 0)),
            int(status_counts.get("gagal", 0)),
        ],
        source_counts=statuses["source"].value_counts().head(6).to_dict(),
    )


@kositasi_bp.get("/crawling")
def crawling():
    statuses = pdf_status()
    query = request.args.get("q", "")
    selected_status = request.args.get("status", "")
    filtered = _filtered_records(statuses, query=query)
    if selected_status:
        filtered = filtered[filtered["status_pdf"].str.casefold() == selected_status.casefold()]
    pagination = _paginate(filtered, request.args.get("page", 1, type=int))

    return render_template(
        "crawling.html",
        **_common("crawling"),
        logs=search_log().to_dict("records"),
        record_total=len(statuses),
        pdf_success=int(statuses["status_pdf"].str.strip().str.casefold().eq("berhasil").sum()),
        pdf_failed=int(statuses["status_pdf"].str.strip().str.casefold().eq("gagal").sum()),
        local_pdf_count=len(list((DATA_DIR / "pdf").glob("*.pdf"))),
        **pagination,
        query=query,
        selected_status=selected_status,
    )


@kositasi_bp.get("/jurnal")
def jurnal():
    frame = articles()
    query = request.args.get("q", "")
    selected_year = request.args.get("year", "")
    filtered = _filtered_records(frame, query=query, year=selected_year)
    years = sorted(
        (year for year in frame["year"].unique() if year.strip()),
        key=lambda value: (not value.isdigit(), int(value) if value.isdigit() else value),
    )
    return render_template(
        "jurnal.html",
        **_common("jurnal"),
        years=years,
        selected_year=selected_year,
        query=query,
        **_paginate(filtered, request.args.get("page", 1, type=int)),
    )


@kositasi_bp.route("/referensi", methods=["GET", "POST"])
def referensi():
    if request.method == "POST":
        pdf_dir = DATA_DIR / "pdf"
        if not pdf_dir.exists() or not any(pdf_dir.rglob("*.pdf")):
            flash(
                "Ekstraksi tidak dijalankan: PDF tidak disertakan karena izin distribusinya belum diverifikasi. "
                "Hasil ekstraksi yang tersedia tetap dipertahankan.",
                "warning",
            )
            return redirect(url_for("kositasi.referensi"))

        result = extract_references(DATA_DIR)
        references.cache_clear()
        citation_summary.cache_clear()
        flash(
            "Ekstraksi selesai: {} referensi unik dari {} PDF; {} PDF tidak berhasil diproses.".format(
                result["unique_references"],
                result["processed_pdfs"],
                result["failed_pdfs"],
            ),
            "success",
        )
        return redirect(url_for("kositasi.referensi"))

    frame = references()
    query = request.args.get("q", "").strip().casefold()
    if query and not frame.empty:
        searchable = ["reference_text", "reference_title", "reference_authors", "doi"]
        mask = pd.Series(False, index=frame.index)
        for column in searchable:
            mask |= frame[column].str.casefold().str.contains(query, regex=False, na=False)
        frame = frame[mask]
    failures_path = DATA_DIR / "pdf_gagal_diproses.csv"
    failures = (
        pd.read_csv(failures_path, dtype=str, keep_default_na=False).to_dict("records")
        if failures_path.exists()
        else []
    )
    return render_template(
        "referensi.html",
        **_common("referensi"),
        extraction_ready=(DATA_DIR / "referensi_ekstraksi.csv").exists(),
        pdf_files_available=any((DATA_DIR / "pdf").rglob("*.pdf")),
        unique_references=frame["reference_key"].nunique() if not frame.empty else 0,
        failures=failures,
        query=request.args.get("q", ""),
        **_paginate(frame, request.args.get("page", 1, type=int)),
    )


@kositasi_bp.get("/graf")
def graf():
    summary = citation_summary()
    graph_weights = [attributes["weight"] for _, _, attributes in summary["graph"].edges(data=True)]
    max_weight = max(graph_weights, default=1)
    return render_template(
        "graf.html",
        **_common("graf"),
        unique_references=summary["unique_references"],
        pair_count=summary["pair_count"],
        max_weight=max_weight,
        default_weight=min(2, max_weight),
        extraction_ready=(DATA_DIR / "referensi_ekstraksi.csv").exists(),
    )


@kositasi_bp.get("/api/graf")
def graph_data():
    try:
        min_weight = int(request.args.get("min_weight", "1"))
    except ValueError:
        abort(400, description="min_weight harus berupa bilangan positif.")
    if min_weight < 1:
        abort(400, description="min_weight harus berupa bilangan positif.")
    return jsonify(cytoscape_elements(references(), min_weight=min_weight))


@kositasi_bp.get("/analisis")
def analisis():
    summary = citation_summary()
    return render_template(
        "analisis.html",
        **_common("analisis"),
        unique_references=summary["unique_references"],
        pair_count=summary["pair_count"],
        total_citations=len(references()),
        top_references=summary["top_references"],
        top_pairs=summary["top_pairs"],
        communities=summary["communities"],
        extraction_ready=(DATA_DIR / "referensi_ekstraksi.csv").exists(),
    )


@kositasi_bp.get("/tentang")
def tentang():
    return render_template("tentang.html", **_common("tentang"))

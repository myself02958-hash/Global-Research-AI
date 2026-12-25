from __future__ import annotations

from typing import Any


def classify_paper(paper: Any) -> dict[str, str]:
    """Classify access and source-reported license metadata."""

    def get_value(key: str, default: Any = "") -> Any:
        try:
            return paper[key]
        except (KeyError, IndexError, TypeError):
            return getattr(paper, key, default)

    open_access = get_value("is_open_access", False)
    pdf_url = str(get_value("pdf_url", "") or "").strip()
    landing_url = str(get_value("landing_url", "") or "").strip()
    license_name = str(get_value("license", "") or "").strip()
    license_flag = str(get_value("license_verified", False)).lower()

    is_open = license_flag in ("1", "true", "yes")
    oa_flag = str(open_access).lower() in ("1", "true", "yes")

    if oa_flag:
        status = "Open Access"
    elif pdf_url:
        status = "PDF Found - Access Review Required"
    else:
        status = "Access Status Unknown"

    if not license_name:
        license_status = "License Not Reported"
    elif is_open:
        license_status = "Recognized License Metadata"
    else:
        license_status = "License Requires Review"

    explanation = (
        "Open Access status and license metadata are reported separately. "
        "A recognized license string is not independent legal verification."
    )

    return {
        "status": status,
        "license": license_name or "Not reported",
        "license_status": license_status,
        "explanation": explanation,
        "pdf_url": pdf_url,
        "landing_url": landing_url,
    }


def analyze_papers(papers: list[Any]) -> list[dict[str, Any]]:
    results = []

    for paper in papers:
        result = classify_paper(paper)
        try:
            result["title"] = str(paper["title"] or "Untitled")
        except (KeyError, IndexError, TypeError):
            result["title"] = str(getattr(paper, "title", "Untitled"))

        results.append(result)

    return results

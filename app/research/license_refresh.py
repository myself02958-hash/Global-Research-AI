from __future__ import annotations

from app.core.database import list_papers, update_paper_metadata
from app.research.literature_search import search_europe_pmc


def refresh_project_licenses(project_id: int) -> dict:
    papers = list_papers(project_id)

    updated = 0
    checked = 0
    errors = []

    for paper in papers:
        doi = str(paper["doi"] or "").strip()
        source_id = str(paper["source_id"] or "").strip()

        if doi:
            query = f'DOI:"{doi}"'
        elif str(paper["source"] or "") == "Europe PMC" and source_id:
            query = f'EXT_ID:{source_id}'
        else:
            continue

        try:
            matches = search_europe_pmc(query, 3, timeout=(5, 15), max_retries=1)
            checked += 1

            if not matches:
                continue

            match = matches[0]
            if doi and match.get("doi", "").lower() != doi.lower():
                continue

            updated += update_paper_metadata(project_id, match)

        except Exception as exc:
            errors.append(f"{paper['title']}: {exc}")

    return {
        "total": len(papers),
        "checked": checked,
        "updated": updated,
        "errors": errors,
    }

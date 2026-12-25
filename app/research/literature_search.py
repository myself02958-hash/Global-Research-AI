
from __future__ import annotations
import logging
import time
import requests

log = logging.getLogger(__name__)

HEADERS = {
    "User-Agent": "GlobalResearchAI/0.2 (medical literature discovery)"
}
TIMEOUT = (15, 90)
MAX_RETRIES = 3


def _s(value):
    return " ".join(str(value or "").split())


VERIFIED_CC_LICENSES = {
    "cc by", "cc by 4.0",
    "cc by nc", "cc by nc 4.0",
    "cc by nc nd", "cc by nc nd 4.0",
    "cc by nc sa", "cc by nc sa 4.0",
    "cc by nd", "cc by nd 4.0",
    "cc by sa", "cc by sa 4.0",
    "cc0", "cc0 1.0",
}


def normalize_license(value):
    return _s(value).lower().replace("-", " ").replace("_", " ")


def is_verified_cc_license(value):
    return normalize_license(value) in VERIFIED_CC_LICENSES



def _get(url, params, timeout=None, max_retries=None):
    last_error = None
    request_timeout = timeout if timeout is not None else TIMEOUT
    retries = max_retries if max_retries is not None else MAX_RETRIES

    for attempt in range(retries):
        try:
            response = requests.get(
                url,
                params=params,
                headers=HEADERS,
                timeout=request_timeout
            )
            response.raise_for_status()
            return response

        except requests.RequestException as exc:
            last_error = exc
            log.warning(
                "Request attempt %s/%s failed: %s",
                attempt + 1, retries, exc
            )
            if attempt < retries - 1:
                time.sleep(2 * (attempt + 1))

    raise last_error


def search_europe_pmc(query: str, limit: int = 100, timeout=None, max_retries=None) -> list[dict]:
    url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"

    response = _get(url, {
        "query": query,
        "format": "json",
        "pageSize": min(limit, 1000),
        "resultType": "core"
    }, timeout=timeout, max_retries=max_retries)

    raw = response.json().get("resultList", {}).get("result", [])
    papers = []

    for x in raw:
        pmcid = _s(x.get("pmcid"))
        doi = _s(x.get("doi"))
        sid = _s(x.get("id") or doi or pmcid)

        if not sid:
            continue

        authors_raw = x.get("authorList", {}).get("author", [])
        authors = "; ".join(
            _s(a.get("fullName") or a.get("lastName"))
            for a in authors_raw[:10]
        )

        papers.append({
            "source": "Europe PMC",
            "source_id": sid,
            "title": _s(x.get("title")) or "Untitled record",
            "authors": authors,
            "journal": _s(x.get("journalTitle")),
            "year": _s(x.get("firstPublicationDate") or x.get("pubYear"))[:4],
            "doi": doi,
            "abstract": _s(x.get("abstractText")),
            "article_type": _s(x.get("pubType")),
            "landing_url": (
                f"https://europepmc.org/article/MED/{x.get('id')}"
                if x.get("id") else ""
            ),
            "pdf_url": (
                f"https://europepmc.org/articles/{pmcid}?pdf=render"
                if pmcid else ""
            ),
            "open_access": x.get("isOpenAccess") == "Y",
            "license": _s(x.get("license")),
            "license_verified": is_verified_cc_license(x.get("license"))
        })

    return papers


def search_pubmed(query: str, limit: int = 100) -> list[dict]:
    base = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"

    r = _get(base + "esearch.fcgi", {
        "db": "pubmed",
        "term": query,
        "retmax": min(limit, 10000),
        "retmode": "json",
        "sort": "relevance"
    })

    ids = r.json().get("esearchresult", {}).get("idlist", [])

    if not ids:
        return []

    s = _get(base + "esummary.fcgi", {
        "db": "pubmed",
        "id": ",".join(ids),
        "retmode": "json"
    })

    result = s.json().get("result", {})

    # Fetch abstracts separately; ESummary does not include abstracts.
    abstracts = {}
    try:
        efetch = _get(base + "efetch.fcgi", {
            "db": "pubmed",
            "id": ",".join(ids),
            "rettype": "abstract",
            "retmode": "xml"
        })
        import xml.etree.ElementTree as ET
        root = ET.fromstring(efetch.text)

        for article in root.findall(".//PubmedArticle"):
            pmid_node = article.find(".//PMID")
            if pmid_node is None or not pmid_node.text:
                continue

            parts = []
            for node in article.findall(".//Abstract/AbstractText"):
                value = " ".join("".join(node.itertext()).split())
                if value:
                    label = node.attrib.get("Label") or node.attrib.get("NlmCategory")
                    parts.append(f"{label}: {value}" if label else value)

            abstracts[pmid_node.text.strip()] = " ".join(parts)

    except Exception:
        log.exception("PubMed abstract retrieval failed; continuing without abstracts")

    papers = []

    for pmid in ids:
        x = result.get(pmid, {})

        if not x:
            continue

        doi = ""

        for a in x.get("articleids", []):
            if a.get("idtype") == "doi":
                doi = _s(a.get("value"))
                break

        authors = "; ".join(
            _s(a.get("name")) for a in x.get("authors", [])[:10]
        )

        papers.append({
            "source": "PubMed",
            "source_id": pmid,
            "title": _s(x.get("title")) or "Untitled record",
            "authors": authors,
            "journal": _s(x.get("fulljournalname") or x.get("source")),
            "year": _s(x.get("pubdate", ""))[:4],
            "doi": doi,
            "abstract": abstracts.get(str(pmid), ""),
            "article_type": "; ".join(x.get("pubtype", [])),
            "landing_url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
            "pdf_url": "",
            "open_access": False,
            "license": "",
            "license_verified": False
        })

    return papers



def classify_relevance(paper):
    title = str(paper.get("title", "")).lower()
    abstract = str(paper.get("abstract", "")).lower()
    article_type = str(paper.get("article_type", "")).lower()
    text = " ".join([title, abstract, article_type])

    method_terms = (
        "spectrophot", "spectroscop", "uv-visible", "uv visible",
        "ultraviolet", "colorimetric", "hplc", "chromatograph",
        "analytical method", "titration", "assay", "validation",
        "mass spectrometry", "lc-ms", "electrochemical"
    )
    formulation_terms = (
        "tablet", "tablets", "capsule", "formulation",
        "dosage form", "pharmaceutical preparation"
    )
    bulk_terms = (
        "bulk drug", "bulk powder", "drug substance",
        "pure drug", "bulk material"
    )
    delivery_terms = (
        "nanoparticle", "nanoparticles", "nano particle",
        "nanoformulation", "drug delivery", "controlled release",
        "sustained release", "targeted delivery", "polymeric nanoparticles",
        "liposome", "liposomal", "nanocarrier"
    )
    clinical_terms = (
        "clinical trial", "patients", "diabetic", "diabetes",
        "therapeutic", "treatment", "pharmacokinetic",
        "pharmacodynamic", "animal model", "rats", "mice"
    )

    has_delivery = any(x in text for x in delivery_terms)
    has_method = any(x in text for x in method_terms)
    has_formulation = any(x in text for x in formulation_terms)
    has_bulk = any(x in text for x in bulk_terms)
    has_clinical = any(x in text for x in clinical_terms)

    if has_delivery:
        return "Drug Delivery / Nanotechnology"
    if has_method and has_bulk and not has_formulation:
        return "Bulk Drug Spectroscopy"
    if has_method and has_formulation:
        return "Tablet/Formulation Analysis"
    if has_method:
        return "Other Analytical Methods"
    if has_clinical:
        return "Biological/Clinical Research"
    return "Unclassified"


def calculate_relevance_score(paper, query=""):
    title = str(paper.get("title", "")).lower()
    abstract = str(paper.get("abstract", "")).lower()
    text = title + " " + abstract

    stopwords = {
        "and", "or", "the", "for", "with", "from", "into",
        "development", "estimation", "method", "methods",
        "study", "analysis", "using"
    }

    terms = [
        x.strip(" ,.;:()[]{}")
        for x in str(query).lower().split()
        if len(x.strip(" ,.;:()[]{}")) > 2
        and x.strip(" ,.;:()[]{}") not in stopwords
    ]

    score = 0

    if terms:
        title_matches = sum(1 for term in terms if term in title)
        abstract_matches = sum(1 for term in terms if term in abstract)

        score += min(45, title_matches * 15)
        score += min(25, abstract_matches * 5)

    method_terms = (
        "spectrophot", "spectroscop", "uv-visible", "uv visible",
        "ultraviolet", "colorimetric", "hplc", "chromatograph",
        "analytical method", "titration", "assay", "validation"
    )

    if any(x in title for x in method_terms):
        score += 20
    elif any(x in abstract for x in method_terms):
        score += 10

    formulation_terms = (
        "bulk drug", "drug substance", "pure drug", "tablet",
        "tablets", "capsule", "formulation", "dosage form"
    )

    if any(x in title for x in formulation_terms):
        score += 10
    elif any(x in abstract for x in formulation_terms):
        score += 5

    clinical_terms = (
        "clinical trial", "patients", "diabetic", "diabetes",
        "therapeutic treatment", "pharmacokinetic"
    )

    if any(x in title for x in clinical_terms) and not any(
        x in text for x in method_terms
    ):
        score -= 5

    return max(0, min(score, 100))


def relevance_priority(score):
    if score >= 70:
        return "High"
    if score >= 40:
        return "Medium"
    return "Low"


def search_medical_literature(
    query: str,
    limit_per_source: int = 100,
    project_context: dict | None = None
):
    if not query.strip():
        raise ValueError("Enter a medical topic or search query.")

    clean_query = query.strip()
    project_context = project_context or {}
    context_text = " ".join(
        str(project_context.get(field) or "")
        for field in ("title", "topic", "aim", "objectives", "keywords")
    ).lower()

    all_papers, errors = [], []

    # Require the target drug for known drug-specific projects.
    pregabalin_aliases = (
        "pregabalin", "pre gabalin", "pre-gabalin", "pre_gabalin"
    )
    is_pregabalin_project = any(
        alias in context_text for alias in pregabalin_aliases
    )

    if is_pregabalin_project:
        target_query = (
            '(pregabalin OR "pre gabalin" OR "pre-gabalin" '
            'OR "pre_gabalin")'
        )
        search_queries = [f"({target_query}) AND ({clean_query})"]
    else:
        # Preserve the existing search behavior for other projects.
        search_queries = [clean_query]

    if "metformin" in clean_query.lower():
        search_queries.extend([
            '(metformin OR "metformin hydrochloride") AND '
            '(spectrophotometry OR spectrophotometric OR spectroscopy '
            'OR spectroscopic OR "UV-visible" OR colorimetric)',

            '(metformin OR "metformin hydrochloride") AND '
            '(bulk OR "bulk drug" OR "drug substance" OR "pure drug") AND '
            '(spectrophotometry OR spectroscopic OR UV OR estimation)',

            '(metformin OR "metformin hydrochloride") AND '
            '(tablet OR tablets OR formulation OR "dosage form") AND '
            '(spectrophotometry OR UV OR HPLC OR chromatography OR assay)',

            '(metformin OR "metformin hydrochloride") AND '
            '(HPLC OR chromatography OR titration OR "analytical method" '
            'OR assay OR validation OR estimation OR determination)'
        ])

    # Remove duplicate query strings while preserving order.
    search_queries = list(dict.fromkeys(search_queries))
    per_query_limit = max(100, min(int(limit_per_source), 250))

    for index, search_query in enumerate(search_queries, start=1):
        # Europe PMC: only records explicitly identified as Open Access.
        try:
            oa_query = f"({search_query}) AND OPEN_ACCESS:Y"
            papers = search_europe_pmc(oa_query, per_query_limit)
            all_papers.extend(papers)
        except Exception as exc:
            log.exception("Europe PMC search failed for query %s", index)
            errors.append(f"Europe PMC query {index}: {exc}")

        # PubMed is discovery only; its records are not assumed to be OA.
        try:
            papers = search_pubmed(search_query, per_query_limit)
            all_papers.extend(papers)
        except Exception as exc:
            log.exception("PubMed search failed for query %s", index)
            errors.append(f"PubMed query {index}: {exc}")

    seen, unique = set(), []

    for paper in all_papers:
        # Strict target-drug verification for Pregabalin projects.
        if is_pregabalin_project:
            paper_text = " ".join([
                str(paper.get("title") or ""),
                str(paper.get("abstract") or "")
            ]).lower()

            if not any(alias in paper_text for alias in pregabalin_aliases):
                continue

            # Require explicit UV-based analytical work for Pregabalin projects.
            uv_method_terms = (
                "spectrophotometr", "ultraviolet", "uv-visible",
                "uv visible", "u.v."
            )
            analytical_terms = (
                "determination", "estimation", "quantification",
                "assay", "validation", "analytical method",
                "method development", "absorbance", "wavelength",
                "calibration"
            )

            if not any(term in paper_text for term in uv_method_terms):
                continue

            if not any(term in paper_text for term in analytical_terms):
                continue

        doi = str(paper.get("doi") or "").lower().strip()
        title = " ".join(str(paper.get("title") or "").lower().split())

        if doi:
            key = ("doi", doi)
        elif title:
            key = ("title", title)
        else:
            key = (
                str(paper.get("source") or ""),
                str(paper.get("source_id") or "")
            )

        if key not in seen:
            seen.add(key)
            paper["relevance_category"] = classify_relevance(paper)
            paper["relevance_score"] = calculate_relevance_score(
                paper, clean_query
            )

            # Boost verified Pregabalin UV analytical research only.
            if is_pregabalin_project:
                paper["relevance_score"] = min(
                    100, paper["relevance_score"] + 40
                )

            paper["relevance_priority"] = relevance_priority(
                paper["relevance_score"]
            )
            unique.append(paper)

    return unique, errors


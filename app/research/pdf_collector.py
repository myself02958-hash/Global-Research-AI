from __future__ import annotations

import hashlib
import io
import re
import zipfile
from pathlib import Path
from urllib.parse import urlparse

import requests

from app.core.paths import app_data_dir

HEADERS = {
    "User-Agent": "GlobalResearchAI/0.3 (research PDF collector)"
}
TIMEOUT = (15, 90)

MAX_FILE_SIZE = 50 * 1024 * 1024

ALLOWED_LICENSES = {
    "cc by", "cc by 4.0",
    "cc by nc", "cc by nc 4.0",
    "cc by nc nd", "cc by nc nd 4.0",
    "cc by nc sa", "cc by nc sa 4.0",
    "cc by nd", "cc by nd 4.0",
    "cc by sa", "cc by sa 4.0",
    "cc0", "cc0 1.0",
}


def license_is_allowed(value):
    normalized = str(value or "").strip().lower()
    normalized = normalized.replace("-", " ").replace("_", " ")
    return normalized in ALLOWED_LICENSES

ALLOWED_HOSTS = {
    "europepmc.org",
    "www.europepmc.org",
    "pmc.ncbi.nlm.nih.gov",
    "www.ncbi.nlm.nih.gov",
    "ftp.ebi.ac.uk",
}


def project_pdf_dir(project_id: int) -> Path:
    folder = app_data_dir() / "papers" / f"project_{int(project_id)}"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def safe_filename(title: str, url: str) -> str:
    name = re.sub(r'[<>:"/\\|?*]', "_", title or "research_paper")
    name = re.sub(r"\s+", " ", name).strip(" ._")
    name = name[:100] or "research_paper"

    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:10]
    return f"{name}_{digest}.pdf"


def download_open_access_pdf(
    paper,
    project_id: int
) -> dict[str, str]:

    def value(key, default=""):
        try:
            return paper[key]
        except (KeyError, IndexError, TypeError):
            return default

    if str(value("is_open_access", 0)).lower() not in ("1", "true", "yes"):
        return {"status": "SKIPPED", "message": "Paper is not marked Open Access."}

    license_name = str(value("license", "") or "").strip()

    if str(value("license_verified", 0)).lower() not in ("1", "true", "yes"):
        return {"status": "SKIPPED", "message": "License has not been verified."}

    if not license_is_allowed(license_name):
        return {"status": "SKIPPED", "message": "License is not in the approved license list."}

    url = str(value("pdf_url", "") or "").strip()
    if not url:
        return {"status": "SKIPPED", "message": "No PDF URL available."}

    parsed = urlparse(url)
    if parsed.scheme != "https" or parsed.hostname not in ALLOWED_HOSTS:
        return {"status": "REJECTED", "message": "PDF URL is not from an approved HTTPS host."}

    download_url = url
    ftp_archive = False

    pmc_match = re.search(r"/articles/(PMC\d+)", url, re.IGNORECASE)
    if parsed.hostname in ("europepmc.org", "www.europepmc.org") and pmc_match:
        pmcid = pmc_match.group(1).upper()
        bucket = int(pmcid[3:]) // 10000 + 1
        download_url = (
            f"https://ftp.ebi.ac.uk/pub/databases/pmc/pdf/OA/"
            f"PMCxxxx{bucket}/{pmcid}.zip"
        )
        ftp_archive = True

    folder = project_pdf_dir(project_id)
    filename = safe_filename(str(value("title", "")), url)
    destination = folder / filename

    if destination.exists():
        return {"status": "ALREADY_EXISTS", "message": str(destination)}

    temporary = destination.with_suffix(".part")

    try:
        with requests.get(
            download_url,
            headers=HEADERS,
            timeout=TIMEOUT,
            stream=True,
            allow_redirects=True
        ) as response:

            response.raise_for_status()

            final = urlparse(response.url)
            if final.scheme != "https" or final.hostname not in ALLOWED_HOSTS:
                raise ValueError("Redirected to an unapproved host.")

            content_type = response.headers.get("Content-Type", "").lower()

            if ftp_archive:
                if "zip" not in content_type and "octet-stream" not in content_type:
                    raise ValueError(f"Unexpected ZIP content type: {content_type}")
            elif "pdf" not in content_type and "octet-stream" not in content_type:
                raise ValueError(f"Unexpected content type: {content_type}")

            total = 0
            first_chunk = True

            with temporary.open("wb") as file:
                for chunk in response.iter_content(1024 * 64):
                    if not chunk:
                        continue

                    total += len(chunk)
                    if total > MAX_FILE_SIZE:
                        raise ValueError("Download exceeds 50 MB limit.")

                    if first_chunk and not ftp_archive:
                        if not chunk.startswith(b"%PDF-"):
                            raise ValueError("Downloaded file is not a valid PDF.")
                    first_chunk = False
                    file.write(chunk)

            if total == 0:
                raise ValueError("Downloaded file is empty.")

        if ftp_archive:
            with zipfile.ZipFile(temporary, "r") as archive:
                pdf_names = [
                    name for name in archive.namelist()
                    if name.lower().endswith(".pdf")
                    and not name.startswith("/")
                    and ".." not in name.split("/")
                ]

                if not pdf_names:
                    raise ValueError("Official ZIP archive contains no PDF.")

                pdf_data = archive.read(pdf_names[0])

            if not pdf_data.startswith(b"%PDF-"):
                raise ValueError("Extracted file is not a valid PDF.")

            if len(pdf_data) > MAX_FILE_SIZE:
                raise ValueError("Extracted PDF exceeds 50 MB limit.")

            temporary.write_bytes(pdf_data)

        temporary.replace(destination)

        return {"status": "DOWNLOADED", "message": str(destination)}

    except Exception as exc:
        temporary.unlink(missing_ok=True)
        return {"status": "ERROR", "message": str(exc)}


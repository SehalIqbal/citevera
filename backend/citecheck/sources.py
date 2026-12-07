"""
The four paper indexes the Matcher asks, in this order:
OpenAlex -> Crossref -> Semantic Scholar -> arXiv (see PROJECT_CONTEXT.md).

Every source gives works in ONE shape (the OpenAlex shape, which the Matcher
already scores):
  {"source", "id", "display_name", "publication_year", "doi",
   "authorships": [{"author": {"display_name": ...}}],
   "abstract": plain text or "", "pdf_url": open PDF link or None, "arxiv_id"}
Each source has "title" (search by title) and, if it can, "doi" (one work).
"""
import os
import re
import xml.etree.ElementTree as ET
from urllib.parse import quote

from citecheck import openalex, webcache
from core.config import real_value, settings

ARXIV_ID = re.compile(r"(?:arxiv[:.]\s*|abs/|arxiv\.org/pdf/)(\d{4}\.\d{4,5})", re.IGNORECASE)


def find_arxiv_id(text: str) -> str:
    """An arXiv ID written in a text or DOI ("arXiv:1706.03762", "abs/...",
    "10.48550/arxiv.1706.03762"). "" if none."""
    match = ARXIV_ID.search(text or "")
    return match.group(1) if match else ""


def authorships(names: list[str]) -> list[dict]:
    return [{"author": {"display_name": name}} for name in names if name]


def clean_doi(doi: str | None) -> str | None:
    if not doi:
        return None
    return re.sub(r"^https?://(dx\.)?doi\.org/", "", doi).lower()


def strip_tags(text: str) -> str:
    """Crossref abstracts are JATS XML ("<jats:p>...</jats:p>"): keep the words."""
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = re.sub(r"^\s*abstract\s+", "", text, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", text).strip()


def query_text(title: str) -> str:
    """Letters, digits and spaces only, so a search query cannot be broken."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s-]", " ", title)).strip()


# ---------------------------------------------------------------------------
# OpenAlex
# ---------------------------------------------------------------------------

def from_openalex(work: dict) -> dict:
    doi = clean_doi(work.get("doi"))
    oa_url = (work.get("open_access") or {}).get("oa_url") or ""
    # Only links that look like a PDF file; landing pages would waste a request.
    looks_like_pdf = oa_url.lower().endswith(".pdf") or "arxiv.org/pdf" in oa_url
    return {**work, "source": "openalex",
            "abstract": openalex.abstract_text(work),
            "pdf_url": oa_url if looks_like_pdf else None,
            "arxiv_id": find_arxiv_id(doi or "") or find_arxiv_id(oa_url)}


def openalex_title(title: str) -> list[dict]:
    return [from_openalex(w) for w in openalex.search_works(query_text(title))]


def openalex_doi(doi: str) -> dict | None:
    work = openalex.work_by_doi(doi)
    return from_openalex(work) if work else None


def arxiv_doi(arxiv_id: str) -> str:
    """Step B: the DOI that arXiv gives every paper (registered with DataCite,
    so Crossref does not know it): "2406.12045" -> "10.48550/arXiv.2406.12045"."""
    return f"10.48550/arXiv.{arxiv_id}"


def openalex_arxiv_id(arxiv_id: str) -> dict | None:
    """Step B: one OpenAlex work found by the arXiv DOI of an arXiv ID."""
    return openalex_doi(arxiv_doi(arxiv_id))


# ---------------------------------------------------------------------------
# Crossref (docs: crossref.org/documentation/retrieve-metadata/rest-api/)
# ---------------------------------------------------------------------------

CROSSREF = "https://api.crossref.org/works"


def crossref_extra() -> dict:
    """Extra query parameters for Crossref: none any more. K1: the contact email
    for Crossref's "polite pool" is now sent in the User-Agent header
    (webcache.service_headers), not in the URL. Kept so callers need no change."""
    return {}


def from_crossref(item: dict) -> dict:
    names = [" ".join(part for part in (a.get("given"), a.get("family")) if part) or a.get("name", "")
             for a in item.get("author", [])]
    parts = (item.get("issued") or {}).get("date-parts") or [[None]]
    doi = clean_doi(item.get("DOI"))
    return {"source": "crossref", "id": doi, "display_name": (item.get("title") or [""])[0],
            "publication_year": parts[0][0] if parts and parts[0] else None, "doi": doi,
            "authorships": authorships(names), "abstract": strip_tags(item.get("abstract", "")),
            "pdf_url": None,   # Crossref links are often not open access: not used
            "arxiv_id": find_arxiv_id(doi or "")}


def crossref_title(title: str) -> list[dict]:
    answer = webcache.get_json("crossref", CROSSREF,
                               {"query.bibliographic": query_text(title), "rows": 5},
                               extra=crossref_extra())
    return [from_crossref(item) for item in ((answer or {}).get("message") or {}).get("items", [])]


# Europe PMC is NOT a Matcher source. The Retriever asks it only as a last resort,
# for an abstract (retriever.fill_passages).
EUROPEPMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"


def europepmc_abstract(doi: str) -> str:
    """The abstract Europe PMC has for this DOI, or "". An answer is accepted only
    if its own DOI is the one we asked for (capital letters do not matter)."""
    wanted = clean_doi(doi)
    answer = webcache.get_json("europepmc", EUROPEPMC,
                               {"query": f'DOI:"{wanted}"', "format": "json",
                                "resultType": "core"})
    for hit in ((answer or {}).get("resultList") or {}).get("result") or []:
        if clean_doi(hit.get("doi")) == wanted:
            return strip_tags(hit.get("abstractText"))
    return ""


def crossref_doi(doi: str) -> dict | None:
    answer = webcache.get_json("crossref", f"{CROSSREF}/{quote(doi, safe='/')}",
                               extra=crossref_extra())
    return from_crossref(answer["message"]) if answer else None


# ---------------------------------------------------------------------------
# Semantic Scholar (docs: semanticscholar.org/product/api/tutorial)
# ---------------------------------------------------------------------------

S2 = "https://api.semanticscholar.org/graph/v1/paper"
# Optional free key (docs: semanticscholar.org/product/api/tutorial, header "x-api-key").
# Read from backend/.env (through settings) or from the environment.
# A placeholder copied from env.example counts as NO key (config.real_value).
S2_KEY = real_value(os.environ.get("SEMANTIC_SCHOLAR_API_KEY")
                    or settings.SEMANTIC_SCHOLAR_API_KEY)
if S2_KEY:
    webcache.PAUSES["semanticscholar"] = 1.0   # a key gives 1 request per second


def s2_headers() -> dict:
    return {"x-api-key": S2_KEY} if S2_KEY else {}


def key_status() -> list[str]:
    """K1: ONLY whether each optional setting is set, never its value."""
    def state(value: str) -> str:
        return "set" if value else "not set"
    return [f"OpenAlex key: {state(webcache.OPENALEX_KEY)}",
            f"Crossref email: {state(webcache.CONTACT_EMAIL)}",
            f"Semantic Scholar key: {state(S2_KEY)}"]
S2_FIELDS = "title,authors,year,externalIds,abstract,openAccessPdf"


def from_s2(paper: dict) -> dict:
    ids = paper.get("externalIds") or {}
    pdf = (paper.get("openAccessPdf") or {}).get("url") or None
    return {"source": "semanticscholar", "id": paper.get("paperId"),
            "display_name": paper.get("title") or "", "publication_year": paper.get("year"),
            "doi": clean_doi(ids.get("DOI")),
            "authorships": authorships([a.get("name", "") for a in paper.get("authors") or []]),
            "abstract": paper.get("abstract") or "", "pdf_url": pdf,
            "arxiv_id": ids.get("ArXiv") or ""}


def s2_title(title: str) -> list[dict]:
    answer = webcache.get_json("semanticscholar", f"{S2}/search",
                               {"query": query_text(title), "limit": 5, "fields": S2_FIELDS},
                               headers=s2_headers())
    return [from_s2(p) for p in (answer or {}).get("data") or []]


def s2_doi(doi: str) -> dict | None:
    answer = webcache.get_json("semanticscholar", f"{S2}/DOI:{quote(doi, safe='/')}",
                               {"fields": S2_FIELDS}, headers=s2_headers())
    return from_s2(answer) if answer else None


# ---------------------------------------------------------------------------
# arXiv (docs: info.arxiv.org/help/api/user-manual.html; one request per 3 s)
# ---------------------------------------------------------------------------

ARXIV = "http://export.arxiv.org/api/query"
ATOM = {"a": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}


def from_arxiv(entry: ET.Element) -> dict:
    def text(path):
        found = entry.find(path, ATOM)
        return re.sub(r"\s+", " ", found.text).strip() if found is not None and found.text else ""
    arxiv_id = re.sub(r"v\d+$", "", text("a:id").rsplit("/abs/", 1)[-1])
    published = text("a:published")
    return {"source": "arxiv", "id": arxiv_id, "display_name": text("a:title"),
            "publication_year": int(published[:4]) if published[:4].isdigit() else None,
            "doi": clean_doi(text("arxiv:doi")) or None,
            "authorships": authorships([text_of(a) for a in entry.findall("a:author", ATOM)]),
            "abstract": text("a:summary"), "pdf_url": f"https://arxiv.org/pdf/{arxiv_id}",
            "arxiv_id": arxiv_id}


def text_of(author: ET.Element) -> str:
    name = author.find("a:name", ATOM)
    return name.text.strip() if name is not None and name.text else ""


def arxiv_title(title: str) -> list[dict]:
    xml = webcache.get_text("arxiv", ARXIV, {"search_query": f'ti:"{query_text(title)}"',
                                              "max_results": 5})
    if not xml:
        return []
    return [from_arxiv(e) for e in ET.fromstring(xml).findall("a:entry", ATOM)]


def arxiv_by_id(arxiv_id: str) -> dict | None:
    """Step B: one arXiv paper by its ID (the arXiv API's "id_list"), or None."""
    xml = webcache.get_text("arxiv", ARXIV, {"id_list": arxiv_id, "max_results": 1})
    if not xml:
        return None
    entries = ET.fromstring(xml).findall("a:entry", ATOM)
    return from_arxiv(entries[0]) if entries else None


# The sources. arXiv has no DOI lookup. Step B: "arxiv_id" = a lookup by the arXiv
# ID written in the reference (OpenAlex through the arXiv DOI, and arXiv itself);
# Crossref has none, because it does not know arXiv DOIs.
OPENALEX = ("openalex", {"title": openalex_title, "doi": openalex_doi,
                         "arxiv_id": openalex_arxiv_id})
CROSSREF_SOURCE = ("crossref", {"title": crossref_title, "doi": crossref_doi})
SEMANTIC_SCHOLAR = ("semanticscholar", {"title": s2_title, "doi": s2_doi})
ARXIV_SOURCE = ("arxiv", {"title": arxiv_title, "arxiv_id": arxiv_by_id})


# Fix batch 1: Semantic Scholar is OFF unless this setting is "1". Without a
# key it was rate limited in almost every run, and its notes only added noise.
S2_SETTING = "CITECHECK_USE_SEMANTIC_SCHOLAR"


def semantic_scholar_on() -> bool:
    """True only when CITECHECK_USE_SEMANTIC_SCHOLAR is "1" (read on every call)."""
    return os.environ.get(S2_SETTING, "").strip() == "1"


def cascade() -> list:
    """The order the Matcher asks the sources (it stops at the first match).
    Semantic Scholar OFF (the default): it is not in the list, so it is never
    asked and gets no note. ON, with a key: as in PROJECT_CONTEXT.md. ON without
    a key: the shared keyless pool is often rate limited, so it comes LAST."""
    if not semantic_scholar_on():
        return [OPENALEX, CROSSREF_SOURCE, ARXIV_SOURCE]
    if S2_KEY:
        return [OPENALEX, CROSSREF_SOURCE, SEMANTIC_SCHOLAR, ARXIV_SOURCE]
    return [OPENALEX, CROSSREF_SOURCE, ARXIV_SOURCE, SEMANTIC_SCHOLAR]

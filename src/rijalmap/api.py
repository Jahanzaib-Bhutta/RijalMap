"""HTTP API and the web page.

Run from the project root:   python -m uvicorn rijalmap.api:app --reload   then open http://127.0.0.1:8000
"""
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from rijalmap.classifier import LinkClassifier
from rijalmap.engine import HadithNotFound, IsnadGraphEngine
from rijalmap.repository import Repository

WEB_DIR = Path(__file__).resolve().parent / "web"
app = FastAPI(title="RijalMap", version="0.2")
classifier = LinkClassifier()


@lru_cache
def get_repo() -> Repository:
    return Repository()


@app.get("/api/sources")
def sources(repo: Repository = Depends(get_repo)):
    """The books available in the database."""
    return {"sources": repo.list_sources()}


@app.get("/api/graph/entry/{entry_id}")
def graph_for_entry(entry_id: int, repo: Repository = Depends(get_repo)):
    """The chain of one dataset row (what a text-search result opens)."""
    engine = IsnadGraphEngine(repo)
    try:
        engine.build_graph_for_entry(entry_id)
    except HadithNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return engine.export_cytoscape_json()


@app.get("/api/graph/{source}/{hadith_no}")
def graph_for_number(source: str, hadith_no: str, repo: Repository = Depends(get_repo)):
    """All chains stored under one book + number, merged into one graph."""
    engine = IsnadGraphEngine(repo)
    try:
        engine.build_graph(source, hadith_no)
    except HadithNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return engine.export_cytoscape_json()


@app.get("/api/search")
def search(q: str = Query(..., min_length=3, max_length=200), source: str | None = None,
           limit: int = Query(15, ge=1, le=30), repo: Repository = Depends(get_repo)):
    """Full-text search over the English and Arabic hadith text."""
    return {"query": q, "results": repo.search_text(q.strip(), source or None, limit)}


@app.get("/api/narrators/search")
def narrator_search(q: str = Query(..., min_length=2, max_length=200),
                    limit: int = Query(20, ge=1, le=50), repo: Repository = Depends(get_repo)):
    """Individual narrator search by name (Latin or Arabic; every word must match)."""
    return {"query": q, "results": repo.search_narrators(q.strip(), limit)}


def _narrator_or_404(repo: Repository, narrator_id: int):
    found = repo.get_narrators([narrator_id]).get(narrator_id)
    if found is None:
        raise HTTPException(status_code=404, detail=f"Narrator {narrator_id} is not in the dictionary.")
    return found


@app.get("/api/narrator/{narrator_id}")
def narrator(narrator_id: int,
             relations_limit: int = Query(25, ge=1, le=200),
             entries_limit: int = Query(10, ge=0, le=50),
             repo: Repository = Depends(get_repo)):
    """One narrator's dictionary entry, recorded teachers/students, and chains they appear in."""
    found = _narrator_or_404(repo, narrator_id)
    return {**asdict(found),
            "relations": repo.get_relations(narrator_id, limit=relations_limit),
            "entries": repo.narrator_entries(narrator_id, limit=entries_limit)}


@app.get("/api/narrator/{narrator_id}/relations")
def narrator_relations(narrator_id: int, kind: str = Query(..., pattern="^(teachers|students)$"),
                       q: str | None = Query(None, max_length=200),
                       limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                       repo: Repository = Depends(get_repo)):
    """One narrator's full teacher or student list, optionally filtered by name, paged."""
    _narrator_or_404(repo, narrator_id)
    return {"narrator_id": narrator_id, "kind": kind,
            **repo.get_relation_list(narrator_id, kind, limit, offset, q)}


@app.get("/api/relation")
def relation(teacher_id: int, student_id: int, repo: Repository = Depends(get_repo)):
    """Student-teacher lookup for ONE pair: is this teacher -> student link recorded,
    do the dates contradict it, and in how many chains do they sit next to each other?"""
    if teacher_id == student_id:
        raise HTTPException(status_code=400, detail="Teacher and student must be two different narrators.")
    people = repo.get_narrators([teacher_id, student_id])
    teacher, student = people.get(teacher_id), people.get(student_id)
    missing = [str(i) for i, p in ((teacher_id, teacher), (student_id, student)) if p is None]
    if missing:
        raise HTTPException(status_code=404,
                            detail=f"Narrator {', '.join(missing)} is not in the dictionary.")
    evidence = repo.relation_evidence(teacher_id, student_id)
    status, reason = classifier.classify(student, teacher, evidence["recorded"])
    return {"teacher": asdict(teacher), "student": asdict(student),
            "status": status.value, "reason": reason, **evidence}


app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(WEB_DIR / "index.html")

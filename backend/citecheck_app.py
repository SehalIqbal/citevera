"""
A small FastAPI app for the citation-check API only. The old app (main.py)
is not changed. Run from backend/ with the venv active:
  uvicorn citecheck_app:app --port 8001
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from citecheck.api import router

app = FastAPI(title="Citation check API")

# Allow the React dev server, like main.py does.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
app.include_router(router)


@app.get("/api/citecheck/health")
def health() -> dict:
    return {"status": "ok"}

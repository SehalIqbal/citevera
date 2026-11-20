"""
ResearchFlow Server — FastAPI Entry Point
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from api.routes import router
from api.websocket import ws_router

app = FastAPI(
    title="ResearchFlow — Multi-Agent Research Assistant",
    description="Professional multi-agent academic research pipeline with 6 specialized AI agents.",
    version="2.0.0",
)

# CORS — allow the React dev server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount routes
app.include_router(router)
app.include_router(ws_router)


@app.get("/")
async def root():
    return {"name": "ResearchFlow", "version": "2.0.0", "status": "running"}

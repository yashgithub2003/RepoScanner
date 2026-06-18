from fastapi import FastAPI

from app.routes.repository import router as repository_router

app = FastAPI(
    title="Repository Analyzer API",
    version="1.0.0"
)

app.include_router(
    repository_router,
    prefix="/api",
    tags=["Repository Analyzer"]
)


@app.get("/")
async def root():
    return {
        "message": "Repository Analyzer API is running"
    }
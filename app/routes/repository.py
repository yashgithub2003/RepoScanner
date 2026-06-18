from fastapi import APIRouter

from app.schemas.repository import (
    RepoAnalysisRequest
)

from app.graph.builder import (
    build_graph
)

router = APIRouter()


@router.post("/analyze-repository")
async def analyze_repository(
    request: RepoAnalysisRequest
):

    graph = await build_graph()

    result = await graph.ainvoke(
        {
            "repo_url": request.repo_url
        }
    )

    return {
        "repo_name": result["repo_name"],
        "folder_structure": result[
            "folder_structure"
        ],
        "completed_file_reports": result[
            "completed_file_reports"
        ],
        "final_report": result[
            "final_report"
        ]
    }
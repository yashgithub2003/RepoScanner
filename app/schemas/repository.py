from pydantic import BaseModel


class RepoAnalysisRequest(BaseModel):
    repo_url: str
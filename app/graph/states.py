from typing import TypedDict
from typing import List
from typing import Annotated
import operator


from typing import Any

class FileState(TypedDict):

    repo_name: str

    file_path: str

    file_content: str

    summary: str

    chunks: List[str]

    chunk_reports: Annotated[
        List[str],
        operator.add
    ]

    file_report: dict[str, Any]


class RepoState(TypedDict):

    repo_url: str

    repo_name: str

    folder_structure: str

    file_paths: List[str]

    current_file_index: int

    completed_file_reports: Annotated[
        List[dict],
        operator.add
    ]

    final_report: str
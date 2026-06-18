from .states import (
    RepoState,
    FileState
)

from langgraph.types import Send

import json


# --------------------------------------------------
# MCP Result Parser
# --------------------------------------------------

def parse_mcp_result(result):

    if isinstance(result, list):

        if not result:
            return None

        item = result[0]

        if isinstance(item, dict):
            text = item.get(
                "text",
                ""
            )
        else:
            text = getattr(
                item,
                "text",
                str(item)
            )

        text = text.strip()

        try:
            return json.loads(text)

        except Exception:
            return text

    return result

# --------------------------------------------------
# Repository Nodes
# --------------------------------------------------

async def clone_repo(
    state: RepoState,
    tools: dict
) -> dict:

    result = await tools[
        "clone_repo"
    ].ainvoke(
        {
            "repo_url":
                state["repo_url"]
        }
    )

    repo_name = parse_mcp_result(
        result
    )

    return {
        "repo_name":
            repo_name
    }


async def get_repo_structure(
    state: RepoState,
    tools: dict
) -> dict:

    result = await tools[
        "get_repo_structure"
    ].ainvoke(
        {
            "repo_name":
                state["repo_name"]
        }
    )

    repo_structure = parse_mcp_result(
        result
    )

    return {
        "folder_structure":
            repo_structure["folder_structure"],

        "file_paths":
            repo_structure["file_paths"],

        "current_file_index": 0
    }


async def generate_final_report(
    state: RepoState,
    tools: dict
) -> dict:

    result = await tools[
        "generate_repository_report"
    ].ainvoke(
        {
            "repo_name":
                state["repo_name"],

            "folder_structure":
                state[
                    "folder_structure"
                ],

            "file_reports":
                state[
                    "completed_file_reports"
                ]
        }
    )

    report = parse_mcp_result(
        result
    )

    return {
        "final_report":
            report
    }


async def delete_repo(
    state: RepoState,
    tools: dict
) -> dict:

    await tools[
        "delete_repo"
    ].ainvoke(
        {
            "repo_name":
                state["repo_name"]
        }
    )

    return {}




# --------------------------------------------------
# File Nodes
# --------------------------------------------------

async def get_file_content(
    state: FileState,
    tools: dict
) -> dict:

    result = await tools[
        "get_file_content"
    ].ainvoke(
        {
            "repo_name":
                state["repo_name"],

            "file_path":
                state["file_path"]
        }
    )

    file_content = parse_mcp_result(
        result
    )

    return {
        "file_content":
            file_content
    }


async def chunk_python_file(
    state: FileState,
    tools: dict
) -> dict:

    result = await tools[
        "chunk_python_file"
    ].ainvoke(
        {
            "code":
                state["file_content"]
        }
    )

    chunks = parse_mcp_result(
        result
    )

    return {
        "chunks":
            chunks
    }


async def review_code_chunk(
    state: FileState,
    tools: dict
) -> dict:

    summary = state.get(
        "summary",
        ""
    )

    reports = []

    for chunk in state["chunks"]:

        raw_result = await tools[
            "review_code_chunk"
        ].ainvoke(
            {
                "code_chunk": chunk,
                "previous_summary": summary
            }
        )

        result = parse_mcp_result(
            raw_result
        )

        if not isinstance(
            result,
            dict
        ):
            result = {
                "summary": summary,
                "chunk_report": str(result)
            }

        summary = result.get(
            "summary",
            summary
        )

        reports.append(
            result.get(
                "chunk_report",
                ""
            )
        )

    return {
        "summary": summary,
        "chunk_reports": reports
    }


async def generate_file_report(
    state: FileState,
    tools: dict
) -> dict:

    result = await tools[
        "generate_file_report"
    ].ainvoke(
        {
            "file_path":
                state["file_path"],

            "file_content":
                state["file_content"],

            "summary":
                state["summary"],

            "chunk_reports":
                state["chunk_reports"]
        }
    )

    report = parse_mcp_result(
        result
    )

    return {
        "file_report":
            report
    }

    
# async def collect_file_report(
#     state: FileState
# ) -> dict:

#     return {
#         "completed_file_reports": [
#             {
#                 "file_path":
#                     state["file_path"],

#                 "file_report":
#                     state["file_report"]
#             }
#         ]
#     }



async def process_file(
    state: RepoState,
    tools: dict
) -> dict:

    if (
        state["current_file_index"]
        >= len(state["file_paths"])
    ):
        return {}

    file_path = state["file_paths"][
        state["current_file_index"]
    ]

    file_state: FileState = {
        "repo_name":
            state["repo_name"],

        "file_path":
            file_path,

        "file_content": "",

        "summary": "",

        "chunks": [],

        "chunk_reports": [],

        "file_report": {}
    }

    try:

        # Read file
        file_state.update(
            await get_file_content(
                file_state,
                tools
            )
        )

        # Create chunks
        file_state.update(
            await chunk_python_file(
                file_state,
                tools
            )
        )

        # Review chunks
        file_state.update(
            await review_code_chunk(
                file_state,
                tools
            )
        )

        # Generate file report
        file_state.update(
            await generate_file_report(
                file_state,
                tools
            )
        )

    except Exception as e:

        file_state["file_report"] = {
            "error": str(e)
        }

    return {
        "completed_file_reports": [
            {
                "file_path":
                    file_path,

                "file_report":
                    file_state["file_report"]
            }
        ],

        "current_file_index":
            state["current_file_index"] + 1
    }
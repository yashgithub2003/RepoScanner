from langgraph.graph import (
    StateGraph,
    START,
    END
)

from .states import RepoState

from .nodes import (
    clone_repo,
    get_repo_structure,
    process_file,
    generate_final_report,
    delete_repo
)

from app.mcp.client import get_mcp_tools


def route_next_file(state):

    if (
        state["current_file_index"]
        < len(state["file_paths"])
    ):
        return "process_file"

    return "generate_final_report"


async def build_graph():

    tools = await get_mcp_tools()

    async def clone_repo_node(state):
        return await clone_repo(state, tools)

    async def get_repo_structure_node(state):
        return await get_repo_structure(state, tools)

    async def process_file_node(state):
        return await process_file(state, tools)

    async def generate_final_report_node(state):
        return await generate_final_report(
            state,
            tools
        )

    async def delete_repo_node(state):
        return await delete_repo(
            state,
            tools
        )

    graph = StateGraph(
        RepoState
    )

    graph.add_node(
        "clone_repo",
        clone_repo_node
    )

    graph.add_node(
        "get_repo_structure",
        get_repo_structure_node
    )

    graph.add_node(
        "process_file",
        process_file_node
    )

    graph.add_node(
        "generate_final_report",
        generate_final_report_node
    )

    graph.add_node(
        "delete_repo",
        delete_repo_node
    )

    graph.add_edge(
        START,
        "clone_repo"
    )

    graph.add_edge(
        "clone_repo",
        "get_repo_structure"
    )

    graph.add_edge(
        "get_repo_structure",
        "process_file"
    )

    graph.add_conditional_edges(
        "process_file",
        route_next_file,
        {
            "process_file":
                "process_file",

            "generate_final_report":
                "generate_final_report"
        }
    )

    graph.add_edge(
        "generate_final_report",
        "delete_repo"
    )

    graph.add_edge(
        "delete_repo",
        END
    )

    return graph.compile()
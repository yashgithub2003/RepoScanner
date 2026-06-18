from mcp.server.fastmcp import FastMCP
import os
import subprocess
import shutil
import ast
import json
import time

from dotenv import load_dotenv
from langchain_groq import ChatGroq
from pydantic import BaseModel

load_dotenv()

class ChunkReview(BaseModel):
    summary: str
    chunk_report: str

class FileReport(BaseModel):
    purpose: str
    architecture: str
    critical_issues: list[str] = []

llm = ChatGroq(
    model="llama-3.1-8b-instant",
    temperature=0
)

chunk_review_llm = llm.with_structured_output(
    ChunkReview
)

file_report_llm = llm.with_structured_output(
    FileReport
)


def invoke_with_retry(
    prompt: str,
    max_retries: int = 5
):
    last_error = None

    for attempt in range(max_retries):

        try:
            return llm.invoke(prompt)

        except Exception as e:

            last_error = e

            print(
                f"\nAttempt {attempt + 1} failed:"
            )
            print(type(e))
            print(str(e))

            error = str(e).lower()

            if any(
                x in error
                for x in [
                    "429",
                    "rate limit",
                    "too many requests"
                ]
            ):

                wait_time = 2 ** attempt

                print(
                    f"Rate limited. "
                    f"Retrying in {wait_time}s..."
                )

                time.sleep(wait_time)

                continue

            raise

    raise Exception(
        f"Maximum retries exceeded. "
        f"Last error: {last_error}"
    )


mcp = FastMCP("RepoTools")

REPO_ROOT = "repositories"

os.makedirs(
    REPO_ROOT,
    exist_ok=True
)
# --------------------------------------------------
# Repository Operations
# --------------------------------------------------
@mcp.tool()
def clone_repo(repo_url: str) -> str:

    repo_name = (
        repo_url.split("/")[-1]
        .replace(".git", "")
    )

    repo_path = os.path.join(
        REPO_ROOT,
        repo_name
    )

    if not os.path.exists(repo_path):

        subprocess.run(
            [
                "git",
                "clone",
                repo_url,
                repo_path
            ],
            check=True
        )

    return repo_name

@mcp.tool()
def delete_repo(repo_name: str) -> str:

    repo_path = os.path.join(
        REPO_ROOT,
        repo_name
    )

    if not os.path.exists(repo_path):
        return f"Repository does not exist: {repo_name}"

    shutil.rmtree(repo_path)

    return (
        f"Repository deleted successfully: "
        f"{repo_name}"
    )

@mcp.tool()
def get_repo_structure(
    repo_name: str
) -> str:

    repo_path = os.path.join(
        REPO_ROOT,
        repo_name
    )

    file_paths = []
    structure_lines = []

    ignored_dirs = {
        ".git",
        ".venv",
        "venv",
        "__pycache__",
        "node_modules",
        "dist",
        "build"
    }

    for root, dirs, files in os.walk(repo_path):

        dirs[:] = [
            d
            for d in dirs
            if d not in ignored_dirs
        ]

        level = (
            root.replace(repo_path, "")
            .count(os.sep)
        )

        indent = "    " * level

        structure_lines.append(
            f"{indent}[DIR] {os.path.basename(root)}"
        )

        for file in files:

            if file.startswith("."):
                continue

            structure_lines.append(
                f"{indent}    [FILE] {file}"
            )

            if file.endswith(".py"):

                rel_path = os.path.relpath(
                    os.path.join(root, file),
                    repo_path
                )

                file_paths.append(rel_path)

    return json.dumps(
        {
            "repo_path": repo_name,
            "folder_structure":
                "\n".join(structure_lines),
            "file_paths":
                sorted(file_paths)
        }
    )

# --------------------------------------------------
# File Operations
# --------------------------------------------------

@mcp.tool()
def get_file_content(
    repo_name: str,
    file_path: str
) -> str:

    full_path = os.path.join(
        REPO_ROOT,
        repo_name,
        file_path
    )

    with open(
        full_path,
        "r",
        encoding="utf-8",
        errors="ignore"
    ) as f:

        return f.read()

# --------------------------------------------------
# Chunking
# --------------------------------------------------
@mcp.tool()
def chunk_python_file(
    code: str
) -> str:

    try:
        tree = ast.parse(code)

    except SyntaxError:
        return json.dumps([code])

    lines = code.splitlines()

    chunks = []
    covered = set()

    # --------------------------
    # Imports Chunk
    # --------------------------

    import_nodes = [
        node
        for node in tree.body
        if isinstance(
            node,
            (
                ast.Import,
                ast.ImportFrom
            )
        )
    ]

    if import_nodes:

        start = min(
            node.lineno
            for node in import_nodes
        )

        end = max(
            getattr(
                node,
                "end_lineno",
                node.lineno
            )
            for node in import_nodes
        )

        covered.update(
            range(start, end + 1)
        )

        chunks.append(
            "\n".join(
                lines[start - 1:end]
            )
        )

    # --------------------------
    # Functions / Classes
    # --------------------------

    for node in tree.body:

        if not isinstance(
            node,
            (
                ast.FunctionDef,
                ast.AsyncFunctionDef,
                ast.ClassDef
            )
        ):
            continue

        start = node.lineno

        # Include decorators
        if getattr(
            node,
            "decorator_list",
            None
        ):
            start = min(
                decorator.lineno
                for decorator
                in node.decorator_list
            )

        end = getattr(
            node,
            "end_lineno",
            node.lineno
        )

        covered.update(
            range(start, end + 1)
        )

        chunks.append(
            "\n".join(
                lines[start - 1:end]
            )
        )

    # --------------------------
    # Remaining Code
    # --------------------------

    remaining = []

    for idx, line in enumerate(
        lines,
        start=1
    ):

        if idx not in covered:
            remaining.append(line)

    remaining_text = "\n".join(
        remaining
    ).strip()

    if remaining_text:
        chunks.append(
            remaining_text
        )

    return json.dumps(chunks)
# --------------------------------------------------
# Chunk Review
# --------------------------------------------------

@mcp.tool()
def review_code_chunk(
    code_chunk: str,
    previous_summary: str = ""
) -> str:

    prompt = f"""
You are reviewing a source code file chunk-by-chunk.

Previous Context:
{previous_summary}

The previous context contains information extracted from earlier chunks of the SAME file.

Use it as known facts.

Rules:
- Do not report missing imports if they exist in previous context.
- Do not report undefined classes/functions if they exist in previous context.
- Combine previous context with the current chunk before analyzing.
- Analyze ONLY the provided code and previous context.
- Do not speculate.
- Do not invent bugs.
- Do not propagate unverified findings.
- Verify previous findings against current context when possible.
- If no critical issue exists, return an empty finding.

Current Code Chunk:

{code_chunk}

Return ONLY valid JSON:

{{
  "summary": "maximum 50 words",
  "chunk_report": "maximum 30 words"
}}

Rules:
- summary = cumulative understanding of the file so far.
- summary must include important imports, classes, functions, and architecture discovered so far.
- chunk_report = critical issue or important finding from this chunk.
- chunk_report may be empty.
- Keep summary under 50 words.
- Keep chunk_report under 30 words.
- Ignore style issues.
- No markdown.
- No explanations.
- No extra text.
"""

    result = chunk_review_llm.invoke(
        prompt
    )

    return json.dumps(
        {
            "summary": result.summary,
            "chunk_report": result.chunk_report
        }
    )

# --------------------------------------------------
# File Report
# --------------------------------------------------

@mcp.tool()
def generate_file_report(
    file_path: str,
    file_content: str,
    summary: str,
    chunk_reports: list[str]
) -> str:

    reports_text = "\n\n".join(
        chunk_reports
    )

    prompt = f"""
You are a senior software engineer reviewing a source code file.

File:
{file_path}

Code Preview:
{file_content[:4000]}

Overall Understanding:
{summary}

Chunk Findings:
{reports_text}

Return a FileReport object.

Schema:

purpose:
- Maximum 20 words
- Describe the primary responsibility of the file

architecture:
- Maximum 20 words
- Describe key components, frameworks, or architecture

critical_issues:
- Maximum 3 items
- Each item maximum 10 words

Rules:

- Analyze the ACTUAL CODE first.
- Use summary and chunk findings only as supporting context.
- If summary conflicts with code, trust the code.
- Every issue must be directly supported by visible code.
- Do NOT speculate.
- Do NOT assume missing files.
- Do NOT assume missing imports.
- Do NOT assume missing environment variables.
- Do NOT assume runtime failures.
- Do NOT invent bugs.
- Ignore style issues.
- Merge duplicate findings.
- If no critical issue exists, return an empty list.
- No code generation.
- No markdown.
- No explanations.
"""

    result = file_report_llm.invoke(
        prompt
    )

    return json.dumps(
        {
            "purpose":
                result.purpose,

            "architecture":
                result.architecture,

            "critical_issues":
                result.critical_issues
        }
    )

# --------------------------------------------------
# Repository Report
# --------------------------------------------------
@mcp.tool()
def generate_repository_report(
    repo_name: str,
    folder_structure: str,
    file_reports: list[dict]
) -> str:

    summaries = []

    for r in file_reports:

        try:

            report = r["file_report"]

            if isinstance(
                report,
                str
            ):
                report = json.loads(
                    report
                )

            summaries.append(
                f"""
FILE: {r['file_path']}
Purpose: {report.get('purpose', '')}
Architecture: {report.get('architecture', '')}
Issues: {', '.join(report.get('critical_issues', []))}
"""
            )

        except Exception as e:

            summaries.append(
                f"""
FILE: {r['file_path']}
Summary unavailable
Error: {str(e)}
"""
            )

    reports_text = "\n".join(
        summaries
    )

    prompt = f"""
You are a senior software architect.

Repository:
{repo_name}

Folder Structure:
{folder_structure}

File Summaries:
{reports_text}

Create a concise repository review.

Return only:

# Purpose
1-2 sentences

# Architecture
1-2 sentences

# Key Components
Maximum 5 bullets

# Key Findings
Maximum 10 bullets total.
Include only:
- Bugs
- Security risks
- Performance issues
- Major code quality concerns

# Top Refactoring Opportunities
Maximum 5 bullets

# Assessment
2-3 sentences

Rules:

- Analyze ONLY the provided repository information.
- Use ONLY evidence from File Summaries and Folder Structure.
- Do NOT speculate about code not shown.
- Do NOT assume missing systems, services, databases, APIs, or infrastructure.
- Do NOT recommend databases, caching, queues, microservices, event-driven architectures, cloud services, or design patterns unless explicitly supported by the repository information.
- Every finding must be traceable to at least one file summary.
- Every refactoring opportunity must be supported by repository evidence.
- If no refactoring opportunity is clearly visible, return:
  - None identified
- If no critical findings exist, return:
  - No critical findings identified
- Merge duplicate findings.
- Prioritize critical and high-impact issues.
- Ignore minor style issues.
- Do not repeat information.
- Entire report under 300 words.
- Be concise and actionable.
"""

    response = invoke_with_retry(
        prompt
    )

    return response.content

if __name__ == "__main__":
    mcp.run()
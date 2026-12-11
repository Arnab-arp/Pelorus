from mcp.server.mcpserver import MCPServer
from investigator.config import _max_tool_output_char, _repo
from investigator.p_utility import prints
from subprocess import run, TimeoutExpired
from pathlib import Path
from sys import stderr

mcp = MCPServer("Pelorus MCP")

def verify_repo():
    check_git = run(["git", "--version"],
                               capture_output=True,
                               timeout=10)
    if check_git.returncode != 0:
        prints("No Git Found.", color="red", prefix="x", file=stderr)
        raise RuntimeError("Git Is Not Installed. Please Intall Git First.")
    
    if not _repo.is_dir():
        prints("Not A Directory.", color="red", prefix="x", file=stderr)
        raise FileNotFoundError("Repository Path Needs To Be A Directory.")
    
    git_repo = run(["git", "rev-parse", "--show-toplevel"],
                            cwd=_repo, capture_output=True,timeout=10,
                            text=True)
    if git_repo.returncode != 0: 
        prints("Not A Git Repo.", color="red", prefix="x", file=stderr)
        raise RuntimeError("Repository Path Is Not Git Repository.")

    root = Path(git_repo.stdout.strip()).resolve()

    if root != _repo: 
        prints("Not A Git Root.", color="red", prefix="x", file=stderr)
        raise RuntimeError("Repository Path Must Point To The Git Repository Root.")

    prints("Git Repository Verified", color="green")
    return

def runGit(args):
    try:
        git_run = run(["git"] + args, cwd=_repo, capture_output=True,
                                shell=False, encoding="utf-8", timeout=10, text=True,
                                errors="replace")
    except TimeoutExpired:
        return "Error : Git Operation Timed Out."

    except OSError:
        return "Error: Could Not Execute Git."

    if git_run.returncode not in (0, 1):
        return f"Error: {git_run.stderr}"

    return git_run.stdout[:_max_tool_output_char]


def safe_filepath(file_path):
    req = Path(file_path)
    if req.is_absolute():
        raise ValueError("Absolute paths are not allowed.")

    resolved = (_repo/req).resolve()
    if not resolved.is_relative_to(_repo):
        raise ValueError("Path escapes the repository.")

    if not resolved.is_file():
        raise FileNotFoundError("File does not exist.")

    name = resolved.name.lower()
    allowed_env_files = {
        ".env.example",
        ".env.sample",
    }

    sensitive = (name == ".env" or (name.startswith(".env.") and name not in allowed_env_files)
        or name in {
            "id_rsa",
            "id_ed25519",
            "credentials.json",
            "secrets.json",
        }
        or resolved.suffix.lower() in {
            ".pem",
            ".key",
            ".p12",
            ".pfx",
        }
    )

    if sensitive:
        raise PermissionError("Sensitive files cannot be inspected.")

    return resolved


@mcp.tool()
def git_status() -> str:
    """
    Inspect the current Git branch and working tree changes.
    """
    return runGit(["status", "--short", "--branch"])

@mcp.tool()
def git_log(limit: int = 8) -> str:
    """
    Retrieve recent Git commits, including hash, date and subject.
    Args:
        limit: Number of commits to retrieve, maximum 20.
    """

    limit = max(1, min(limit, 20))

    return runGit(["log", f"-{limit}", "--date=short", "--pretty=format:%h | %ad | %s",])

@mcp.tool()
def git_diff() -> str:
    """
    Inspect tracked changes compared with HEAD.
    Secret files are excluded. Untracked files are not included.
    """

    return runGit(["diff", "--no-ext-diff", "--unified=2", "HEAD", "--", ".", ":(exclude).env", ":(exclude)**/.env", ":(exclude)**/*.pem", ":(exclude)**/*.key",":(exclude)**/*.p12",])

@mcp.tool()
def list_repo_files(limit: int = 200) -> str:
    """
    List tracked and untracked, non-ignored repository files.
    Args:
        limit: Maximum number of paths, maximum 500.
    """
    limit = max(1, min(limit, 500))
    out = runGit(["ls-files", "--cached", "--others", "--exclude-standard",])

    if out.startswith("Error:"):
        return out

    ignored_parts = {".git", ".venv", "venv", "__pycache__", "node_modules", ".idea", ".pytest_cache",}

    files = sorted(line for line in out.splitlines()
                   if line.strip() and not any(part in ignored_parts 
                                               for part in Path(line).parts))

    total = len(files)
    return (f"Total files: {total}\nShowing: {min(total, limit)}\n\n" + "\n".join(files[:limit])
    )


@mcp.tool()
def search_repo(pattern: str, max_results: int = 30) -> str:
    """
    Search tracked repository files using a regular expression.
    Args:
        pattern: Search expression.
        max_results: Maximum returned matching lines, maximum 50.
    """

    pattern = pattern.strip()
    if not pattern:
        return "Error: Search pattern cannot be empty."
    
    max_results = max(1, min(max_results, 50))
    
    out = runGit(["grep", "-n", "-I", "-E", "--", pattern,])
    if out.startswith("Error:"):
            return out

    if not out.strip():
        return "No matching lines found."

    matches = out.splitlines()
    return f"Matches returned: {min(len(matches), max_results)}\n\n" + "\n".join(matches[:max_results])


@mcp.tool()
def read_repo_file(path: str, start_line: int = 1, end_line: int = 120) -> str:
    """
    Read a specific repository file with line numbers.
    Args:
        path: Repository-relative file path.
        start_line: First line to read.
        end_line: Last line to read, maximum 200 lines per request.
    """

    try:
        filepath = safe_filepath(path)
        if start_line < 1:
            return "Error: start_line must be at least 1."
        
        if end_line < start_line:
            return "Error: end_line cannot precede start_line."

        if end_line - start_line + 1 > 200:
            return "Error: Maximum 200 lines per request."

        if filepath.stat().st_size > 100000:
            return "Error: File exceeds the 100 KB inspection limit."

        content = filepath.read_text(encoding="utf-8-sig")
        lines = content.splitlines()

        selected_lines = lines[start_line-1 : end_line]

        if not selected_lines:
            return "Requested line range is empty."

        formatted = []
        for idx, line in enumerate(selected_lines, start=start_line):
            formatted.append(f"{idx}: {line}")

        return "\n".join(formatted)[:_max_tool_output_char]

    except (ValueError, PermissionError, FileNotFoundError) as e:
        return f"Error: {e}"

    except UnicodeDecodeError:
        return "Error: File is not valid UTF-8 text."

verify_repo()
if __name__ == "__main__":
    mcp.run(transport="stdio")
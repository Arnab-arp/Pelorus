from investigator.mcp_server.tools._common import run_git, safe_repo_file, visible_repo_files
from investigator.mcp_server.tools._common import is_sensitive_path
from config.agent_config import MAX_TOOL_OUTPUT_CHARS

def is_sensitive_match(line: str) -> bool:
    """
    Filter obvious secret file paths from Git grep results.
    """
    path = line.split(":", 1)[0]
    return is_sensitive_path(path)


def register_tools(mcp):

    @mcp.tool()
    def git_status() -> str:
        """
        Inspect the current Git branch and working tree changes.
        """
        return run_git(["status", "--short", "--branch"])

    @mcp.tool()
    def git_log(limit: int = 8) -> str:
        """
        Retrieve recent commits.
        Args:
            limit: Number of commits to retrieve. Maximum 20.
        """
        limit = max(1, min(int(limit), 20))
        return run_git(["log", f"-{limit}", "--date=short", "--pretty=format:%h | %ad | %s"])

    @mcp.tool()
    def git_diff() -> str:
        """
        Inspect tracked changes compared with HEAD.
        Sensitive files are excluded.
        Untracked files are not included.
        """

        return run_git([
            "diff",
            "--no-ext-diff",
            "--unified=2",
            "HEAD",
            "--",
            ".",
            ":(exclude).env",
            ":(exclude)**/.env",
            ":(exclude)**/.env.*",
            ":(exclude)**/*.pem",
            ":(exclude)**/*.key",
            ":(exclude)**/*.p12",
            ":(exclude)**/*.pfx",
            ":(exclude)**/credentials.json",
            ":(exclude)**/secrets.json",
        ])


    @mcp.tool()
    def list_repo_files(limit: int = 200) -> str:
        """
        List tracked and untracked, non-ignored repository files.
        Args:
            limit: Maximum number of paths. Maximum 500.
        """
        limit = max(1, min(int(limit), 500))
        output = run_git([
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard"
        ])
        if output.startswith("Error:"):
            return output
        files = visible_repo_files(output)
        return f"Total files: {len(files)}\nShowing: {min(len(files), limit)}\n\n" + "\n".join(files[:limit])[:MAX_TOOL_OUTPUT_CHARS]


    @mcp.tool()
    def search_repo(pattern: str, max_results: int = 30) -> str:
        """
        Search tracked repository files using a regular expression.
        Args:
            pattern: Search expression.
            max_results: Maximum matching lines. Maximum 50.
        """
        pattern = str(pattern).strip()

        if not pattern:
            return "Error: Search pattern cannot be empty."
        if "\x00" in pattern:
            return "Error: Invalid search pattern."
        
        max_results = max(1, min(int(max_results), 50))

        output = run_git(["grep", "-n", "-I", "-E", "--", pattern])

        if output.startswith("Error:"):
            return output

        if not output.strip():
            return "No matching lines found."

        matches = []
        for line in output.splitlines():
            if not is_sensitive_match(line):
                matches.append(line)

        return (f"Matches returned: {min(len(matches), max_results)}\n\n" + "\n".join(matches[:max_results]))[:MAX_TOOL_OUTPUT_CHARS]

    @mcp.tool()
    def read_repo_file(path: str, start_line: int = 1, end_line: int = 120) -> str:
        """
        Read a permitted repository file with line numbers.
        Args:
            path: Repository-relative file path.
            start_line: First line to read.
            end_line: Last line to read. Maximum 200 lines.
        """
        try:
            _, filepath = safe_repo_file(path)
            start_line = int(start_line)
            end_line = int(end_line)

            if start_line < 1:
                return "Error: start_line must be at least 1."

            if end_line < start_line:
                return "Error: end_line cannot precede start_line."

            if end_line - start_line + 1 > 200:
                return "Error: Maximum 200 lines per request."

            if filepath.stat().st_size > 100_000:
                return "Error: File exceeds the 100 KB inspection limit."

            content = filepath.read_text(encoding="utf-8-sig")
            lines = content.splitlines()
            selected = lines[start_line - 1:end_line]

            if not selected:
                return "Requested line range is empty."
            
            formatted = []

            for index, line in enumerate(selected, start=start_line):
                formatted.append(f"{index}: {line}")

            return "\n".join(formatted)[:MAX_TOOL_OUTPUT_CHARS]

        except (ValueError, PermissionError, FileNotFoundError, UnicodeDecodeError) as exc:
            return f"Error: {exc}"
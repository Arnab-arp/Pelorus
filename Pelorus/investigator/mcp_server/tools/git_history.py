import re
from config.agent_config import SAFE_DIFF_PATHS
from investigator.mcp_server.tools._common import run_git,safe_repo_file, is_sensitive_path

REF_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,199}")

def resolve_commit(ref):
    """
    Resolve a branch, tag, or commit hash to a commit hash.
    """
    ref = str(ref).strip()
    if not ref or not REF_PATTERN.fullmatch(ref) or ".." in ref or "//" in ref or ref.endswith("/") or ref.endswith("."):
        raise ValueError("Invalid Git reference.")

    output = run_git(["rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}"])

    if output.startswith("Error:") or not output.strip():
        raise ValueError(f"Git reference does not resolve to a commit: {ref}")
    
    return output.strip().splitlines()[0]


def register_tools(mcp):
    @mcp.tool()
    def get_git_log(limit: int = 15) -> str:
        """
        Retrieve recent commits with hashes, authors, dates, and messages.
        Args:
            limit: Number of commits. Maximum 50.
        """
        limit = max(1, min(int(limit), 50))
        return run_git([
            "log",
            "-n",
            str(limit),
            "--date=iso-strict",
            "--format=%H%x09%an%x09%ad%x09%s"])


    @mcp.tool()
    def get_commit_diff(commit_hash: str) -> str:
        """
        Inspect the full code diff for a specific commit.
        Args:
            commit_hash: A full or abbreviated hexadecimal commit hash.
        """
        commit = resolve_commit(commit_hash)

        return run_git([
            "show",
            "--no-ext-diff",
            "--format=fuller",
            commit,
            "--",
            *SAFE_DIFF_PATHS,
        ])


    @mcp.tool()
    def get_diff_between_refs(
        base_ref: str,
        target_ref: str,
    ) -> str:
        """
        Compare changes between two branches, tags, or commits.
        Args:
            base_ref: Starting branch, tag, or commit.
            target_ref: Target branch, tag, or commit.
        """

        base = resolve_commit(base_ref)
        target = resolve_commit(target_ref)
        
        return run_git([
            "diff",
            "--no-ext-diff",
            "--unified=3",
            base,
            target,
            "--",
            *SAFE_DIFF_PATHS])

    @mcp.tool()
    def get_recently_changed_files(days: int = 7) -> str:
        """
        List files changed in the most recent N days.
        Args:
            days: Number of days to look back. Maximum 3650.
        """

        days = max(1, min(int(days), 3650))

        output = run_git([
            "log",
            f"--since={days} days ago",
            "--name-only",
            "--pretty=format:",
            "--diff-filter=ACMR",
            "--all"])

        if output.startswith("Error:"):
            return output

        files = {line for line in output.splitlines()if line.strip() and not is_sensitive_path(line.strip())}

        if not files:
            return f"No visible files changed in the last {days} days."
        
        return f"Files changed in the last {days} days:\n\n" + "\n".join(sorted(files))

    @mcp.tool()
    def get_file_history(file_path: str, limit: int = 10) -> str:
        """
        View commit history affecting a particular file.
        Args:
            file_path: Repository-relative file path.
            limit: Maximum number of commits. Maximum 50.
        """

        relative, _ = safe_repo_file(file_path, must_exist=False, check_extension=False)
        limit = max(1, min(int(limit), 50))

        return run_git([
            "log",
            "-n",
            str(limit),
            "--date=iso-strict",
            "--format=%H%x09%an%x09%ad%x09%s",
            "--",
            f":(literal){relative}"])
    
    @mcp.tool()
    def get_git_blame(file_path: str, start_line: int, end_line: int) -> str:
        """
        Identify the commits and authors responsible for a line range.
        Args:
            file_path: Repository-relative file path.
            start_line: First line number.
            end_line: Last line number. Maximum 200 lines per call.
        """
        relative, _ = safe_repo_file(file_path)
        start_line = int(start_line)
        end_line = int(end_line)

        if start_line < 1:
            return "Error: start_line must be at least 1."

        if end_line < start_line:
            return "Error: end_line cannot precede start_line."

        if end_line - start_line + 1 > 200:
            return "Error: Maximum 200 lines per request."

        return run_git([
            "blame",
            "-L",
            f"{start_line},{end_line}",
            "--",
            f":(literal){relative}"])

    @mcp.tool()
    def get_file_at_commit(file_path: str, commit_hash: str) -> str:
        """
        Retrieve a file's contents from a historical commit.
        Args:
            file_path: Repository-relative file path.
            commit_hash: Branch, tag, or commit hash.
        """
        relative, _ = safe_repo_file(file_path, must_exist=False, check_extension=False)
        commit = resolve_commit(commit_hash)

        return run_git([
            "show",
            f"{commit}:{relative}"])

    @mcp.tool()
    def search_commit_messages(keyword: str) -> str:
        """
        Search commit messages for a keyword.
        Args:
            keyword: Text such as fix, bug, or a feature name.
        """

        keyword = str(keyword).strip()

        if not keyword:
            return "Error: Keyword cannot be empty."

        if "\x00" in keyword or len(keyword) > 150:
            return "Error: Invalid keyword."

        return run_git([
            "log",
            "--all",
            "-n",
            "40",
            "--date=short",
            "--format=%H | %an | %ad | %s",
            "--regexp-ignore-case",
            f"--grep={keyword}"])

    @mcp.tool()
    def search_code_history_pickaxe(search_string: str) -> str:
        """
        Find commits that added or removed a specific string.
        Args:
            search_string: Code snippet, function name, or identifier.
        """

        search_string = str(search_string)

        if not search_string.strip():
            return "Error: Search string cannot be empty."

        if "\x00" in search_string or len(search_string) > 200:
            return "Error: Search string is too long or invalid."

        return run_git([
            "log",
            "--all",
            "-n",
            "40",
            "--date=short",
            "--format=%H | %an | %ad | %s",
            f"-S{search_string}",
            "--",
            *SAFE_DIFF_PATHS])




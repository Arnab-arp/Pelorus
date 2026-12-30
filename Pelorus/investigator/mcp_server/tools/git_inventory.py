from investigator.mcp_server.tools._common import run_git, is_sensitive_path, is_ignored_directory
from config.agent_config import MAX_TOOL_OUTPUT_CHARS

def register_tools(mcp):
    @mcp.tool()
    def list_tracked_files() -> str:
        """
        List Git-tracked files, excluding sensitive paths and ignored
        directories.
        Git's ls-files command returns tracked files. Untracked files
        are not included in this tool.
        """
        output = run_git([
            "ls-files",
            "-z"])

        if output.startswith("Error:"):
            return output
        
        paths = [path for path in output.split("\x00") if path.strip()]
        visible = []

        for path in paths:
            if is_sensitive_path(path):
                continue
            if is_ignored_directory(path):
                continue
            visible.append(path)
        visible = sorted(set(visible))
        result = f"Total visible tracked files: {len(visible)}\n\n" + "\n".join(visible)

        return result[:MAX_TOOL_OUTPUT_CHARS]

    @mcp.tool()
    def get_branches_and_tags() -> str:
        """
        List local branches and tags, sorted by Git's creator date.
        Note:
        Git does not reliably store the original creation timestamp
        for every branch. Git's creatordate is the available sort
        field, and for branches it generally corresponds to the
        date of the referenced commit.
        """

        output = run_git([
            "for-each-ref",
            "--sort=-creatordate",
            "--format=%(creatordate:iso8601) | %(refname:short) | %(objectname:short)",
            "refs/heads",
            "refs/tags"])

        if output.startswith("Error:"):
            return output

        return "Branches and tags sorted by Git creator date:\n\n"+ output


    @mcp.tool()
    def get_repo_contributors_and_stats() -> str:
        """
        Summarize repository contributors and total reachable commits.
        """
        commit_count = run_git([
            "rev-list",
            "--all",
            "--count"])

        if commit_count.startswith("Error:"):
            return commit_count
        
        contributors = run_git([
            "shortlog",
            "-sne",
            "--all"])

        if contributors.startswith("Error:"):
            return contributors

        return (
            f"Total reachable commits: {commit_count.strip()}\n\n"
            "Contributors and commit counts:\n\n"
            f"{contributors}"
        )[:MAX_TOOL_OUTPUT_CHARS]
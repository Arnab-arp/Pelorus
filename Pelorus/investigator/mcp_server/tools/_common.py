import os
import fnmatch
import logging
import subprocess
from subprocess import run, TimeoutExpired
from typing import List
from pathlib import Path, PurePosixPath
from config.agent_config import ALLOWED, GIT_TIMEOUT_SECONDS, MAX_TOOL_OUTPUT_CHARS, SECRETS

logger = logging.getLogger(__name__)

def _execute_git(args: List[str], cwd: Path):
    """
    Execute one explicitly permitted Git command.
    """
    if not args:
        raise ValueError("Arguments are empty")
    if not cwd:
        raise ValueError("Current Working Directory is empty")
    
    cmd = args[0]
    if cmd not in ALLOWED["git_commands"]:
        raise PermissionError(f"Command is not allowed: {cmd}")

    logger.info("Git operation started: %s", cmd)

    return run(
        ["git", *args],
        cwd=cwd,  # Important: cwd must be a keyword argument
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=GIT_TIMEOUT_SECONDS,
        shell=False,
        check=False
    )

def get_repo_root():
    """
    Resolve and verify the repository assigned 
    to this MCP process, provided by MCP bridge
    """
    raw_path = os.getenv("PELORUS_REPO_PATH", "").strip()
    if not raw_path:
        raise RuntimeError("PELORUS_REPO_PATH was not provided to the MCP server.")
    root = Path(raw_path).expanduser().resolve()
    if not root.is_dir():
        raise FileNotFoundError(f"Repository directory does not exist: {root}")
    
    try:
        out = _execute_git(["rev-parse", "--show-toplevel"], cwd=root)
    
    except FileNotFoundError as e:
        raise RuntimeError("Git executable was not found.") from e

    except TimeoutExpired as e:
        raise RuntimeError("Git repository verification timed out.") from e
    
    if out.returncode != 0:
        raise RuntimeError("The selected directory is not a valid Git repository.")

    git_root = Path(out.stdout.strip()).resolve()

    if git_root != root:
        raise RuntimeError("The selected directory must be the Git repository root.")
    return root


def verify_repo():
    """
    Verify the current repository and write a log entry.
    """
    root = get_repo_root()
    logger.info("MCP server connected to repository: %s", root)

    return root


def run_git(args:List[str]):
    """
    Run an allowlisted Git command in the active repository.
    """
    root = get_repo_root()
    
    try:
        result = _execute_git(args, cwd=root)
    except TimeoutExpired:
        logger.warning("Git operation timed out: %s", args[0])
        return "Error: Git operation timed out."
    except OSError:
        logger.exception("Could not execute Git.")
        return "Error: Could not execute Git."

    if result.returncode not in (0, 1):
        error = result.stderr.strip() or "Git operation failed."
        logger.warning("Git operation failed: %s | %s", args[0], error[:500])
        return f"Error: {error[:1000]}"

    return result.stdout[:MAX_TOOL_OUTPUT_CHARS]

def is_sensitive_path(file_path):
    """
    Return True when a repository path matches a secret pattern.
    """
    normalized = str(file_path).replace("\\", "/").strip("/")
    filename = PurePosixPath(normalized).name.lower()
    if filename in {".env.example", ".env.sample"}:
        return False
    
    parts = normalized.lower().split("/")
    for pattern in SECRETS:
        pattern = pattern.lower()
        if fnmatch.fnmatch(normalized.lower(), pattern):
            return True

        if any(fnmatch.fnmatch(part, pattern) for part in parts):
            return True

    return False


def safe_repo_file(file_path, *, must_exist=True, check_extension=True):
    """
    Checks or validate a repository relative path
    """
    raw = str(file_path).strip().replace("\\", "/")
    if not raw:
        raise ValueError("File path cannot be empty.")
    
    if "\x00" in raw or ":" in raw:
        raise ValueError("Invalid file path.")
    
    relative = PurePosixPath(raw)
    if relative.is_absolute():
        raise ValueError("Absolute paths are not allowed.")
    
    if any(part == ".." for part in relative.parts):
        raise ValueError("Parent-directory traversal is not allowed.")

    root = get_repo_root()
    resolved_path = root.joinpath(*relative.parts).resolve()

    if not resolved_path.is_relative_to(root):
        raise ValueError("Path escapes the repository.")

    relative_path = resolved_path.relative_to(root).as_posix()

    if is_sensitive_path(relative_path):
        raise PermissionError("Sensitive files cannot be inspected.")

    if must_exist and not resolved_path.is_file():
        raise FileNotFoundError("File does not exist in the selected repository.")

    if check_extension:
        filename = resolved_path.name
        suffix = resolved_path.suffix.lower()

        if filename not in ALLOWED["filenames"] and suffix not in ALLOWED["extensions"]:
            raise PermissionError(f"File type is not permitted: {suffix or filename}")

    return relative_path, resolved_path


def is_ignored_directory(file_path: str):
    """
    Check whether a path is inside a configured ignored directory.
    """
    parts = PurePosixPath(str(file_path).replace("\\", "/")).parts
    return any(part in ALLOWED["ignored_dirs"]for part in parts)


def visible_repo_files(output: str):
    """
    Filter Git file-list output to visible, non-sensitive paths.
    """
    if output.startswith("Error:"):
        return []
    files = []
    for line in output.splitlines():
        path = line.strip()
        if not path:
            continue
        if is_sensitive_path(path):
            continue
        if is_ignored_directory(path):
            continue
        files.append(path)
    return sorted(set(files))




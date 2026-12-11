import os
from pathlib import Path
from dotenv import load_dotenv
try:
    from .p_utility import prints
except ImportError:
    from p_utility import prints

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(override=True)

def _get_int_env(var_name: str, default: int) -> int:
    val = os.getenv(var_name, "").strip()
    return int(val) if val else default

_chroma_path = BASE_DIR/"data" /"chroma"
_logs_path = BASE_DIR/"data"/"logs"
_mcp_server_path = BASE_DIR/"investigator"/"mcp_server"/"server.py"

_sent_trans_path = _chroma_path/"hface" 
_sent_trans_path.mkdir(exist_ok=True, parents=True)
os.environ["HF_HOME"] = str(_sent_trans_path)


_key = os.getenv("GEMINI_API_KEY", "").strip()
_model = os.getenv("GEMINI_MODEL", "").strip()
_effort = os.getenv("EFFORT", "low").strip()
_max_token_output = _get_int_env("MAX_TOKEN_OUTPUT", 1800)


_raw_repo = os.getenv("REPO_PATH", "").strip()
_repo = Path(_raw_repo).expanduser().resolve() if _raw_repo else None

_redis = os.getenv("REDIS_URL", "").strip()



_max_tool_round = _get_int_env("MAX_TOOL_ROUNDS", 5)
_max_tool_calls = _get_int_env("MAX_TOOL_CALLS", 10)
_max_tool_output_char = _get_int_env("MAX_TOOL_OUTPUT_CHARS", 6000)


def check_cfg():
    _chroma_path.mkdir(parents=True, exist_ok=True)
    _logs_path.mkdir(parents=True, exist_ok=True)

    if not _key:
        raise ValueError("No Key Found.")
    if not _model:
        raise ValueError("No Model Found.")
    if not _redis:
        raise ValueError("No Redis URL Found.")

    if not isinstance(_repo, Path) or not _repo.is_dir():
        raise ValueError("Repo path must point to an existing directory.")

    if _max_tool_round < 1:
        raise ValueError("Max Tool Round Must Be At Least 1.")
    if _max_tool_calls < 1:
        raise ValueError("Max Tool Call Must Be At Least 1.")
    if _max_tool_output_char < 500:
        raise ValueError("Tool Output Must Be At Least 500 Characters.")

    if not _mcp_server_path.is_file():
        raise FileNotFoundError("No MCP Source File Found.")
    prints("All Validated!", prefix="CONFIG", color="green")
    return
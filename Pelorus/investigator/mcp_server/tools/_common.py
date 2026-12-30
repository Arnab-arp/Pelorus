import os
import fnmatch
import logging
import subprocess
from pathlib import Path
from config.agent_config import (ALLOWED, GIT_TIMEOUT_SECONDS, 
                                 MAX_TOOL_OUTPUT_CHARS, SECRETS, 
                                 SAFE_DIFF_PATHS)

logger = logging.getLogger(__name__)

def _execute_git(args, cwd):
    ...

def get_repo_root():
    ...

def verify_repo():
    ...

def run_git(args):
    ...

def is_sensitive_path(file_path):
    ...

def safe_repo_file(file_path, *, must_exist=True, check_extension=True):
    ...

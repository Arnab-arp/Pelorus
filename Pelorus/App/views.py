import os
import stat
import asyncio
import json
import logging
import re
import shutil
import subprocess
from subprocess import run, TimeoutExpired
from pathlib import Path
from urllib.parse import urlsplit
from App.models import ChatMessage, ChatSession
from config.agent_config import CLONE_TIMEOUT_SECONDS, MCP_SERVER_PATH, TEMP_STORAGE
from django.shortcuts import render
from django.http import JsonResponse, HttpRequest, HttpResponseNotAllowed
from investigator import PelorusAgent, Memory, ToolCache, MCPBridge

logger = logging.getLogger(__name__)

memory = Memory()

class RepositoryCloneError(Exception):
    """
    Raised when GitHub repository can not be cloned
    """

def index(request: HttpRequest):
    if request.method == "GET":
        return render(request, "App/index.html")
    else:
        return HttpResponseNotAllowed(["GET", "POST"])

def chat(request: HttpRequest):
    return render(request, "App/chat_interface.html")



def json_error(msg, status):
    return JsonResponse({"error": msg}, status=status)

def readJSONbody(request: HttpRequest):
    try:
        data = json.loads(request.body.decode("utf-8"))

    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise ValueError("Invalid JSON request body.") from e

    if not isinstance(data, dict):
        raise ValueError("Request body must be a JSON object.")

    return data


def serialize_msg(message:ChatMessage):
    return {
        "id": message.pk,
        "role": message.role,
        "content": message.content,
        "created_at": message.created_at.isoformat(),
    }

def serialize_session(session: ChatSession):
    return {
        "id": str(session.pk),
        "repo_url": session.repo_url,
        "title": session.title,
        "created_at": session.created_at.isoformat(),
    }


def norm_github_url(raw_url):
    raw_url = str(raw_url).strip()
    if not raw_url:
        raise ValueError("Please provide a GitHub repository URL.")

    if len(raw_url) > 500:
        raise ValueError("Repository URL is too long.")

    parsed = urlsplit(raw_url)

    if parsed.scheme.lower() != "https":
        raise ValueError("Use an HTTPS GitHub repository URL.")

    if parsed.hostname not in {"github.com", "www.github.com"}:
        raise ValueError("Only github.com repository URLs are supported.")

    if parsed.username or parsed.password or parsed.port is not None or parsed.query or parsed.fragment:
        raise ValueError("The repository URL contains unsupported components.")

    parts = [part for part in parsed.path.strip("/").split("/") if part]
    print(parts)
    if len(parts) != 2:
        raise ValueError("Expected a URL in this format:\n'https://github.com/owner/repository'")

    owner, repo = parts

    if not re.fullmatch(r"[A-Za-z0-9_.-]+", owner):
        raise ValueError("Invalid GitHub owner name.")

    if not re.fullmatch(r"[A-Za-z0-9_.-]+", repo):
        raise ValueError("Invalid GitHub repository name.")

    repo = repo.removesuffix(".git")
    if not repo:
        raise ValueError("Invalid repository name.")

    normalized_url = f"https://github.com/{owner}/{repo}.git"

    return normalized_url, repo

def clone_repo(repo_url, session_id):
    TEMP_STORAGE.mkdir(parents=True, exist_ok=True)
    destination = (TEMP_STORAGE/str(session_id)).resolve()

    if destination.exists():
        raise RepositoryCloneError("Repository already exists.")

    logger.info("Cloning repository %s into %s", repo_url, destination)

    try:
        out = run([
            "git",
            "clone",
            repo_url,
            str(destination),
        ],
        cwd=TEMP_STORAGE,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=CLONE_TIMEOUT_SECONDS,
        shell=False,
        check=False)

    except FileNotFoundError as e:
        logger.exception("Git executable was not found.")
        raise RepositoryCloneError("Git is not installed or is not available in PATH.") from e

    except TimeoutError as e:
        logger.exception("Repository cloning timed out.")
        shutil.rmtree(destination, ignore_errors=True)
        raise RepositoryCloneError("Repository cloning timed out.") from e

    if out.returncode != 0:
        logger.error("Git clone failed: %s", out.stderr[:2000])
        shutil.rmtree(destination, ignore_errors=True)
        raise RepositoryCloneError(out.stderr.strip()[:1000] or "Git could not clone the repository.")

    logger.info("Repository clone completed: %s", destination)
    return destination


def run_agent_turn(session: ChatSession, query, conversation_hist, init_investigation):
    """
    The Agent runs against the repository stored in this ChatSession.
    A separate MCP process is created for each request. It's repository
    path is derived from current session, not from global settings"
    """
    repo_path = Path(session.repo_path).expanduser().resolve()
    if not repo_path.is_dir():
        raise FileNotFoundError("The cloned repository for this chat session is missing.")

    cache = None
    try:
        global memory
        cache = ToolCache()
        agent = PelorusAgent(memory=memory)
        bridge = MCPBridge(repo_path=repo_path, server_path=MCP_SERVER_PATH, cache=cache, memory=memory)
        
        async def execute():
            async with bridge:
                return await agent.investigate(query=query,
                                               bridge=bridge,
                                               conversation_hist=conversation_hist or [],
                                               init_investigation=init_investigation)
        return asyncio.run(execute())

        
    finally:
        if cache is not None:
            cache.close()

def sessions_api(request: HttpRequest):
    if request.method == "GET":
        try:
            sessions = ChatSession.objects.order_by("-created_at")
            return JsonResponse({
                    "sessions": [serialize_session(session) for session in sessions]
                    })

        except Exception:
            logger.exception("Could not load chat sessions.")
            return json_error("Could not load chat sessions.", 500)

    # For POST: we create a session and clone the repository
    if request.method == "POST":

        session = None
        destination = None

        try:
            data = readJSONbody(request)
            normalized_url, repository_name = (norm_github_url(data.get("repo_url", "")))
            session = ChatSession.objects.create(repo_url=normalized_url,
                                                 repo_path="",
                                                 title=repository_name[:200])
            
            destination = clone_repo(normalized_url,session.pk)
            session.repo_path = str(destination.resolve())

            session.save(update_fields=["repo_path"])

            # first report generates automatically
            initial_query = """
- Perform the initial investigation of this repository.
- Understand its structure, primary technologies, main entry points, important dependencies, and overall architecture.
- Report confirmed findings and relevant observations. Do not invent issues merely to fill the report.
"""
            try:
                report = run_agent_turn(session=session,
                                        query=initial_query,
                                        conversation_hist=[],
                                        init_investigation=True)
                
            except Exception:
                logger.exception("Initial repository investigation failed: %s", session.pk)


                report = (
                    "The repository was cloned successfully, but "
                    "Pelorus could not complete the initial investigation. "
                    "Check data/logs/dump.log, then send a message "
                    "to retry the investigation.")

            initial_message = ChatMessage.objects.create(session=session,
                                                         role="assistant",
                                                         content=report)

            logger.info("Chat session created: %s", session.pk)

            return JsonResponse({
                    "session": serialize_session(session),
                    "messages": [
                        serialize_msg(initial_message)
                    ],
                },
                status=201,
            )

        except ValueError as e:
            return json_error(str(e), 400)

        except RepositoryCloneError as e:
            logger.warning("Repository clone failed: %s", e)

            if session is not None:
                session.delete()

            if destination is not None:
                shutil.rmtree(destination, ignore_errors=True)

            return json_error(str(e), 502)

        except Exception:
            logger.exception("Could not create a chat session.")

            if session is not None:
                session.delete()

            if destination is not None:
                shutil.rmtree(destination, ignore_errors=True)

            return json_error("Could not create the chat session. Check the Pelorus log.", 500)

    return json_error("Method not allowed.", 405,)


def session_api(request: HttpRequest, session_id):
    if request.method != "GET":
        return json_error("Method not allowed.", 405)

    try:

        session = ChatSession.objects.filter(
            pk=session_id
        ).first()

        if session is None:
            return json_error("Chat session not found.", 404)
        
        messages = session.messages.order_by("created_at", "id")

        return JsonResponse({
                "session": serialize_session(session),
                "messages": [serialize_msg(message) for message in messages]
            }
        )

    except Exception:
        logger.exception("Could not load session %s", session_id)

        return json_error("Could not load the selected chat session.", 500)


def messages_api(request: HttpRequest, session_id):
    if request.method != "POST":
        return json_error("Method not allowed.", 405)

    try:
        session = ChatSession.objects.filter(pk=session_id).first()

        if session is None:
            return json_error("Chat session not found.", 404)

        repo_path = Path(session.repo_path).expanduser().resolve()

        if not repo_path.is_dir():
            return json_error("The repository for this session is missing.", 409)

        data = readJSONbody(request)

        content = str(data.get("content", "")).strip()

        if not content:
            return json_error("Message cannot be empty.", 400)

        if len(content) > 20000:
            return json_error("Message is too long.", 400)

        previous_messages = list(session.messages.order_by("created_at", "id",).values("role","content"))
        conversation_history = previous_messages[-20:]

        user_message = ChatMessage.objects.create(session=session, 
                                                  role="user", 
                                                  content=content)
        try:
            answer = run_agent_turn(
                session=session,
                query=content,
                conversation_hist=conversation_history,
                init_investigation=False,
            )

        except Exception:
            logger.exception("Agent request failed for session %s", session.pk)

            return json_error("Pelorus could not complete the request. Check the application log and try again.", 502)

        assistant_message = ChatMessage.objects.create(
            session=session,
            role="assistant",
            content=answer,
        )

        return JsonResponse({"user_message": serialize_msg(user_message),
                             "assistant_message": serialize_msg(assistant_message)
                             })

    except ValueError as e:
        return json_error(str(e), 400)

    except Exception:
        logger.exception("Could not process a chat message for %s", session_id)

        return json_error("Could not process the chat message. Check the Pelorus log.", 500)

def csrf_failure(request: HttpRequest, reason=""):

    if request.path.startswith("/api/"):
        return json_error("CSRF verification failed. Refresh the page and try again.", 403)

    return render(request, "App/index.html",status=403)


def _rm_rf_readonly(func, path, exc_info):
    """
    Clear the read-only bit on Windows files like .git packfiles and retry.
    """
    os.chmod(path, stat.S_IWRITE)
    func(path)

def del_investigation(request: HttpRequest, session_id):
    global memory
    
    if request.method != "POST":
        return json_error("Method not allowed.", 405)
    
    session = ChatSession.objects.filter(pk=session_id).first()
    if session is None:
        return json_error("Chat session not found.", 404)

    try:
        if session.repo_path:
            temp_root = TEMP_STORAGE.resolve()
            repo_dir = Path(session.repo_path).expanduser().resolve()
            
            if repo_dir == temp_root or repo_dir.parent != temp_root:
                return json_error("Repository path is outside the expected Pelorus session directory.", 400)

            if repo_dir.exists() and not repo_dir.is_dir():
                return json_error("The stored repository path is not a directory.", 400)

            memory.del_investigation_mem(repo_dir)

            if repo_dir.exists():
                shutil.rmtree(repo_dir, onexc=_rm_rf_readonly)
        
        session.delete()
        logger.info("Investigation %s and its associated data were deleted.", session_id)
        return JsonResponse({
                    "success": True,
                    "message": "Investigation deleted successfully.",
                })
    except Exception:
            logger.exception("Failed to delete investigation %s", session_id)
            return json_error("Investigation deletion failed. Check the Pelorus log and retry.", 500)
    


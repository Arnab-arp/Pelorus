from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel

console = Console()

COLORS = {
    "sys_def": "\033[0m",      # Default terminal color
    "green": "\033[92m",
    "red": "\033[91m",
    "yellow": "\033[93m",
    "blue": "\033[94m",
    "cyan": "\033[96m",
    "bold": "\033[1m",
}

def prints(*args, color: str = "sys_def", prefix: str = "✓", sep: str = " ", end: str = "\n"):
    color_code = COLORS.get(color.lower(), COLORS["sys_def"])
    reset_code = COLORS["sys_def"]
    message = sep.join(str(arg) for arg in args)
    prefix_str = f"[{prefix}] " if prefix else ""
    print(f"{color_code}{prefix_str}{message}{reset_code}", end=end)


def printt(role, message, markdown_agent=True, agent_name="PELORUS"):
    """Render User vs. Agent turns as distinct Rich panels."""
    key = role.strip().lower()
    if key in {"user", "human", "input"}:
        panel = Panel(
            message,
            title="[bold bright_cyan]▶ USER[/bold bright_cyan]",
            title_align="left",
            border_style="cyan",
            padding=(0, 2),
        )
    elif key in {"agent", "bot", "robot"}:
        body = Markdown(message) if markdown_agent else message
        panel = Panel(
            body,
            title=f"[bold bright_green]◆ {agent_name} ( •‿• )[/bold bright_green]",
            title_align="left",
            border_style="green",
            padding=(0, 2),
        )
    else:
        body = Markdown(message) if markdown_agent else message
        panel = Panel(
            body,
            title=f"[bold bright_yellow]◆ {agent_name} ( ˶ˆᗜˆ˵ ) [/bold bright_yellow]",
            title_align="left",
            border_style="yellow",
            padding=(0, 2),
        )
    console.print(panel)


if __name__ == "__main__":
    printt("user", "Can you explain how asyncio event loops work in Python?")
    printt(
        "agent",
        "An event loop schedules and runs coroutines on a single thread.\n\n"
        "1. Coroutines pause at `await` when waiting for I/O.\n"
        "2. The loop switches to other ready tasks without blocking.\n"
        "3. Once I/O completes, the paused coroutine resumes.",markdown_agent=False
    )
    printt("", "Hi I am Peolorus: A Git Codebase Inverstigator Agent")
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Prompt
from rich.text import Text
from rich import box
import sys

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
    # if key in {"user", "human", "input"}:
    #     panel = Panel(
    #         message,
    #         title="[bold bright_cyan]▶ USER[/bold bright_cyan]",
    #         title_align="left",
    #         border_style="cyan",
    #         padding=(0, 2),
    #     )
    if key in {"agent", "bot", "robot"}:
        body = Markdown(message) if markdown_agent else message
        panel = Panel(
            body,
            title=f"[bold bright_green]◆ {agent_name} ( •‿• )[/bold bright_green]",
            title_align="left",
            border_style="green",
            padding=(0, 2),
        )
    elif key in {"messages", "message", "info", "information"}:
        body = Markdown(message) if markdown_agent else message
        panel = Panel(
            body,
            title=f"[bold bright_yellow]◆ {agent_name} ( ˶ˆᗜˆ˵ ) [/bold bright_yellow]",
            title_align="left",
            border_style="yellow",
            padding=(0, 2),
        )
    console.print(panel)



def _parse_number_or_str(raw):
    """Return int or float if raw parses as a finite number, otherwise str."""
    text = raw.strip()
    if not text:
        return raw
    try:
        return int(text)
    except ValueError:
        pass
    try:
        value = float(text)
        if value == value and value not in (float("inf"), float("-inf")):
            return value
    except ValueError:
        pass
    return raw


def _user_panel(content="", title="USER"):
    """Build the rounded cyan User panel matching the exact layout."""
    line = Text()
    line.append("❯: ", style="bold bright_cyan")
    line.append(content)
    return Panel(
        line,
        box=box.ROUNDED,
        title=f"[bold bright_cyan]▶ {title}[/bold bright_cyan]",
        title_align="left",
        border_style="cyan",
        padding=(0, 0),
        expand=True,
    )


def inputt(prompt="", *, title="USER", parse_number=True):
    """Render the rounded USER box, read input inside it, and return str/int/float."""
    # Print the empty rounded box (3 lines tall: top border, input line, bottom border)
    console.print(_user_panel(prompt, title=title))

    # Move cursor up 2 lines (onto the middle row) and right to column 5 ("│❯: ")
    prompt_offset = 5 + len(prompt)
    sys.stdout.write(f"\033[2A\033[{prompt_offset}G")
    sys.stdout.flush()

    raw = input()
    full_text = f"{prompt}{raw}"

    # 3. Move back up to top of the box and re-render cleanly so the right border stays aligned
    sys.stdout.write("\033[2A\r\033[J")
    sys.stdout.flush()
    console.print(_user_panel(full_text, title=title))

    return _parse_number_or_str(full_text) if parse_number else full_text


if __name__ == "__main__":
    x = inputt()
    print(x, type(x))
    printt(
        "agent",
        "An event loop schedules and runs coroutines on a single thread.\n\n"
        "1. Coroutines pause at `await` when waiting for I/O.\n"
        "2. The loop switches to other ready tasks without blocking.\n"
        "3. Once I/O completes, the paused coroutine resumes.",markdown_agent=False
    )
    # printt("", "Hi I am Peolorus: A Git Codebase Inverstigator Agent")
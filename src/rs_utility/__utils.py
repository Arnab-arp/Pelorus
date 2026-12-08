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
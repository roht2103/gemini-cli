#!/usr/bin/env python3
"""
Gemini CLI - A developer assistant powered by Google Gemini API
Usage: python gemini_cli.py [--model MODEL] [--mode MODE]
"""

import os
import sys
import json
import argparse
import re
import subprocess
import tempfile
from pathlib import Path
from typing import Optional

try:
    import google.generativeai as genai
    from google.generativeai.types import HarmCategory, HarmBlockThreshold
except ImportError:
    print("❌ google-generativeai not found. Install it with:")
    print("   pip install google-generativeai")
    sys.exit(1)

try:
    from rich.console import Console
    from rich.markdown import Markdown
    from rich.panel import Panel
    from rich.prompt import Prompt
    from rich.syntax import Syntax
    from rich.table import Table
    from rich.text import Text
    from rich import print as rprint
    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False

try:
    import readline  # For arrow keys / history in input
except ImportError:
    pass


# ─── Constants ────────────────────────────────────────────────────────────────

DEFAULT_MODEL = "gemini-2.0-flash"
HISTORY_FILE = Path.home() / ".gemini_cli_history.json"
CONFIG_FILE = Path.home() / ".gemini_cli_config.json"
MAX_HISTORY = 50

SYSTEM_PROMPT = """You are an expert developer assistant embedded in a terminal CLI.
You help with:
- Writing, reviewing, and debugging code (all languages)
- Explaining errors, stack traces, and logs
- Architecture decisions and design patterns
- Shell commands, scripting, and DevOps tasks
- Reading and explaining code files
- Security reviews and best practices

Guidelines:
- Be concise but thorough. Developers value precision.
- Always wrap code in proper markdown code blocks with language tags.
- When suggesting shell commands, explain what they do.
- If given a file or code snippet, analyze it carefully before responding.
- Prefer idiomatic, production-quality code.
- Flag potential bugs, security issues, or performance problems proactively.
"""

MODES = {
    "dev":     "General developer assistant (default)",
    "review":  "Code review mode — analyze for bugs, style, security",
    "explain": "Explain mode — break down code or error in plain English",
    "refactor":"Refactor mode — improve existing code",
    "shell":   "Shell/DevOps mode — CLI commands, scripts, infra",
    "debug":   "Debug mode — root-cause analysis for errors & logs",
}

MODE_PROMPTS = {
    "review":   "Focus on code review. Identify bugs, security issues, performance problems, and style violations. Be specific with line references.",
    "explain":  "Explain this clearly and simply, as if to a developer unfamiliar with this concept. Use analogies where helpful.",
    "refactor": "Refactor this code for clarity, performance, and maintainability. Show the improved version and explain each change.",
    "shell":    "Provide shell commands and scripts. Always explain what each command does. Note any destructive or irreversible operations.",
    "debug":    "Perform root-cause analysis. Identify the exact cause, explain why it happens, and provide a concrete fix.",
}


# ─── Helpers ──────────────────────────────────────────────────────────────────

console = Console() if RICH_AVAILABLE else None


def cprint(text, style=""):
    if RICH_AVAILABLE:
        console.print(text, style=style)
    else:
        print(text)


def print_banner():
    if RICH_AVAILABLE:
        banner = Text()
        banner.append("  ◆ ", style="bold bright_blue")
        banner.append("Gemini", style="bold bright_cyan")
        banner.append(" CLI", style="bold white")
        banner.append("  —  Developer Assistant", style="dim white")
        console.print(Panel(banner, border_style="bright_blue", padding=(0, 2)))
        console.print(
            "  [dim]Type [bold]/help[/bold] for commands · [bold]/quit[/bold] to exit · [bold]/mode[/bold] to switch mode[/dim]\n"
        )
    else:
        print("=" * 50)
        print("  ◆ Gemini CLI — Developer Assistant")
        print("=" * 50)
        print("  Type /help, /quit, or /mode\n")


def print_help():
    if RICH_AVAILABLE:
        table = Table(title="Commands", border_style="bright_blue", show_header=True)
        table.add_column("Command", style="bold cyan", width=20)
        table.add_column("Description", style="white")
        cmds = [
            ("/help",           "Show this help"),
            ("/quit or /exit",  "Exit the CLI"),
            ("/clear",          "Clear conversation history"),
            ("/mode [name]",    "Switch assistant mode (dev/review/explain/refactor/shell/debug)"),
            ("/file <path>",    "Load a file and ask about it"),
            ("/run <cmd>",      "Run a shell command and send output to Gemini"),
            ("/history",        "Show conversation history summary"),
            ("/save [file]",    "Save current conversation to a JSON file"),
            ("/models",         "List available Gemini models"),
            ("/copy",           "Copy last response to clipboard"),
            ("",                ""),
            ("Multiline input", "End with a blank line, or use /file to load code"),
        ]
        for cmd, desc in cmds:
            table.add_row(cmd, desc)
        console.print(table)
        console.print("\n  [bold]Modes:[/bold]")
        for name, desc in MODES.items():
            console.print(f"    [cyan]{name:<12}[/cyan] {desc}")
        console.print()
    else:
        print("\nCommands: /help /quit /clear /mode /file /run /history /save /models\n")
        for name, desc in MODES.items():
            print(f"  {name:<12} {desc}")
        print()


def load_config() -> dict:
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text())
        except Exception:
            pass
    return {}


def save_config(config: dict):
    CONFIG_FILE.write_text(json.dumps(config, indent=2))


def load_history() -> list:
    if HISTORY_FILE.exists():
        try:
            return json.loads(HISTORY_FILE.read_text())
        except Exception:
            pass
    return []


def save_history(history: list):
    HISTORY_FILE.write_text(json.dumps(history[-MAX_HISTORY:], indent=2))


def render_response(text: str):
    """Render the model response with syntax highlighting via Rich."""
    if not RICH_AVAILABLE:
        print(f"\n{text}\n")
        return
    console.print()
    console.print(Markdown(text))
    console.print()


def extract_code_blocks(text: str) -> list[tuple[str, str]]:
    """Return list of (language, code) tuples from markdown code blocks."""
    pattern = r"```(\w+)?\n(.*?)```"
    return [(m.group(1) or "text", m.group(2)) for m in re.finditer(pattern, text, re.DOTALL)]


def copy_to_clipboard(text: str) -> bool:
    """Attempt to copy text to clipboard using platform tools."""
    for cmd in [["pbcopy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"], ["clip"]]:
        try:
            proc = subprocess.run(cmd, input=text.encode(), capture_output=True)
            if proc.returncode == 0:
                return True
        except FileNotFoundError:
            continue
    return False


def run_shell_command(cmd: str) -> tuple[str, int]:
    """Run a shell command and return (output, returncode)."""
    result = subprocess.run(
        cmd, shell=True, capture_output=True, text=True, timeout=30
    )
    output = result.stdout + result.stderr
    return output.strip(), result.returncode


def read_file(path: str) -> Optional[str]:
    """Read a file and return its contents, or None on error."""
    try:
        p = Path(path).expanduser()
        if not p.exists():
            return None
        return p.read_text(errors="replace")
    except Exception as e:
        return None


# ─── Core CLI ─────────────────────────────────────────────────────────────────

class GeminiCLI:
    def __init__(self, model_name: str = DEFAULT_MODEL, mode: str = "dev"):
        self.model_name = model_name
        self.mode = mode
        self.conversation_history: list[dict] = []
        self.last_response: str = ""
        self._setup_model()

    def _setup_model(self):
        api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if not api_key:
            cprint("❌ No API key found. Set GEMINI_API_KEY or GOOGLE_API_KEY.", "bold red")
            cprint("   export GEMINI_API_KEY=your_key_here", "yellow")
            sys.exit(1)

        genai.configure(api_key=api_key)

        system = SYSTEM_PROMPT
        if self.mode in MODE_PROMPTS:
            system += f"\n\nCurrent mode: {self.mode.upper()}\n{MODE_PROMPTS[self.mode]}"

        self.model = genai.GenerativeModel(
            model_name=self.model_name,
            system_instruction=system,
            generation_config=genai.GenerationConfig(
                temperature=0.4,
                top_p=0.95,
                max_output_tokens=8192,
            ),
            safety_settings={
                HarmCategory.HARM_CATEGORY_HATE_SPEECH: HarmBlockThreshold.BLOCK_NONE,
                HarmCategory.HARM_CATEGORY_HARASSMENT: HarmBlockThreshold.BLOCK_NONE,
                HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT: HarmBlockThreshold.BLOCK_NONE,
                HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT: HarmBlockThreshold.BLOCK_NONE,
            },
        )
        self.chat = self.model.start_chat(history=[])

    def send(self, user_input: str) -> str:
        """Send a message and return the response text."""
        try:
            response = self.chat.send_message(user_input)
            text = response.text
            self.last_response = text
            self.conversation_history.append({"role": "user", "content": user_input})
            self.conversation_history.append({"role": "assistant", "content": text})
            return text
        except Exception as e:
            return f"❌ API error: {e}"

    def handle_command(self, raw: str) -> bool:
        """
        Handle slash-commands. Returns True to continue, False to exit.
        """
        parts = raw.strip().split(None, 2)
        cmd = parts[0].lower()

        if cmd in ("/quit", "/exit", "/q"):
            save_history(self.conversation_history)
            cprint("\n👋 Goodbye!\n", "bold bright_blue")
            return False

        elif cmd == "/help":
            print_help()

        elif cmd == "/clear":
            self.conversation_history = []
            self.chat = self.model.start_chat(history=[])
            cprint("✅ Conversation cleared.\n", "green")

        elif cmd == "/mode":
            if len(parts) < 2:
                cprint(f"  Current mode: [bold]{self.mode}[/bold]" if RICH_AVAILABLE else f"  Mode: {self.mode}", "cyan")
                cprint("  Available: " + ", ".join(MODES.keys()), "dim")
            else:
                new_mode = parts[1].lower()
                if new_mode in MODES:
                    self.mode = new_mode
                    self._setup_model()
                    cprint(f"✅ Switched to [bold]{new_mode}[/bold] mode.\n" if RICH_AVAILABLE else f"✅ Mode: {new_mode}", "green")
                else:
                    cprint(f"❌ Unknown mode '{new_mode}'. Choose: {', '.join(MODES)}", "red")

        elif cmd == "/file":
            if len(parts) < 2:
                cprint("Usage: /file <path> [optional question]", "yellow")
            else:
                path = parts[1]
                question = parts[2] if len(parts) > 2 else "Please review and explain this file."
                content = read_file(path)
                if content is None:
                    cprint(f"❌ Cannot read file: {path}", "red")
                else:
                    ext = Path(path).suffix.lstrip(".")
                    prompt = f"File: `{path}`\n\n```{ext}\n{content}\n```\n\n{question}"
                    cprint(f"📄 Sending {path} to Gemini…\n", "dim")
                    render_response(self.send(prompt))

        elif cmd == "/run":
            if len(parts) < 2:
                cprint("Usage: /run <shell command>", "yellow")
            else:
                shell_cmd = raw[len("/run"):].strip()
                cprint(f"$ {shell_cmd}", "dim yellow")
                output, code = run_shell_command(shell_cmd)
                if output:
                    cprint(output[:3000], "dim")  # Truncate huge output
                prompt = (
                    f"I ran this command:\n```sh\n{shell_cmd}\n```\n\n"
                    f"Exit code: {code}\nOutput:\n```\n{output[:3000]}\n```\n\n"
                    "Explain the output and suggest anything relevant."
                )
                render_response(self.send(prompt))

        elif cmd == "/history":
            turns = len(self.conversation_history) // 2
            cprint(f"  📜 {turns} conversation turn(s) in memory.\n", "dim")

        elif cmd == "/save":
            out_path = parts[1] if len(parts) > 1 else "gemini_conversation.json"
            Path(out_path).write_text(json.dumps(self.conversation_history, indent=2))
            cprint(f"✅ Saved to {out_path}\n", "green")

        elif cmd == "/models":
            try:
                cprint("\n  Available Gemini models:\n", "bold")
                for m in genai.list_models():
                    if "generateContent" in m.supported_generation_methods:
                        cprint(f"    • {m.name}", "cyan")
                cprint()
            except Exception as e:
                cprint(f"❌ Could not list models: {e}", "red")

        elif cmd == "/copy":
            if self.last_response:
                if copy_to_clipboard(self.last_response):
                    cprint("✅ Copied to clipboard.\n", "green")
                else:
                    cprint("❌ Clipboard not available (install xclip/pbcopy/xsel).\n", "red")
            else:
                cprint("  Nothing to copy yet.\n", "dim")

        else:
            cprint(f"❌ Unknown command: {cmd}. Type /help for commands.", "red")

        return True

    def get_input(self, prompt_str: str) -> str:
        """Get potentially multi-line input from the user."""
        if RICH_AVAILABLE:
            console.print(prompt_str, end="")
            lines = []
            while True:
                try:
                    line = input()
                    if line == "" and lines:
                        # Blank line ends multi-line input only after some content
                        break
                    lines.append(line)
                except EOFError:
                    break
            return "\n".join(lines)
        else:
            return input(prompt_str)

    def run(self):
        print_banner()
        mode_label = f"[{self.mode}]" if self.mode != "dev" else ""
        cprint(f"  Model: {self.model_name}  {mode_label}\n", "dim")

        while True:
            try:
                if RICH_AVAILABLE:
                    console.print("[bold bright_blue]╭─[/bold bright_blue] [bold white]You[/bold white]")
                    console.print("[bold bright_blue]╰─>[/bold bright_blue] ", end="")
                    user_input = input().strip()
                else:
                    user_input = input("You> ").strip()

                if not user_input:
                    continue

                # Slash commands
                if user_input.startswith("/"):
                    should_continue = self.handle_command(user_input)
                    if not should_continue:
                        break
                    continue

                # Regular message
                if RICH_AVAILABLE:
                    with console.status("[dim]Thinking…[/dim]", spinner="dots"):
                        response = self.send(user_input)
                else:
                    print("Thinking…")
                    response = self.send(user_input)

                if RICH_AVAILABLE:
                    console.print("\n[bold bright_cyan]◆ Gemini[/bold bright_cyan]")
                render_response(response)

            except KeyboardInterrupt:
                cprint("\n\n  (Ctrl-C) Type /quit to exit.\n", "dim")
            except EOFError:
                save_history(self.conversation_history)
                cprint("\n👋 Goodbye!\n", "bold bright_blue")
                break


# ─── Entry Point ──────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Gemini CLI — Developer Assistant",
        formatter_class=argparse.RawTextHelpFormatter,
    )
    parser.add_argument(
        "--model", "-m",
        default=DEFAULT_MODEL,
        help=f"Gemini model to use (default: {DEFAULT_MODEL})",
    )
    parser.add_argument(
        "--mode",
        default="dev",
        choices=list(MODES.keys()),
        help="Assistant mode:\n" + "\n".join(f"  {k}: {v}" for k, v in MODES.items()),
    )
    parser.add_argument(
        "--prompt", "-p",
        help="Run a single prompt and exit (non-interactive)",
    )
    parser.add_argument(
        "--file", "-f",
        help="Load a file and send with --prompt (non-interactive)",
    )
    args = parser.parse_args()

    cli = GeminiCLI(model_name=args.model, mode=args.mode)

    # Non-interactive single-shot mode
    if args.prompt or args.file:
        prompt = args.prompt or "Explain this file."
        if args.file:
            content = read_file(args.file)
            if content is None:
                print(f"Error: cannot read {args.file}", file=sys.stderr)
                sys.exit(1)
            ext = Path(args.file).suffix.lstrip(".")
            prompt = f"File: `{args.file}`\n\n```{ext}\n{content}\n```\n\n{prompt}"
        response = cli.send(prompt)
        if RICH_AVAILABLE:
            Console().print(Markdown(response))
        else:
            print(response)
        return

    cli.run()


if __name__ == "__main__":
    main()

# Gemini CLI — Developer Assistant

A powerful terminal-based AI assistant for developers, powered by the Google Gemini API.

---

## ⚡ Quick Start

### 1. Install dependencies

```bash
pip install google-generativeai rich
```

### 2. Set your API key

```bash
export GEMINI_API_KEY=your_key_here
# Or: export GOOGLE_API_KEY=your_key_here
```

Get a free key at https://aistudio.google.com/app/apikey

### 3. Run

```bash
python gemini_cli.py
```

---

## 🛠️ Features

| Feature | Description |
|---|---|
| **6 Developer Modes** | dev · review · explain · refactor · shell · debug |
| **File Analysis** | Send any source file directly to Gemini |
| **Shell Integration** | Run a command and pipe output to Gemini |
| **Rich Terminal UI** | Syntax highlighting, markdown rendering |
| **Conversation Memory** | Multi-turn chat with full context |
| **Clipboard Copy** | Copy last response with `/copy` |
| **Save Sessions** | Export conversation as JSON |
| **Non-interactive mode** | Pipe into scripts with `--prompt` |

---

## 💬 Commands

```
/help               Show all commands
/quit               Exit
/clear              Reset conversation
/mode [name]        Switch mode (dev/review/explain/refactor/shell/debug)
/file <path>        Load a file and analyze it
/run <cmd>          Run shell command + send output to Gemini
/history            Show conversation summary
/save [file]        Save conversation to JSON
/models             List available Gemini models
/copy               Copy last response to clipboard
```

---

## 🚀 Usage Examples

### Interactive mode (default)
```bash
python gemini_cli.py
```

### Switch model
```bash
python gemini_cli.py --model gemini-2.0-pro
```

### Start in code review mode
```bash
python gemini_cli.py --mode review
```

### Analyze a file (non-interactive)
```bash
python gemini_cli.py --file app.py --prompt "Find bugs and security issues"
```

### Pipe a single question
```bash
python gemini_cli.py --prompt "Write a Dockerfile for a FastAPI app"
```

### Review a file interactively
```
You> /file src/auth.py What security issues does this have?
```

### Run a command and get explanation
```
You> /run git log --oneline -10
```

---

## 🎛️ Modes

| Mode | Best for |
|---|---|
| `dev` | General coding questions, snippets, how-tos |
| `review` | Code review — bugs, style, security |
| `explain` | Plain-English breakdown of code or errors |
| `refactor` | Improve existing code quality |
| `shell` | CLI commands, scripts, DevOps tasks |
| `debug` | Root-cause analysis of errors and logs |

---

## 📦 Requirements

```
google-generativeai>=0.8.0
rich>=13.0.0          # Optional but recommended (pretty output)
```

---

## 🔑 Environment Variables

| Variable | Description |
|---|---|
| `GEMINI_API_KEY` | Your Google Gemini API key (preferred) |
| `GOOGLE_API_KEY` | Alternative API key variable |

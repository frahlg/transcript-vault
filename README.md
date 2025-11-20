# Limitless Transcript Extractor

A simple, robust tool to download your **Limitless Pendant** transcripts and organize them into consolidated "Daily", "Weekly", and "Monthly" markdown files.

**The Goal:** Create a clean, raw data archive that is perfect for "drag and drop" into LLMs (ChatGPT, Claude, Gemini) for deep analysis, journaling, or weekly reviews.

## ✨ Features

- **🤖 LLM-Ready Rollups**: Automatically consolidates transcripts into single daily, weekly, and monthly Markdown files.
- **⚡️ Incremental Fetching**: Smartly skips days you've already downloaded to save time and bandwidth.
- **🔒 Privacy First**: Runs locally on your machine. Your data stays yours.
- **🛡️ Robust**: Handles API rate limiting, pagination, and network errors gracefully.
- **📦 Modern Stack**: Built with Python and `uv` for fast, reliable dependency management.

## 🚀 Quick Start

### 1. Prerequisites

You need [uv](https://github.com/astral-sh/uv) installed (it's a super fast Python package manager).

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 2. Installation

Clone the repo and sync dependencies:

```bash
git clone https://github.com/yourusername/limitless-api.git
cd limitless-api
uv sync
```

### 3. Configuration

Get your API key from [Limitless Developers](https://www.limitless.ai/developers).

Create a `.env` file in the project root:

```bash
# Create .env file
echo "LIMITLESS_API_KEY=your-api-key-here" > .env
```

### 4. Usage

**Fetch the last 30 days (efficiently):**

```bash
uv run fetch_transcripts.py --days 30 --missing-only
```

This command will:
1.  Check for missing days in your archive.
2.  Download only the missing transcripts.
3.  **Regenerate** all Daily, Weekly, and Monthly rollups to ensure they are up-to-date.

## 📖 Command Reference

| Command | Description |
| :--- | :--- |
| `uv run fetch_transcripts.py --today` | Fetch transcripts for today only. |
| `uv run fetch_transcripts.py --yesterday` | Fetch transcripts for yesterday only. |
| `uv run fetch_transcripts.py --days 7` | Fetch the last 7 days. |
| `uv run fetch_transcripts.py --days 30 --missing-only` | **Recommended:** Fetch last 30 days, skipping existing ones. |
| `uv run fetch_transcripts.py --start YYYY-MM-DD --end YYYY-MM-DD` | Fetch a specific date range. |

**Options:**
- `--tz "America/New_York"`: Set your timezone (Default: UTC).
- `--quiet`: Suppress verbose output.
- `--include-contents`: Include the raw `contents[]` array from the API (usually not needed).

## 📂 Output Structure

Your data is organized for easy browsing and LLM consumption:

```text
limitless/
├── raw/
│   ├── daily/                 # 🟢 DRAG THESE INTO LLMs
│   │   ├── 2025-10-12.md      # All transcripts for Oct 12
│   │   └── ...
│   ├── weekly/                # 🟢 DRAG THESE INTO LLMs
│   │   ├── 2025-W41.md        # All transcripts for Week 41
│   │   └── ...
│   ├── monthly/               # 🟢 DRAG THESE INTO LLMs
│   │   ├── 2025-10.md         # All transcripts for October
│   │   └── ...
│   └── YYYY-MM-DD/            # Individual raw files (backup/granular)
│       ├── HH-MM-SS_id.md
│       └── HH-MM-SS_id.json
```

## 🤖 Automation

You can automate this to run every night.

### macOS (Cron)

Run `crontab -e` and add:

```bash
# Run every night at 10 PM
0 22 * * * cd /path/to/limitless-api && /path/to/uv run fetch_transcripts.py --today >> logs/daily.log 2>&1
```

## 📄 License

MIT License. See [LICENSE](LICENSE) for details.

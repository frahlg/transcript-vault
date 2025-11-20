#!/usr/bin/env python3
"""
Limitless Transcript Fetcher

Fetches lifelogs from the Limitless API with proper pagination, rate limiting,
and error handling. Stores both markdown and JSON versions organized by date.
"""

import os
import json
import time
import argparse
import pathlib
from datetime import datetime, timedelta
from typing import Optional, Tuple, Dict, Any, List
import sys
from collections import defaultdict

try:
    import requests
    from dateutil import tz
    from dotenv import load_dotenv
    
    # Load environment variables
    load_dotenv()
except ImportError:
    print("Missing required packages. Install with:")
    print("  uv add requests python-dateutil python-dotenv")
    sys.exit(1)

# Configuration
API_BASE = "https://api.limitless.ai"
API_KEY = os.environ.get("LIMITLESS_API_KEY")
DEFAULT_TZ = "UTC"
MAX_RETRIES = 3
RATE_LIMIT_SLEEP = 0.3  # Be polite to the API


class LimitlessAPIError(Exception):
    """Custom exception for Limitless API errors"""
    pass


def ensure_api_key() -> str:
    """Ensure API key is available, exit if not"""
    if not API_KEY:
        raise SystemExit(
            "Error: LIMITLESS_API_KEY not found in environment.\n"
            "Set it with: export LIMITLESS_API_KEY='your-key-here'"
        )
    return API_KEY


def parse_date(date_string: str) -> datetime:
    """Parse date string in various formats"""
    try:
        # Try ISO format first
        return datetime.fromisoformat(date_string)
    except ValueError:
        try:
            # Try YYYY-MM-DD
            return datetime.strptime(date_string, "%Y-%m-%d")
        except ValueError:
            raise ValueError(
                f"Invalid date format: {date_string}. "
                "Use YYYY-MM-DD or ISO format."
            )


def get_output_paths(
    base_dir: str, 
    dt: datetime, 
    lifelog_id: str
) -> Tuple[pathlib.Path, pathlib.Path]:
    """Generate output paths for markdown and JSON files"""
    day = dt.strftime("%Y-%m-%d")
    day_dir = pathlib.Path(base_dir) / "raw" / day
    day_dir.mkdir(parents=True, exist_ok=True)
    
    timestamp = dt.strftime("%H-%M-%S")
    base_name = f"{timestamp}_{lifelog_id}"
    
    return (
        day_dir / f"{base_name}.md",
        day_dir / f"{base_name}.json"
    )


def create_markdown_with_frontmatter(log: Dict[str, Any]) -> str:
    """Create markdown content with YAML frontmatter"""
    frontmatter = [
        "---",
        f"id: {log.get('id', '')}",
        f"title: {log.get('title', 'Untitled')}",
        f"start_time: {log.get('startTime', '')}",
        f"end_time: {log.get('endTime', '')}",
        f"is_starred: {log.get('isStarred', False)}",
        f"updated_at: {log.get('updatedAt', '')}",
        "source: limitless-api",
        "---",
        ""
    ]
    
    markdown_content = log.get("markdown", "")
    if not markdown_content:
        markdown_content = "*No transcript available*"
    
    return "\n".join(frontmatter) + "\n" + markdown_content


def fetch_lifelogs_page(
    headers: Dict[str, str],
    params: Dict[str, str],
    retry_count: int = 0
) -> Optional[Dict[str, Any]]:
    """Fetch a single page of lifelogs with retry logic"""
    try:
        response = requests.get(
            f"{API_BASE}/v1/lifelogs",
            headers=headers,
            params=params,
            timeout=30
        )
        
        # Handle rate limiting
        if response.status_code == 429:
            retry_after = int(response.headers.get("Retry-After", "60"))
            print(f"⏳ Rate limited. Waiting {retry_after + 1} seconds...")
            time.sleep(retry_after + 1)
            return fetch_lifelogs_page(headers, params, retry_count)
        
        # Handle other errors
        if response.status_code != 200:
            error_msg = f"API error {response.status_code}: {response.text}"
            if retry_count < MAX_RETRIES:
                print(f"⚠️  {error_msg}. Retrying ({retry_count + 1}/{MAX_RETRIES})...")
                time.sleep(2 ** retry_count)  # Exponential backoff
                return fetch_lifelogs_page(headers, params, retry_count + 1)
            else:
                raise LimitlessAPIError(error_msg)
        
        return response.json()
    
    except requests.exceptions.RequestException as e:
        if retry_count < MAX_RETRIES:
            print(f"⚠️  Network error: {e}. Retrying ({retry_count + 1}/{MAX_RETRIES})...")
            time.sleep(2 ** retry_count)
            return fetch_lifelogs_page(headers, params, retry_count)
        else:
            raise LimitlessAPIError(f"Network error after {MAX_RETRIES} retries: {e}")


def fetch_date_range(
    start_dt: datetime,
    end_dt: datetime,
    output_dir: str,
    timezone_name: str = DEFAULT_TZ,
    include_contents: bool = False,
    verbose: bool = True
) -> int:
    """Fetch all lifelogs for a date range"""
    
    headers = {"X-API-Key": ensure_api_key()}
    
    params = {
        "start": start_dt.strftime("%Y-%m-%d %H:%M:%S"),
        "end": end_dt.strftime("%Y-%m-%d %H:%M:%S"),
        "timezone": timezone_name,
        "includeMarkdown": "true",
        "includeHeadings": "true",
        "includeContents": "true" if include_contents else "false",
        "limit": "10",  # Max according to API docs
        "direction": "asc"
    }
    
    cursor = None
    total_fetched = 0
    target_tz = tz.gettz(timezone_name)
    
    if verbose:
        print(f"📡 Fetching lifelogs from {start_dt.date()} to {end_dt.date()}...")
        print(f"   Timezone: {timezone_name}")
        print(f"   Output: {output_dir}/raw/")
        print()
    
    while True:
        # Add cursor if we have one
        current_params = params.copy()
        if cursor:
            current_params["cursor"] = cursor
        
        # Fetch page
        data = fetch_lifelogs_page(headers, current_params)
        if not data:
            break
        
        # Extract lifelogs
        lifelogs = data.get("data", {}).get("lifelogs", [])
        meta = data.get("meta", {})
        
        # Handle different meta structures
        if isinstance(meta, dict):
            lifelogs_meta = meta.get("lifelogs", {})
            next_cursor = lifelogs_meta.get("nextCursor") if isinstance(lifelogs_meta, dict) else None
        else:
            next_cursor = None
        
        # Process each lifelog
        for log in lifelogs:
            log_id = log.get("id")
            start_time = log.get("startTime")
            
            if not log_id or not start_time:
                continue
            
            # Parse timestamp and convert to target timezone
            dt = datetime.fromisoformat(
                start_time.replace("Z", "+00:00")
            ).astimezone(target_tz)
            
            # Get output paths
            md_path, json_path = get_output_paths(output_dir, dt, log_id)
            
            # Write markdown file
            markdown_content = create_markdown_with_frontmatter(log)
            with open(md_path, "w", encoding="utf-8") as f:
                f.write(markdown_content)
            
            # Write JSON file
            with open(json_path, "w", encoding="utf-8") as f:
                json.dump(log, f, ensure_ascii=False, indent=2)
            
            total_fetched += 1
            
            if verbose:
                title = log.get("title", "Untitled")
                time_str = dt.strftime("%Y-%m-%d %H:%M")
                print(f"✓ {time_str} - {title[:60]}")
        
        # Check if we're done
        if not next_cursor:
            break
        
        cursor = next_cursor
        time.sleep(RATE_LIMIT_SLEEP)  # Be polite
    
    return total_fetched


def generate_rollups(base_dir: str, start_dt: datetime, end_dt: datetime):
    """Generate daily and weekly consolidated markdown files"""
    raw_dir = pathlib.Path(base_dir) / "raw"
    
    # Iterate through all days in the range
    current = start_dt
    while current <= end_dt:
        day_str = current.strftime("%Y-%m-%d")
        day_dir = raw_dir / day_str
        
        if day_dir.exists():
            # Daily Rollup
            create_daily_rollup(day_dir, raw_dir)
            
            # Weekly Rollup (check if we should update the week)
            # We update the week file for every day we process to ensure it's current
            create_weekly_rollup(current, raw_dir)
            
            # Monthly Rollup
            create_monthly_rollup(current, raw_dir)
            
        current += timedelta(days=1)


def create_daily_rollup(day_dir: pathlib.Path, raw_root: pathlib.Path):
    """Combine all transcripts for a day into one file"""
    md_files = sorted(day_dir.glob("*.md"))
    if not md_files:
        return

    daily_rollup_dir = raw_root / "daily"
    daily_rollup_dir.mkdir(exist_ok=True)
    
    output_file = daily_rollup_dir / f"{day_dir.name}.md"
    
    content = [f"# Daily Transcripts - {day_dir.name}\n"]
    
    for md_file in md_files:
        with open(md_file, "r", encoding="utf-8") as f:
            file_content = f.read()
            
        # Extract title and time from frontmatter or filename
        # We'll just append the whole file content with a separator
        content.append(f"\n\n## Transcript: {md_file.stem}\n")
        content.append(file_content)
        content.append("\n---\n")
        
    with open(output_file, "w", encoding="utf-8") as f:
        f.write("".join(content))
    print(f"  📄 Created daily rollup: {output_file}")


def create_weekly_rollup(date: datetime, raw_root: pathlib.Path):
    """Combine all transcripts for a week into one file"""
    # Calculate ISO week
    year, week, _ = date.isocalendar()
    week_str = f"{year}-W{week:02d}"
    
    weekly_rollup_dir = raw_root / "weekly"
    weekly_rollup_dir.mkdir(exist_ok=True)
    
    output_file = weekly_rollup_dir / f"{week_str}.md"
    
    # Find all days in this week
    start_of_week = date - timedelta(days=date.weekday())
    content = [f"# Weekly Transcripts - {week_str}\n"]
    
    for i in range(7):
        day = start_of_week + timedelta(days=i)
        day_str = day.strftime("%Y-%m-%d")
        day_rollup = raw_root / "daily" / f"{day_str}.md"
        
        if day_rollup.exists():
            with open(day_rollup, "r", encoding="utf-8") as f:
                day_content = f.read()
                # Adjust headers to be sub-headers? No, keep simple.
                content.append(f"\n\n# 📅 {day_str}\n")
                # Remove the first line of daily rollup (Title) to avoid redundancy if needed
                # But simple concatenation is fine.
                content.append(day_content)
    
    with open(output_file, "w", encoding="utf-8") as f:
        f.write("".join(content))
    # Only print once per week to avoid spam? 
    # We'll just print it, it's fine.
    # print(f"  📚 Updated weekly rollup: {output_file}")


def create_monthly_rollup(date: datetime, raw_root: pathlib.Path):
    """Combine all transcripts for a month into one file"""
    month_str = date.strftime("%Y-%m")
    
    monthly_rollup_dir = raw_root / "monthly"
    monthly_rollup_dir.mkdir(exist_ok=True)
    
    output_file = monthly_rollup_dir / f"{month_str}.md"
    
    # Find all days in this month
    # Start from day 1
    start_of_month = date.replace(day=1)
    # Simple way to find end of month: go to first of next month and subtract 1 day
    if date.month == 12:
        next_month = date.replace(year=date.year + 1, month=1, day=1)
    else:
        next_month = date.replace(month=date.month + 1, day=1)
    
    end_of_month = next_month - timedelta(days=1)
    days_in_month = (end_of_month - start_of_month).days + 1
    
    content = [f"# Monthly Transcripts - {month_str}\n"]
    
    for i in range(days_in_month):
        day = start_of_month + timedelta(days=i)
        day_str = day.strftime("%Y-%m-%d")
        day_rollup = raw_root / "daily" / f"{day_str}.md"
        
        if day_rollup.exists():
            with open(day_rollup, "r", encoding="utf-8") as f:
                day_content = f.read()
                content.append(f"\n\n# 📅 {day_str}\n")
                content.append(day_content)
    
    with open(output_file, "w", encoding="utf-8") as f:
        f.write("".join(content))


def main():
    parser = argparse.ArgumentParser(
        description="Fetch Limitless lifelogs for a date range",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Fetch last 7 days
  python fetch_transcripts.py --days 7

  # Fetch specific date range
  python fetch_transcripts.py --start 2025-10-05 --end 2025-10-12

  # Fetch today only
  python fetch_transcripts.py --today

  # Fetch yesterday
  python fetch_transcripts.py --yesterday
        """
    )
    
    # Date options (mutually exclusive groups)
    date_group = parser.add_mutually_exclusive_group(required=True)
    date_group.add_argument(
        "--start",
        help="Start date (YYYY-MM-DD or ISO format)"
    )
    date_group.add_argument(
        "--days",
        type=int,
        help="Fetch last N days"
    )
    date_group.add_argument(
        "--today",
        action="store_true",
        help="Fetch today only"
    )
    date_group.add_argument(
        "--yesterday",
        action="store_true",
        help="Fetch yesterday only"
    )
    
    parser.add_argument(
        "--end",
        help="End date (YYYY-MM-DD or ISO format). Required with --start"
    )
    parser.add_argument(
        "--out",
        default="./limitless",
        help="Output directory (default: ./limitless)"
    )
    parser.add_argument(
        "--tz",
        default=DEFAULT_TZ,
        help=f"IANA timezone (default: {DEFAULT_TZ})"
    )
    parser.add_argument(
        "--include-contents",
        action="store_true",
        help="Include detailed contents[] array"
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="Suppress verbose output"
    )
    parser.add_argument(
        "--missing-only",
        action="store_true",
        help="Only fetch days that don't have a daily rollup"
    )
    
    args = parser.parse_args()
    
    # Validate arguments
    if args.start and not args.end:
        parser.error("--end is required when using --start")
    
    # Calculate date range
    now = datetime.now()
    
    if args.today:
        start_dt = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end_dt = start_dt + timedelta(days=1)
    elif args.yesterday:
        start_dt = (now - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        end_dt = start_dt + timedelta(days=1)
    elif args.days:
        end_dt = now
        start_dt = now - timedelta(days=args.days)
    else:  # args.start and args.end
        start_dt = parse_date(args.start)
        end_dt = parse_date(args.end)
    
    # Fetch transcripts
    try:
        total_count = 0
        
        if args.missing_only:
            # Iterate day by day
            current = start_dt
            while current < end_dt:
                day_str = current.strftime("%Y-%m-%d")
                daily_rollup = pathlib.Path(args.out) / "raw" / "daily" / f"{day_str}.md"
                
                next_day = current + timedelta(days=1)
                
                if daily_rollup.exists():
                    if not args.quiet:
                        print(f"⏭️  Skipping {day_str} (Daily rollup exists)")
                else:
                    # Fetch this single day
                    # Note: fetch_date_range handles the end date as exclusive for the query if we want full days,
                    # but let's be careful. fetch_date_range takes start and end.
                    # To fetch one day: start=current, end=next_day
                    count = fetch_date_range(
                        current,
                        next_day,
                        args.out,
                        timezone_name=args.tz,
                        include_contents=args.include_contents,
                        verbose=not args.quiet
                    )
                    total_count += count
                
                current = next_day
                
        else:
            # Standard bulk fetch
            total_count = fetch_date_range(
                start_dt,
                end_dt,
                args.out,
                timezone_name=args.tz,
                include_contents=args.include_contents,
                verbose=not args.quiet
            )
        
        # Always generate rollups for the requested range
        # This ensures weekly/monthly files are updated even if we skipped some days
        if not args.quiet:
            print("🔄 Generating rollups...")
        generate_rollups(args.out, start_dt, end_dt)
        
        print()
        print(f"✅ Export complete: {total_count} new transcripts saved to {args.out}/raw/")
        
    except LimitlessAPIError as e:
        print(f"❌ API Error: {e}", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"❌ Unexpected error: {e}", file=sys.stderr)
        raise


if __name__ == "__main__":
    main()



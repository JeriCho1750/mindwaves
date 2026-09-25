#!/usr/bin/env python3
"""
Simple Python-based scheduler for MindWaves analytics tasks.
Replaces system cron to avoid permission issues in Docker.
"""

import os
import sys
import time
import subprocess
import logging
import json
from datetime import datetime, time as dt_time, timedelta
from pathlib import Path
import pytz

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mindwaves.settings')
import django

django.setup()

from main.models import TelegramReport

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('/app/logs/analytics_scheduler.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

STATE_FILE = Path('/app/logs/analytics_scheduler_state.json')
DEFAULT_STATE = {
    "last_daily_stats": None,
    "last_daily_report": None,
}


def load_state():
    try:
        if STATE_FILE.exists():
            with STATE_FILE.open('r', encoding='utf-8') as fh:
                data = json.load(fh)
                return {**DEFAULT_STATE, **data}
    except Exception as exc:
        logger.error("Failed to load scheduler state: %s", exc)
    return DEFAULT_STATE.copy()


def save_state(state):
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        with STATE_FILE.open('w', encoding='utf-8') as fh:
            json.dump(state, fh, indent=2, ensure_ascii=False)
    except Exception as exc:
        logger.error("Failed to save scheduler state: %s", exc)


def update_state(state, key, value):
    state[key] = value
    save_state(state)


def parse_state_date(value):
    if not value:
        return None
    try:
        return datetime.fromisoformat(value).date()
    except ValueError:
        return None


# Ensure we're in the Django project directory
os.chdir('/app')

# Set timezone for EEST (Eastern European Summer Time)
TIMEZONE = pytz.timezone('Europe/Kiev')

def run_django_command(command, description):
    """Run a Django management command and log the result."""
    try:
        logger.info(f"Starting: {description}")
        result = subprocess.run(
            ['python', 'manage.py'] + command.split(),
            capture_output=True,
            text=True,
            timeout=300  # 5 minute timeout
        )
        
        if result.returncode == 0:
            logger.info(f"Completed successfully: {description}")
            if result.stdout:
                logger.info(f"Output: {result.stdout.strip()}")
        else:
            logger.error(f"Failed: {description}")
            logger.error(f"Error: {result.stderr.strip()}")
            
    except subprocess.TimeoutExpired:
        logger.error(f"Timeout: {description}")
    except Exception as e:
        logger.error(f"Exception in {description}: {str(e)}")

def get_current_time():
    """Get current time in EEST timezone"""
    return datetime.now(TIMEZONE)

def should_run_daily_stats():
    """Check if it's time to run daily stats (8:55 AM EEST)."""
    now = get_current_time()
    target = dt_time(8, 55)
    return now.hour == target.hour and now.minute == target.minute

def should_run_daily_report():
    """Check if it's time to send daily report (9:00 AM EEST)."""
    now = get_current_time()
    target = dt_time(9, 0)
    return now.hour == target.hour and now.minute == target.minute

def should_run_weekly_cleanup():
    """Check if it's time for weekly cleanup (Sunday 2:00 AM EEST)."""
    now = get_current_time()
    return (now.weekday() == 6 and  # Sunday
            now.hour == 2 and now.minute == 0)

def should_run_telegram_test():
    """Check if it's time for Telegram test (Monday 8:00 AM EEST)."""
    now = get_current_time()
    return (now.weekday() == 0 and  # Monday
            now.hour == 8 and now.minute == 0)

def catch_up_reports(state):
    last_reported = parse_state_date(state.get("last_daily_report"))
    latest_db_report = None
    try:
        latest_db_report = TelegramReport.objects.filter(report_type='daily').order_by('-report_date').values_list('report_date', flat=True).first()
        logger.info(f"Latest DB report date: {latest_db_report}")
    except Exception as exc:
        logger.error("Failed to read TelegramReport: %s", exc)
    
    baseline = max(filter(None, [last_reported, latest_db_report]), default=None)
    yesterday = get_current_time().date() - timedelta(days=1)
    logger.info(f"Last reported: {last_reported}, Latest DB: {latest_db_report}, Baseline: {baseline}, Yesterday: {yesterday}")
    
    if baseline is None:
        target_date = yesterday
        logger.info("No baseline found, starting with yesterday")
    else:
        target_date = baseline + timedelta(days=1)
        logger.info(f"Starting catch-up from {target_date}")
    
    sent_count = 0
    while target_date <= yesterday:
        logger.info("Catch-up: sending report for %s", target_date)
        run_django_command(f"send_daily_analytics --date {target_date.isoformat()}", f"Daily analytics report (catch-up {target_date})")
        update_state(state, "last_daily_report", target_date.isoformat())
        target_date += timedelta(days=1)
        sent_count += 1
    
    if sent_count > 0:
        logger.info(f"Sent {sent_count} catch-up reports")
    else:
        logger.info("No catch-up reports needed")


def catch_up_stats(state):
    last_stats_date = parse_state_date(state.get("last_daily_stats"))
    if last_stats_date is None:
        last_stats_date = get_current_time().date() - timedelta(days=1)
    target_date = last_stats_date + timedelta(days=1)
    yesterday = get_current_time().date() - timedelta(days=1)
    while target_date <= yesterday:
        logger.info("Catch-up: updating stats for %s", target_date)
        run_django_command(f"update_daily_stats --date {target_date.isoformat()}", f"Daily statistics update (catch-up {target_date})")
        update_state(state, "last_daily_stats", target_date.isoformat())
        target_date += timedelta(days=1)


def main():
    """Main scheduler loop."""
    logger.info("=== MindWaves Analytics Scheduler Started ===")
    logger.info(f"Using timezone: {TIMEZONE}")
    state = load_state()
    catch_up_stats(state)
    catch_up_reports(state)

    # Track last execution to avoid duplicate runs
    last_daily_stats = state.get("last_daily_stats")
    last_daily_report = state.get("last_daily_report")
    last_weekly_cleanup = None
    last_telegram_test = None

    while True:
        try:
            now = get_current_time()
            current_minute = now.strftime("%Y-%m-%d %H:%M")

            # Log current time every 10 minutes for debugging
            if now.minute % 10 == 0 and now.second < 30:
                logger.info(f"Current time: {now.strftime('%Y-%m-%d %H:%M:%S %Z')}")

            # Daily statistics update (8:55 AM EEST)
            if should_run_daily_stats() and last_daily_stats != current_minute:
                run_django_command("update_daily_stats", "Daily statistics update")
                last_daily_stats = current_minute
                update_state(state, "last_daily_stats", now.date().isoformat())

            # Daily analytics report (9:00 AM EEST)
            if should_run_daily_report() and last_daily_report != current_minute:
                run_django_command("send_daily_analytics", "Daily analytics report")
                last_daily_report = current_minute
                update_state(state, "last_daily_report", now.date().isoformat())

            # Weekly cleanup (Sunday 2:00 AM EEST)
            if should_run_weekly_cleanup() and last_weekly_cleanup != current_minute:
                run_django_command("cleanup_analytics", "Weekly analytics cleanup")
                last_weekly_cleanup = current_minute

            # Telegram test (Monday 8:00 AM EEST)
            if should_run_telegram_test() and last_telegram_test != current_minute:
                run_django_command("telegram_analytics_bot --test", "Telegram bot test")
                last_telegram_test = current_minute

            # Sleep for 30 seconds before next check
            time.sleep(30)

        except KeyboardInterrupt:
            logger.info("Scheduler stopped by user")
            break
        except Exception as e:
            logger.error(f"Unexpected error in scheduler: {str(e)}")
            time.sleep(60)  # Wait longer on error

if __name__ == "__main__":
    main()

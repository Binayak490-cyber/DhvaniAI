#!/usr/bin/env python3
"""
credit_guard.py - Project DHVANI Credit Budget Guard (P3)
Enforces the team's shared Gnani credit pool (2 API keys x 5,000 = 10,000; Gnani confirmed
by email on 2026-10-13 that the team may use the collective pool) with strict thresholds:
- 85%: Warning threshold
- 95%: Hard stop error (preserves 5% survival buffer for demo/video re-runs)
Override the pool with env var DHVANI_TOTAL_BUDGET.
"""

import os
import sys
import csv
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Tuple, Dict, Any

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("CreditGuard")

TOTAL_BUDGET: float = float(os.environ.get("DHVANI_TOTAL_BUDGET", 10000))
WARN_THRESHOLD: float = 0.85
HARD_STOP_THRESHOLD: float = 0.95  # 5% emergency reserve

# The API does not report per-call cost, so spend is ESTIMATED from audio minutes.
# Measured 2026-11-13 on app.gnani.ai/voice/usage: STT ~0.4/min (Rs0.02 per 3 s clip), TTS ~2/min; rounded up.
# (env vars DHVANI_TTS_RATE / DHVANI_STT_RATE = credits per minute of audio).
TTS_CREDITS_PER_MIN: float = float(os.environ.get("DHVANI_TTS_RATE", 2.5))
STT_CREDITS_PER_MIN: float = float(os.environ.get("DHVANI_STT_RATE", 0.5))

REPO_ROOT = Path(__file__).resolve().parent.parent
CREDIT_LOG_PATH = REPO_ROOT / "credit" / "credit_log.csv"


class CreditBudgetExceededError(RuntimeError):
    """Raised when an API operation would exceed the 95% credit budget limit."""
    pass


def get_current_credit_spend(log_path: Optional[Path] = None) -> float:
    """Calculates total credits spent by parsing credit_log.csv."""
    path = log_path or CREDIT_LOG_PATH
    if not path.is_file():
        return 0.0

    total_spent = 0.0
    try:
        with open(path, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                try:
                    total_spent += float(row.get("credits_used", 0.0))
                except (ValueError, TypeError):
                    continue
    except Exception as e:
        logger.error(f"Failed to read credit log at {path}: {e}")
    return total_spent


def check_credit_allowance(
    credits_to_spend: float = 0.0,
    log_path: Optional[Path] = None
) -> Tuple[bool, Dict[str, Any]]:
    """
    Checks if spending credits_to_spend is permitted under the safety guard.
    Returns: (is_allowed: bool, details: dict)
    Raises: CreditBudgetExceededError if hard stop (95%) is breached.
    """
    path = log_path or CREDIT_LOG_PATH
    current_spend = get_current_credit_spend(path)
    projected_spend = current_spend + credits_to_spend
    spend_ratio = projected_spend / TOTAL_BUDGET
    remaining_credits = max(0.0, TOTAL_BUDGET - projected_spend)

    status = {
        "current_spend": current_spend,
        "projected_spend": projected_spend,
        "spend_percentage": round(spend_ratio * 100, 2),
        "remaining_credits": remaining_credits,
        "total_budget": TOTAL_BUDGET,
        "status": "OK"
    }

    # Hard stop at 95%
    if projected_spend >= (TOTAL_BUDGET * HARD_STOP_THRESHOLD):
        status["status"] = "BLOCKED_HARD_STOP"
        msg = (
            f"CREDIT HARD STOP: Projected spend {projected_spend:.1f}/{TOTAL_BUDGET} "
            f"({status['spend_percentage']}%) exceeds the 95% threshold ({TOTAL_BUDGET * HARD_STOP_THRESHOLD:.0f} credits). "
            f"Blocking API call to protect the 5% survival buffer."
        )
        logger.critical(msg)
        raise CreditBudgetExceededError(msg)

    # Warning at 85%
    if projected_spend >= (TOTAL_BUDGET * WARN_THRESHOLD):
        status["status"] = "WARNING_NEAR_BUDGET"
        logger.warning(
            f"CREDIT WARNING: Projected spend {projected_spend:.1f}/{TOTAL_BUDGET} "
            f"({status['spend_percentage']}%) has crossed the 85% budget threshold! "
            f"Remaining credits: {remaining_credits:.1f}"
        )

    return True, status


def log_credit_spend(
    who: str,
    endpoint: str,
    units: float,
    credits_used: float,
    note: str = "",
    log_path: Optional[Path] = None,
    enforce: bool = True,
) -> None:
    """
    Checks budget allowance and records API credit usage into credit_log.csv.
    Pass enforce=False when logging a call that has ALREADY been paid for: the
    spend must be recorded even if it crosses the threshold (check before calling).
    """
    path = log_path or CREDIT_LOG_PATH
    if enforce:
        check_credit_allowance(credits_to_spend=credits_used, log_path=path)

    # Ensure parent directory exists
    path.parent.mkdir(parents=True, exist_ok=True)
    file_exists = path.is_file()

    timestamp = datetime.now(timezone.utc).isoformat()

    with open(path, "a", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        if not file_exists or path.stat().st_size == 0:
            writer.writerow(["timestamp", "who", "endpoint", "units", "credits_used", "note"])
        writer.writerow([timestamp, who, endpoint, units, credits_used, note])

    logger.info(
        f"Logged {credits_used:.2f} credits for '{who}' via '{endpoint}' (note: {note})."
    )


if __name__ == "__main__":
    current = get_current_credit_spend()
    pct = (current / TOTAL_BUDGET) * 100
    rem = TOTAL_BUDGET - current
    print("=" * 60)
    print(" PROJECT DHVANI — CREDIT GUARD STATUS (P3)")
    print("=" * 60)
    print(f" Total Budget:       {TOTAL_BUDGET} credits")
    print(f" Current Spend:      {current:.2f} credits ({pct:.1f}%)")
    print(f" Remaining Credits:  {rem:.2f} credits")
    print(f" Warning Limit (85%): {TOTAL_BUDGET * WARN_THRESHOLD:.0f} credits")
    print(f" Hard Stop (95%):    {TOTAL_BUDGET * HARD_STOP_THRESHOLD:.0f} credits")
    print(f" Survival Buffer:    {TOTAL_BUDGET * (1 - HARD_STOP_THRESHOLD):.0f} credits (reserved)")
    print("=" * 60)

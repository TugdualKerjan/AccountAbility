#!/usr/bin/env python3
"""
Standalone script to reset daily reminder flags
Run this via cron at 00:00 (midnight) daily
"""

import logging
import json
import os
from datetime import datetime

# Configure logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
    filename="reset_flags.log"
)
logger = logging.getLogger(__name__)

# Configuration
DATA_FILE = "accountability_data.json"

def reset_daily_flags():
    """Reset all daily reminder flags at midnight"""
    
    # Load data
    if not os.path.exists(DATA_FILE):
        logger.error(f"Data file {DATA_FILE} not found")
        return
    
    try:
        with open(DATA_FILE, 'r') as f:
            data = json.load(f)
    except Exception as e:
        logger.error(f"Error loading data file: {e}")
        return
    
    current_time = datetime.now()
    logger.info(f"Resetting daily flags at {current_time}")
    
    # Reset reminder flags for all groups
    groups_reset = 0
    for group_id, group_data in data.get("groups", {}).items():
        if "reminder_sent_today" in group_data:
            group_data["reminder_sent_today"] = False
            groups_reset += 1
            logger.info(f"Reset flag for group {group_id}")
    
    # Save updated data
    try:
        with open(DATA_FILE, 'w') as f:
            json.dump(data, f, indent=2)
        logger.info(f"Successfully reset flags for {groups_reset} groups")
    except Exception as e:
        logger.error(f"Error saving data file: {e}")

def main():
    """Main function"""
    try:
        reset_daily_flags()
    except Exception as e:
        logger.error(f"Unexpected error: {e}")

if __name__ == "__main__":
    main()
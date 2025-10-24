#!/usr/bin/env python3
"""
Standalone script to check daily check-ins
Run this via cron at 16:00 (4 PM) daily
"""

import logging
import asyncio
import json
import os
from datetime import datetime
import dotenv
from telegram import Bot, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode

# Configure logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
    filename="check_checkins.log"
)
logger = logging.getLogger(__name__)

# Configuration
BOT_TOKEN = dotenv.dotenv_values().get("TELEGRAM_BOT_TOKEN")
DATA_FILE = "accountability_data.json"

async def check_daily_checkins():
    """Check if users have checked in today and send reminders"""
    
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
    
    # Initialize bot
    bot = Bot(token=BOT_TOKEN)
    current_time = datetime.now()
    logger.info(f"Starting daily check-in verification at {current_time}")
    
    reminders_sent = 0
    
    for group_id, group_data in data.get("groups", {}).items():
        if not group_data.get("accountable_user"):
            continue
        
        # Skip if reminder already sent today
        if group_data.get("reminder_sent_today", False):
            logger.info(f"Reminder already sent for group {group_id}")
            continue
        
        # Check if user has checked in today
        checked_in_today = False
        if group_data.get("last_checkin"):
            try:
                last_checkin = datetime.fromisoformat(group_data["last_checkin"])
                if last_checkin.date() == current_time.date():
                    checked_in_today = True
                    logger.info(f"Group {group_id}: User has checked in today")
            except Exception as e:
                logger.error(f"Error parsing last_checkin for group {group_id}: {e}")
        
        if not checked_in_today:
            # Send notification to group
            try:
                user = await bot.get_chat_member(group_id, group_data["accountable_user"])
                user_name = f"{user.user.first_name} {user.user.last_name or ''}".strip()
                
                keyboard = [[InlineKeyboardButton("✅ Check In Now", callback_data=f"checkin_{group_id}")]]
                reply_markup = InlineKeyboardMarkup(keyboard)
                
                message = await bot.send_message(
                    chat_id=group_id,
                    text=f"⚠️ **Accountability Alert!**\n\n"
                         f"@{user.user.username or user_name} hasn't checked in today!\n"
                         f"Please complete your daily check-in to stay accountable.\n\n"
                         f"⏰ Reminder sent at {current_time.strftime('%H:%M')}",
                    parse_mode=ParseMode.MARKDOWN,
                    reply_markup=reply_markup
                )
                
                # Mark reminder as sent
                group_data["reminder_sent_today"] = True
                reminders_sent += 1
                
                logger.info(f"Reminder sent to group {group_id} for user {user_name}")
                
            except Exception as e:
                logger.error(f"Error sending reminder to group {group_id}: {e}")
    
    # Save updated data
    try:
        with open(DATA_FILE, 'w') as f:
            json.dump(data, f, indent=2)
        logger.info(f"Data file updated. Sent {reminders_sent} reminders.")
    except Exception as e:
        logger.error(f"Error saving data file: {e}")

async def main():
    """Main function"""
    try:
        await check_daily_checkins()
    except Exception as e:
        logger.error(f"Unexpected error in main: {e}")

if __name__ == "__main__":
    asyncio.run(main())
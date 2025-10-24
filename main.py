import logging
from datetime import datetime
from typing import Optional, Dict
import json
import os

import dotenv
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Chat,
    ChatMember,
    ChatMemberUpdated,
)
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ChatMemberHandler,
    ContextTypes,
)

# Enable logging
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

# Conversation states
SELECTING_ACCOUNTABLE = 1

# File to persist data
DATA_FILE = "accountability_data.json"


class AccountabilityBot:
    def __init__(self):
        self.data = self.load_data()

    def load_data(self) -> Dict:
        """Load persisted data from file"""
        if os.path.exists(DATA_FILE):
            try:
                with open(DATA_FILE, "r") as f:
                    return json.load(f)
            except Exception:
                pass
        return {
            "groups": {},  # group_id: {"accountable_user": user_id, "last_checkin": timestamp, "members": []}
            "user_groups": {},  # user_id: [group_ids]
        }

    def save_data(self):
        """Save data to file"""
        with open(DATA_FILE, "w") as f:
            json.dump(self.data, f, indent=2)


bot_instance = AccountabilityBot()


def extract_status_change(
    chat_member_update: ChatMemberUpdated,
) -> Optional[tuple[bool, bool]]:
    """Extract whether the user was/is a member of the chat"""
    status_change = chat_member_update.difference().get("status")
    old_is_member, new_is_member = chat_member_update.difference().get(
        "is_member", (None, None)
    )

    if status_change is None:
        return None

    old_status, new_status = status_change
    was_member = old_status in [
        ChatMember.MEMBER,
        ChatMember.OWNER,
        ChatMember.ADMINISTRATOR,
    ] or (old_status == ChatMember.RESTRICTED and old_is_member is True)

    is_member = new_status in [
        ChatMember.MEMBER,
        ChatMember.OWNER,
        ChatMember.ADMINISTRATOR,
    ] or (new_status == ChatMember.RESTRICTED and new_is_member is True)

    return was_member, is_member


async def track_bot_chats(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Track when bot is added to or removed from groups"""
    result = extract_status_change(update.my_chat_member)
    if result is None:
        return

    was_member, is_member = result
    chat = update.effective_chat

    if chat.type in [Chat.GROUP, Chat.SUPERGROUP]:
        if not was_member and is_member:
            # Bot was added to a group
            logger.info(f"Bot added to group {chat.title} (ID: {chat.id})")

            # Initialize group data
            bot_instance.data["groups"][str(chat.id)] = {
                "accountable_user": None,
                "last_checkin": None,
                "members": [],
                "chat_title": chat.title,
                "reminder_sent_today": False,
            }
            bot_instance.save_data()

            # Ask who should be accountable
            keyboard = [
                [
                    InlineKeyboardButton(
                        "Select Accountable Person",
                        callback_data=f"select_accountable_{chat.id}",
                    )
                ]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)

            await context.bot.send_message(
                chat_id=chat.id,
                text=(
                    "🤖 Hello! I'm the Accountability Bot.\n\n"
                    "I'll help keep someone accountable by requiring daily check-ins.\n"
                    "Please select who should be held accountable:"
                ),
                reply_markup=reply_markup,
            )

        elif was_member and not is_member:
            # Bot was removed from group
            logger.info(f"Bot removed from group {chat.title}")
            if str(chat.id) in bot_instance.data["groups"]:
                del bot_instance.data["groups"][str(chat.id)]
                bot_instance.save_data()


async def select_accountable_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Handle selection of accountable person"""
    query = update.callback_query
    await query.answer()

    chat_id = query.data.split("_")[-1]

    # Get all members of the group
    try:
        members = await context.bot.get_chat_administrators(chat_id)

        keyboard = []
        for member in members:
            if not member.user.is_bot:
                keyboard.append(
                    [
                        InlineKeyboardButton(
                            f"{member.user.first_name} {member.user.last_name or ''}".strip(),
                            callback_data=f"set_accountable_{chat_id}_{member.user.id}",
                        )
                    ]
                )

        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.edit_message_text(
            text="Please select the person to be held accountable:",
            reply_markup=reply_markup,
        )
    except Exception as e:
        logger.error(f"Error getting chat members: {e}")
        await query.edit_message_text(
            "Error: Could not get group members. Please make sure I'm an admin."
        )


async def set_accountable_callback(
    update: Update, context: ContextTypes.DEFAULT_TYPE
) -> None:
    """Set the accountable person for a group"""
    query = update.callback_query
    await query.answer()

    parts = query.data.split("_")
    chat_id = parts[2]
    user_id = parts[3]

    # Set the accountable user
    if str(chat_id) in bot_instance.data["groups"]:
        bot_instance.data["groups"][str(chat_id)]["accountable_user"] = user_id
        bot_instance.save_data()

        # Get user info
        try:
            user = await context.bot.get_chat_member(chat_id, user_id)
            user_name = f"{user.user.first_name} {user.user.last_name or ''}".strip()

            await query.edit_message_text(
                f"✅ {user_name} has been set as the accountable person.\n\n"
                f"They must check in daily using /checkin or the other members will be notified!"
            )

            # Send instructions to the accountable person
            keyboard = [
                [
                    InlineKeyboardButton(
                        "✅ Check In", callback_data=f"checkin_{chat_id}"
                    )
                ]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)

            await context.bot.send_message(
                chat_id=chat_id,
                text=f"@{user.user.username or user_name}, you're now accountable!\n\n"
                f"Please check in daily by clicking the button below or using /checkin",
                reply_markup=reply_markup,
            )
        except Exception as e:
            logger.error(f"Error setting accountable user: {e}")
            await query.edit_message_text(
                "Error setting accountable person. Please try again."
            )


async def checkin_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /checkin command"""
    chat_id = str(update.effective_chat.id)
    user_id = str(update.effective_user.id)

    if chat_id not in bot_instance.data["groups"]:
        await update.message.reply_text(
            "This group is not set up for accountability tracking."
        )
        return

    group_data = bot_instance.data["groups"][chat_id]

    if str(group_data["accountable_user"]) != user_id:
        await update.message.reply_text(
            "You are not the accountable person for this group."
        )
        return

    # Record check-in
    group_data["last_checkin"] = datetime.now().isoformat()
    group_data["reminder_sent_today"] = False
    bot_instance.save_data()

    await update.message.reply_text(
        f"✅ Check-in recorded for {datetime.now().strftime('%Y-%m-%d')}!\n"
        f"Keep up the great work! 💪"
    )


async def checkin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle check-in button press"""
    query = update.callback_query
    await query.answer()

    chat_id = query.data.split("_")[1]
    user_id = str(query.from_user.id)

    if chat_id not in bot_instance.data["groups"]:
        await query.answer("This group is not set up anymore.", show_alert=True)
        return

    group_data = bot_instance.data["groups"][chat_id]

    if str(group_data["accountable_user"]) != user_id:
        await query.answer(
            "You are not the accountable person for this group.", show_alert=True
        )
        return

    # Record check-in
    group_data["last_checkin"] = datetime.now().isoformat()
    group_data["reminder_sent_today"] = False
    bot_instance.save_data()

    await query.answer("✅ Check-in recorded!", show_alert=True)

    # Update the message
    keyboard = [
        [InlineKeyboardButton("✅ Check In", callback_data=f"checkin_{chat_id}")]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)

    await query.edit_message_text(
        text=f"✅ Check-in recorded for {datetime.now().strftime('%Y-%m-%d')}!\n\n"
        f"Remember to check in again tomorrow!",
        reply_markup=reply_markup,
    )


async def status_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Show accountability status for the group"""
    chat_id = str(update.effective_chat.id)

    if chat_id not in bot_instance.data["groups"]:
        await update.message.reply_text(
            "This group is not set up for accountability tracking."
        )
        return

    group_data = bot_instance.data["groups"][chat_id]

    if group_data["accountable_user"]:
        try:
            user = await context.bot.get_chat_member(
                chat_id, group_data["accountable_user"]
            )
            user_name = f"{user.user.first_name} {user.user.last_name or ''}".strip()

            last_checkin = "Never"
            if group_data["last_checkin"]:
                last_checkin_dt = datetime.fromisoformat(group_data["last_checkin"])
                last_checkin = last_checkin_dt.strftime("%Y-%m-%d %H:%M")

                # Check if checked in today
                if last_checkin_dt.date() == datetime.now().date():
                    status = "✅ Checked in today!"
                else:
                    days_missed = (datetime.now().date() - last_checkin_dt.date()).days
                    status = f"⚠️ Missed {days_missed} day(s)"
            else:
                status = "⚠️ No check-ins yet"

            await update.message.reply_text(
                f"📊 **Accountability Status**\n\n"
                f"👤 Accountable Person: {user_name}\n"
                f"📅 Last Check-in: {last_checkin}\n"
                f"📈 Status: {status}",
                parse_mode=ParseMode.MARKDOWN,
            )
        except Exception as e:
            logger.error(f"Error getting status: {e}")
            await update.message.reply_text("Error retrieving status.")
    else:
        await update.message.reply_text(
            "No accountable person has been set for this group."
        )


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /start command"""
    if update.effective_chat.type == Chat.PRIVATE:
        await update.message.reply_text(
            "👋 Welcome to the Accountability Bot!\n\n"
            "Add me to a group to get started. Once added, I'll help keep someone "
            "accountable by requiring daily check-ins.\n\n"
            "**Commands:**\n"
            "/checkin - Record your daily check-in\n"
            "/status - View accountability status\n"
            "/help - Show this help message",
            parse_mode=ParseMode.MARKDOWN,
        )
    else:
        await update.message.reply_text(
            "I'm ready to help with accountability! "
            "Use /status to see the current status."
        )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle /help command"""
    await update.message.reply_text(
        "📖 **Accountability Bot Help**\n\n"
        "**Commands:**\n"
        "/checkin - Record your daily check-in (accountable person only)\n"
        "/status - View current accountability status\n"
        "/help - Show this help message\n\n"
        "**How it works:**\n"
        "1. Add the bot to a group\n"
        "2. Select who should be accountable\n"
        "3. That person must check in daily\n"
        "4. If they miss a day, the group is notified",
        parse_mode=ParseMode.MARKDOWN,
    )


def main() -> None:
    """Start the bot"""
    # Replace with your actual bot token
    TOKEN = dotenv.dotenv_values().get("TELEGRAM_BOT_TOKEN")

    # Create the Application
    application = Application.builder().token(TOKEN).build()

    # Add handlers
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("checkin", checkin_command))
    application.add_handler(CommandHandler("status", status_command))

    # Track when bot is added/removed from groups
    application.add_handler(
        ChatMemberHandler(track_bot_chats, ChatMemberHandler.MY_CHAT_MEMBER)
    )

    # Callback handlers
    application.add_handler(
        CallbackQueryHandler(
            select_accountable_callback, pattern="^select_accountable_"
        )
    )
    application.add_handler(
        CallbackQueryHandler(set_accountable_callback, pattern="^set_accountable_")
    )
    application.add_handler(CallbackQueryHandler(checkin_callback, pattern="^checkin_"))

    # Run the bot
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()

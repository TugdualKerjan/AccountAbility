# Telegram Accountability Bot

:warning: **This bot is vibe coded. The code isn't hardened.** :warning:

A Telegram bot that helps groups maintain accountability by requiring a designated person to check in daily. If they miss a check-in, the group is notified.

### Adding to a Group

1. Add abilityaccount_bot to your Telegram group.

### Daily Check-ins

The accountable person can check in by:
- Clicking the "✅ Check In" button
- Using the `/checkin` command

### Commands

- `/start` - Show welcome message and instructions
- `/checkin` - Record daily check-in (accountable person only)
- `/status` - View current accountability status
- `/help` - Show help message

## How It Works

1. **Group Setup**: When the bot joins a group, it prompts to select an accountable person
2. **Daily Accountability**: The selected person must check in each day
3. **Missed Check-ins**: If they don't check in by the time defined in the crontab, the bot notifies the group
4. **Persistence**: All data is saved to `accountability_data.json`

## Data Storage

The bot stores data in `accountability_data.json`:
- Group configurations
- Accountable users
- Last check-in timestamps
- Reminder status

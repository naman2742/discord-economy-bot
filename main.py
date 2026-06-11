import discord
from discord.ext import commands
import sqlite3
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import os
from discord import app_commands

TOKEN = "Token"

bot = commands.Bot(command_prefix="!", intents=discord.Intents.default())

# =========================
# DATABASE
# =========================

conn = sqlite3.connect("daily.db")
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    points INTEGER DEFAULT 0,
    streak INTEGER DEFAULT 0,
    last_daily TEXT
)
""")

conn.commit()


def get_user(user_id):
    cursor.execute(
        "SELECT user_id, points, streak, last_daily FROM users WHERE user_id=?",
        (user_id,)
    )
    user = cursor.fetchone()

    if user is None:
        cursor.execute(
            "INSERT INTO users (user_id, points, streak) VALUES (?, 0, 0)",
            (user_id,)
        )
        conn.commit()

        cursor.execute(
            "SELECT user_id, points, streak, last_daily FROM users WHERE user_id=?",
            (user_id,)
        )
        user = cursor.fetchone()

    return user


# =========================
# BONUS SYSTEM
# =========================

def get_bonus(streak):
    bonus = 0
    reasons = []

    # Monthly reward
    if streak % 30 == 0:
        bonus += 300
        reasons.append("🏆 Monthly Bonus: +300")

    # Weekly cycle
    if streak % 7 == 0:
        week_number = (streak // 7) % 4

        if week_number == 1:
            weekly_bonus = 50
        elif week_number == 2:
            weekly_bonus = 100
        elif week_number == 3:
            weekly_bonus = 150
        else:
            weekly_bonus = 200

        bonus += weekly_bonus
        reasons.append(f"🔥 Streak Bonus: +{weekly_bonus}")

    return bonus, reasons


# =========================
# READY
# =========================

@bot.event
async def on_ready():
    await bot.tree.sync()
    print(f"Logged in as {bot.user}")


# =========================
# DAILY
# =========================

@bot.tree.command(
    name="daily",
    description="Claim your daily AE Points"
)
async def daily(interaction: discord.Interaction):

    user = get_user(interaction.user.id)

    points = user[1]
    streak = user[2]
    last_daily = user[3]

    now = datetime.now(ZoneInfo("Asia/Kolkata"))

    if last_daily:
        last_daily_dt = datetime.fromisoformat(last_daily)
        elapsed = now - last_daily_dt

        # Less than 24h = deny
        if elapsed < timedelta(hours=24):
            remaining = timedelta(hours=24) - elapsed

            hours = int(remaining.total_seconds() // 3600)
            minutes = int((remaining.total_seconds() % 3600) // 60)
            seconds = int(remaining.total_seconds() % 60)

            await interaction.response.send_message(
                f"⏳ You already claimed today's reward.\n"
                f"Try again in **{hours}h {minutes}m {seconds}s**.",
                ephemeral=True
            )
            return

        # Maintain streak if within 48h
        if elapsed <= timedelta(hours=48):
            streak += 1
        else:
            streak = 1

    else:
        streak = 1

    # Daily reward
    points += 10

    bonus, reasons = get_bonus(streak)
    points += bonus

    cursor.execute("""
        UPDATE users
        SET points=?,
            streak=?,
            last_daily=?
        WHERE user_id=?
    """, (
        points,
        streak,
        now.isoformat(),
        interaction.user.id
    ))

    conn.commit()

    msg = (
        f"✅ Daily Claimed!\n"
        f"💰 Daily Reward: +10 AE Points\n"
        f"🔥 Current Streak: {streak}\n"
        f"🏦 Total Points: {points}"
    )

    if bonus > 0:
        msg += "\n\n🎉 BONUS REWARD UNLOCKED!\n"
        msg += "\n".join(reasons)
        msg += f"\n💎 Bonus Earned: +{bonus}"

    await interaction.response.send_message(msg)


# =========================
# STREAK
# =========================

@bot.tree.command(
    name="streak",
    description="View your streak and points"
)
async def streak(interaction: discord.Interaction):

    user = get_user(interaction.user.id)

    await interaction.response.send_message(
        f"🔥 Current Streak: **{user[2]} days**\n"
        f"💰 AE Points: **{user[1]}**"
    )

# =========================
# BALANCE
# =========================

@bot.tree.command(
    name="balance",
    description="View your AE Points"
)
async def points(interaction: discord.Interaction):

    user = get_user(interaction.user.id)

    cursor.execute(
        "SELECT COUNT(*) + 1 FROM users WHERE points > ?",
        (user[1],)
    )

    rank = cursor.fetchone()[0]

    await interaction.response.send_message(
        f"💰 You have **{user[1]} AE Points**\n"
        f"🏆 Rank: **#{rank}**"
    )

# =========================
# LEADERBOARD
# =========================


@bot.tree.command(
    name="leaderboard",
    description="View the AE Points leaderboard"
)
async def leaderboard(interaction: discord.Interaction):

    cursor.execute("""
        SELECT user_id, points
        FROM users
        ORDER BY points DESC
        LIMIT 10
    """)

    rows = cursor.fetchall()

    if not rows:
        await interaction.response.send_message(
            "No data yet."
        )
        return

    embed = discord.Embed(
        title="🏆 AE Points Leaderboard",
        color=discord.Color.gold()
    )

    for rank, row in enumerate(rows, start=1):
        user = await bot.fetch_user(row[0])

        embed.add_field(
            name=f"#{rank} {user.name}",
            value=f"💰 {row[1]} Points",
            inline=False
        )

    await interaction.response.send_message(embed=embed)

# =========================
# PROFILE
# =========================

@bot.tree.command(
    name="profile",
    description="View your profile"
)
async def profile(interaction: discord.Interaction):

    user = get_user(interaction.user.id)

    cursor.execute("""
        SELECT COUNT(*) + 1
        FROM users
        WHERE points > ?
    """, (user[1],))

    rank = cursor.fetchone()[0]

    embed = discord.Embed(
        title=f"{interaction.user.name}'s Profile",
        color=discord.Color.blue()
    )

    embed.add_field(
        name="💰 AE Points",
        value=user[1]
    )

    embed.add_field(
        name="🔥 Streak",
        value=user[2]
    )

    embed.add_field(
        name="🏆 Rank",
        value=f"#{rank}"
    )

    await interaction.response.send_message(embed=embed)

# =========================
# SETPOINTS
# =========================

@app_commands.default_permissions(administrator=True)
@bot.tree.command(
    name="set-points",
    description="Set AE Points"
)
async def setpoints(
    interaction: discord.Interaction,
    member: discord.Member,
    amount: int
):

    if amount < 0:
        await interaction.response.send_message(
            "Amount must be positive.",
            ephemeral=True
        )
        return

    get_user(member.id)

    cursor.execute("""
        UPDATE users
        SET points = ?
        WHERE user_id = ?
    """, (amount, member.id))

    conn.commit()

    await interaction.response.send_message(
        f"✅ Set {member.mention}'s points to **{amount}**"
    )

# =========================
# REMOVE
# =========================

@app_commands.default_permissions(administrator=True)
@bot.tree.command(
    name="remove",
    description="Remove AE Points"
)
async def remove(
    interaction: discord.Interaction,
    member: discord.Member,
    amount: int
):

    if amount < 0:
        await interaction.response.send_message(
            "Amount must be positive.",
            ephemeral=True
        )
        return

    get_user(member.id)

    cursor.execute("""
        UPDATE users
        SET points = MAX(points - ?, 0)
        WHERE user_id = ?
    """, (amount, member.id))

    conn.commit()

    await interaction.response.send_message(
        f"✅ Removed **{amount} AE Points** from {member.mention}"
    )

# =========================
# GIVE
# =========================

@app_commands.default_permissions(administrator=True)
@bot.tree.command(
    name="give",
    description="Give AE Points"
)
async def give(
    interaction: discord.Interaction,
    member: discord.Member,
    amount: int
):

    if amount < 0:
        await interaction.response.send_message(
            "Amount must be positive.",
            ephemeral=True
        )
        return

    cursor.execute("""
        UPDATE users
        SET points = points + ?
        WHERE user_id = ?
    """, (amount, member.id))

    if cursor.rowcount == 0:
        get_user(member.id)

        cursor.execute("""
            UPDATE users
            SET points = points + ?
            WHERE user_id = ?
        """, (amount, member.id))

    conn.commit()

    await interaction.response.send_message(
        f"✅ Gave **{amount} AE Points** to {member.mention}"
    )

# =========================
# RESTORE STREAK
# =========================

@app_commands.default_permissions(administrator=True)
@bot.tree.command(
    name="restore-streak",
    description="Restore a user's streak"
)
async def restorestreak(
    interaction: discord.Interaction,
    member: discord.Member,
    new_streak: int
):

    if new_streak < 0:
        await interaction.response.send_message(
            "❌ Streak cannot be negative.",
            ephemeral=True
        )
        return

    get_user(member.id)

    cursor.execute("""
        UPDATE users
        SET streak = ?
        WHERE user_id = ?
    """, (new_streak, member.id))

    conn.commit()

    await interaction.response.send_message(
        f"✅ Successfully restored {member.mention}'s streak to **{new_streak} days**."
    )

# =========================
# HELP
# =========================

@bot.tree.command(
    name="help",
    description="View all AE Point commands"
)
async def help_cmd(interaction: discord.Interaction):

    embed = discord.Embed(
        title="📖 AE Points Help",
        description="List of all available commands.",
        color=discord.Color.green()
    )

    embed.add_field(
        name="👤 User Commands",
        value=(
            "🎁 `/daily` - Claim your daily reward\n"
            "🔥 `/streak` - View your streak\n"
            "💰 `/balance` - View your points & rank\n"
            "👤 `/profile` - View your profile\n"
            "🏆 `/leaderboard` - View top users\n"
            "📖 `/help` - Show this menu"
        ),
        inline=False
    )

    embed.add_field(
        name="🛠️ Admin Commands",
        value=(
            "➕ `/give` - Give AE Points\n"
            "➖ `/remove` - Remove AE Points\n"
            "✏️ `/set-points` - Set a user's points\n"
            "🔥 `/restore-streak` - Restore a user's streak"
        ),
        inline=False
    )

    embed.set_footer(
        text="AE Points System • Daily rewards & streak bonuses"
    )

    await interaction.response.send_message(embed=embed)

bot.run(TOKEN)
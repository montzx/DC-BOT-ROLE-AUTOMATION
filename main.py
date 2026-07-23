"""
main.py
Entry point Bot Discord multi-server dengan fitur Auto-Assign Role
(Button / Select Menu Roles). Jalankan dengan: python main.py
"""

from __future__ import annotations

import asyncio
import logging
import os

import discord
from aiohttp import web
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

from database import Database

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")
if not TOKEN:
    raise RuntimeError(
        "DISCORD_TOKEN tidak ditemukan. Buat file .env berdasarkan .env.example dan isi token bot kamu."
    )

DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL tidak ditemukan. Isi connection string PostgreSQL di .env "
        "(lihat .env.example). Di Render, ini otomatis tersedia saat kamu menautkan "
        "database Postgres ke service lewat render.yaml atau tab Environment."
    )

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("bot")

intents = discord.Intents.default()
intents.members = True  # Opsional tapi disarankan: aktifkan juga "Server Members Intent" di Developer Portal


class RoleBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=intents, help_command=None)
        self.db = Database(DATABASE_URL)

    async def setup_hook(self):
        await self.db.connect()
        await self.load_extension("cogs.role_management")

        # Sync global (bisa butuh hingga 1 jam propagasi di semua server).
        # Untuk testing cepat di 1 server, ganti dengan:
        # guild = discord.Object(id=YOUR_TEST_GUILD_ID)
        # self.tree.copy_global_to(guild=guild)
        # synced = await self.tree.sync(guild=guild)
        synced = await self.tree.sync()
        logger.info(f"Slash command tersinkron: {len(synced)} command (global).")

    async def close(self):
        await self.db.close()
        await super().close()


bot = RoleBot()


@bot.event
async def on_ready():
    logger.info(f"Login sebagai {bot.user} (ID: {bot.user.id})")
    logger.info(f"Bot aktif di {len(bot.guilds)} server: {[g.name for g in bot.guilds]}")


@bot.event
async def on_guild_join(guild: discord.Guild):
    logger.info(f"Bergabung ke server baru: {guild.name} ({guild.id})")


@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    """Fallback error handler global (di luar Cog) untuk command yang tidak tertangani Cog-nya sendiri."""
    if isinstance(error, app_commands.CheckFailure):
        msg = (
            "🚫 Kamu tidak punya izin untuk menjalankan command ini. "
            "Dibutuhkan izin **Administrator** atau **Manage Roles**."
        )
    elif isinstance(error, app_commands.CommandInvokeError):
        logger.exception("Error saat menjalankan command:", exc_info=error.original)
        msg = f"⚠️ Terjadi kesalahan internal: `{error.original}`"
    else:
        logger.exception("Unhandled app command error", exc_info=error)
        msg = f"⚠️ Terjadi kesalahan: `{error}`"

    try:
        if interaction.response.is_done():
            await interaction.followup.send(msg, ephemeral=True)
        else:
            await interaction.response.send_message(msg, ephemeral=True)
    except discord.HTTPException:
        pass


async def health_check(request: web.Request) -> web.Response:
    """Endpoint sederhana untuk Render health check & uptime pinger (mis. UptimeRobot).
    Render Free hanya menyediakan tipe 'Web Service', jadi bot butuh listen di
    sebuah HTTP port supaya dianggap 'hidup' oleh Render — bukan untuk melayani
    trafik sungguhan."""
    return web.Response(text=f"OK - {bot.user} is alive" if bot.user else "OK - starting...")


async def start_web_server():
    """Jalankan server HTTP kecil di port yang diberikan Render lewat env var PORT."""
    app = web.Application()
    app.router.add_get("/", health_check)
    app.router.add_get("/health", health_check)

    runner = web.AppRunner(app)
    await runner.setup()

    port = int(os.getenv("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info(f"Health-check web server berjalan di 0.0.0.0:{port}")


async def main():
    async with bot:
        # Jalankan web server (health check) & bot Discord secara bersamaan
        # dalam satu event loop yang sama.
        await asyncio.gather(
            start_web_server(),
            bot.start(TOKEN),
        )


if __name__ == "__main__":
    asyncio.run(main())

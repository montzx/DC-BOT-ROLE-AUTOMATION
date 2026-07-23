"""
cogs/role_management.py
Cog utama untuk fitur Auto-Assign Role / Reaction-Button Roles.

Slash Commands:
- /setup_role_menu   -> membuat pesan menu role baru (Button/Select)
- /add_role_option   -> menambah opsi role ke menu yang sudah ada

Semua state (menu & opsi) disimpan per-guild di SQLite, sehingga bot
tetap berfungsi normal di banyak server sekaligus dan setelah restart.
"""

from __future__ import annotations

import logging
from typing import Optional

import discord
from discord import app_commands
from discord.ext import commands

from .views import build_view

logger = logging.getLogger("bot.role_management")


def is_admin_or_manage_roles():
    """Hanya izinkan member dengan permission Administrator atau Manage Roles."""

    async def predicate(interaction: discord.Interaction) -> bool:
        if interaction.guild is None or not isinstance(interaction.user, discord.Member):
            return False
        perms = interaction.user.guild_permissions
        return perms.administrator or perms.manage_roles

    return app_commands.check(predicate)


class RoleManagement(commands.Cog, name="RoleManagement"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.db = bot.db  # type: ignore[attr-defined]

    async def cog_load(self):
        await self._register_persistent_views()

    async def _register_persistent_views(self):
        """Daftarkan ulang semua view persistent saat bot startup, agar tombol/dropdown
        lama tetap berfungsi walau bot sempat restart."""
        menus = await self.db.get_all_menus()
        count = 0
        for menu in menus:
            options = await self.db.get_options(menu["menu_id"])
            view = build_view(menu["menu_type"], menu["menu_id"], options)
            if view is not None:
                self.bot.add_view(view, message_id=menu["message_id"])
                count += 1
        logger.info(f"Berhasil meregistrasi ulang {count} persistent role-menu view.")

    # ------------------------------------------------------------------ #
    # /setup_role_menu
    # ------------------------------------------------------------------ #
    @app_commands.command(
        name="setup_role_menu",
        description="[Admin/Manage Roles] Buat menu role interaktif baru (Button/Dropdown).",
    )
    @app_commands.describe(
        judul="Judul embed menu role",
        deskripsi="Deskripsi/instruksi untuk member",
        tipe="Tipe komponen: Button atau Select Menu (Dropdown)",
        channel="Channel tujuan (opsional, default channel saat ini)",
    )
    @app_commands.choices(
        tipe=[
            app_commands.Choice(name="Button (Tombol)", value="button"),
            app_commands.Choice(name="Select Menu (Dropdown)", value="select"),
        ]
    )
    @is_admin_or_manage_roles()
    @app_commands.guild_only()
    async def setup_role_menu(
        self,
        interaction: discord.Interaction,
        judul: str,
        deskripsi: str,
        tipe: app_commands.Choice[str],
        channel: Optional[discord.TextChannel] = None,
    ):
        target_channel = channel or interaction.channel
        bot_member = interaction.guild.me

        perms = target_channel.permissions_for(bot_member)
        if not (perms.send_messages and perms.embed_links):
            await interaction.response.send_message(
                f"❌ Bot tidak memiliki izin `Send Messages`/`Embed Links` di {target_channel.mention}.",
                ephemeral=True,
            )
            return

        embed = discord.Embed(title=judul, description=deskripsi, color=discord.Color.blurple())
        embed.set_footer(text="Klik komponen di bawah untuk mendapatkan atau melepas role.")

        menu_id = await self.db.create_menu(
            guild_id=interaction.guild.id,
            channel_id=target_channel.id,
            menu_type=tipe.value,
            title=judul,
            description=deskripsi,
        )

        message = await target_channel.send(
            content="ℹ️ Menu ini masih kosong. Admin, gunakan `/add_role_option` untuk menambahkan opsi role.",
            embed=embed,
        )
        await self.db.set_message_id(menu_id, message.id)

        await interaction.response.send_message(
            f"✅ Menu role **{judul}** berhasil dibuat di {target_channel.mention}.\n"
            f"📌 **Menu ID: `{menu_id}`** — gunakan ID ini di `/add_role_option` (tersedia juga via autocomplete).",
            ephemeral=True,
        )

    # ------------------------------------------------------------------ #
    # /add_role_option
    # ------------------------------------------------------------------ #
    @app_commands.command(
        name="add_role_option",
        description="[Admin/Manage Roles] Tambahkan opsi role ke menu interaktif yang sudah dibuat.",
    )
    @app_commands.describe(
        menu_id="Menu role tujuan (ketik untuk mencari)",
        role="Role yang akan diberikan/dicopot saat diklik",
        label="Teks label pada tombol/dropdown",
        emoji="Emoji opsional untuk opsi ini",
        gaya="Warna tombol (khusus tipe Button, diabaikan untuk Dropdown)",
    )
    @app_commands.choices(
        gaya=[
            app_commands.Choice(name="Primary (Biru)", value="primary"),
            app_commands.Choice(name="Secondary (Abu-abu)", value="secondary"),
            app_commands.Choice(name="Success (Hijau)", value="success"),
            app_commands.Choice(name="Danger (Merah)", value="danger"),
        ]
    )
    @is_admin_or_manage_roles()
    @app_commands.guild_only()
    async def add_role_option(
        self,
        interaction: discord.Interaction,
        menu_id: int,
        role: discord.Role,
        label: str,
        emoji: Optional[str] = None,
        gaya: Optional[app_commands.Choice[str]] = None,
    ):
        await interaction.response.defer(ephemeral=True, thinking=True)

        menu = await self.db.get_menu(menu_id)
        if menu is None or menu["guild_id"] != interaction.guild.id:
            await interaction.followup.send("❌ Menu ID tidak ditemukan di server ini.", ephemeral=True)
            return

        if role.is_default():
            await interaction.followup.send("❌ Role `@everyone` tidak dapat digunakan.", ephemeral=True)
            return
        if role.managed:
            await interaction.followup.send(
                "❌ Role ini dikelola otomatis oleh integrasi/bot lain dan tidak bisa dibagikan manual.",
                ephemeral=True,
            )
            return

        bot_member = interaction.guild.me

        # --- Bot Role Hierarchy Check ---
        if bot_member.top_role <= role:
            await interaction.followup.send(
                "⚠️ **Role Hierarchy Error!**\n"
                f"Role tertinggi bot (`{bot_member.top_role.name}`) berada di posisi **sama atau lebih rendah** "
                f"dari role {role.mention}.\n"
                "Silakan pindahkan role bot ke atas role tersebut di *Server Settings > Roles*, "
                "lalu coba lagi.",
                ephemeral=True,
            )
            return

        if not bot_member.guild_permissions.manage_roles:
            await interaction.followup.send("❌ Bot tidak memiliki izin `Manage Roles` di server ini.", ephemeral=True)
            return

        if await self.db.role_exists_in_menu(menu_id, role.id):
            await interaction.followup.send(f"⚠️ Role {role.mention} sudah ada di menu ini.", ephemeral=True)
            return

        existing_options = await self.db.get_options(menu_id)
        if len(existing_options) >= 25:
            await interaction.followup.send("❌ Menu ini sudah mencapai batas maksimal 25 opsi.", ephemeral=True)
            return

        style_value = gaya.value if gaya else "primary"
        await self.db.add_option(menu_id, role.id, label, emoji, style_value)

        options = await self.db.get_options(menu_id)
        view = build_view(menu["menu_type"], menu_id, options)

        channel = self.bot.get_channel(menu["channel_id"])
        if channel is None:
            try:
                channel = await self.bot.fetch_channel(menu["channel_id"])
            except discord.NotFound:
                await interaction.followup.send("❌ Channel asal menu sudah tidak ada.", ephemeral=True)
                return

        try:
            message = await channel.fetch_message(menu["message_id"])
        except discord.NotFound:
            await interaction.followup.send(
                "❌ Pesan menu asli sudah dihapus. Buat ulang dengan `/setup_role_menu`.", ephemeral=True
            )
            return

        await message.edit(content=None, view=view)
        # Registrasikan ulang view (custom_id baru) agar interaksi tombol/select baru ter-dispatch
        self.bot.add_view(view)

        await interaction.followup.send(
            f"✅ Opsi role {role.mention} (`{label}`) berhasil ditambahkan ke menu **{menu['title']}**.",
            ephemeral=True,
        )

    @add_role_option.autocomplete("menu_id")
    async def menu_id_autocomplete(self, interaction: discord.Interaction, current: str):
        if interaction.guild is None:
            return []
        menus = await self.db.get_menus_by_guild(interaction.guild.id)
        choices = []
        for m in menus:
            display = f"#{m['menu_id']} - {m['title']} ({m['menu_type']})"
            if current.lower() in display.lower():
                choices.append(app_commands.Choice(name=display[:100], value=m["menu_id"]))
        return choices[:25]

    # ------------------------------------------------------------------ #
    # Logic Toggle Role (dipanggil dari views.py saat button/select diklik)
    # ------------------------------------------------------------------ #
    async def handle_toggle(self, interaction: discord.Interaction, role_id: int):
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("❌ Command ini hanya bisa dipakai di server.", ephemeral=True)
            return

        role = guild.get_role(role_id)
        if role is None:
            await interaction.response.send_message(
                "❌ Role sudah tidak ada / sudah dihapus dari server.", ephemeral=True
            )
            return

        member = interaction.user
        bot_member = guild.me

        # --- Bot Role Hierarchy & Permission Check (real-time, bisa berubah sewaktu-waktu) ---
        if bot_member.top_role <= role or not bot_member.guild_permissions.manage_roles:
            await interaction.response.send_message(
                f"⚠️ Bot tidak dapat mengelola role {role.mention} saat ini "
                "(posisi role bot terlalu rendah atau izin Manage Roles dicabut). Hubungi admin server.",
                ephemeral=True,
            )
            return

        try:
            if role in member.roles:
                await member.remove_roles(role, reason="Toggle role via role menu (RoleBot)")
                await interaction.response.send_message(f"➖ Role **{role.name}** dicopot!", ephemeral=True)
            else:
                await member.add_roles(role, reason="Toggle role via role menu (RoleBot)")
                await interaction.response.send_message(
                    f"➕ Role **{role.name}** berhasil ditambahkan!", ephemeral=True
                )
        except discord.Forbidden:
            await interaction.response.send_message(
                "❌ Bot tidak memiliki izin untuk mengubah role ini (Forbidden).", ephemeral=True
            )
        except discord.HTTPException as e:
            logger.exception("Gagal melakukan toggle role")
            await interaction.response.send_message(f"⚠️ Terjadi error saat mengubah role: `{e}`", ephemeral=True)

    # ------------------------------------------------------------------ #
    # Error handler khusus Cog ini (menangkap CheckFailure dari @is_admin_or_manage_roles)
    # ------------------------------------------------------------------ #
    async def cog_app_command_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError):
        if isinstance(error, app_commands.CheckFailure):
            msg = "🚫 Kamu butuh izin **Administrator** atau **Manage Roles** untuk menjalankan command ini."
        else:
            logger.exception("Cog app command error", exc_info=error)
            msg = f"⚠️ Terjadi kesalahan tak terduga: `{error}`"

        if interaction.response.is_done():
            await interaction.followup.send(msg, ephemeral=True)
        else:
            await interaction.response.send_message(msg, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(RoleManagement(bot))

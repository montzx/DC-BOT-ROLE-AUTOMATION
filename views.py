"""
views.py
Komponen UI (Button & Select) yang dibangun secara dinamis dari data
di database, dan bersifat persistent (timeout=None) agar tetap berfungsi
setelah bot restart.
"""

from __future__ import annotations

from typing import Dict, List, Optional

import discord

STYLE_MAP = {
    "primary": discord.ButtonStyle.primary,
    "secondary": discord.ButtonStyle.secondary,
    "success": discord.ButtonStyle.success,
    "danger": discord.ButtonStyle.danger,
}


class RoleToggleButton(discord.ui.Button):
    """Satu tombol = satu opsi role. custom_id menyimpan option_id agar unik & persistent."""

    def __init__(self, option: Dict):
        style = STYLE_MAP.get(option.get("style") or "primary", discord.ButtonStyle.primary)
        super().__init__(
            label=option["label"],
            style=style,
            emoji=option["emoji"] or None,
            custom_id=f"rolebot:btn:{option['option_id']}",
        )
        self.role_id = option["role_id"]

    async def callback(self, interaction: discord.Interaction):
        cog = interaction.client.get_cog("RoleManagement")
        if cog is None:
            await interaction.response.send_message("⚠️ Modul role sedang tidak aktif.", ephemeral=True)
            return
        await cog.handle_toggle(interaction, self.role_id)


class RoleButtonView(discord.ui.View):
    def __init__(self, options: List[Dict]):
        super().__init__(timeout=None)
        # discord.py otomatis menyusun 5 item per baris (maks 5 baris = 25 tombol)
        for opt in options[:25]:
            self.add_item(RoleToggleButton(opt))


class RoleSelect(discord.ui.Select):
    """Dropdown berisi semua opsi role dari satu menu. custom_id menyimpan menu_id."""

    def __init__(self, menu_id: int, options: List[Dict]):
        select_options = [
            discord.SelectOption(
                label=opt["label"],
                value=str(opt["role_id"]),
                emoji=opt["emoji"] or None,
            )
            for opt in options[:25]
        ]
        super().__init__(
            placeholder="Pilih role untuk didapatkan / dicopot...",
            min_values=1,
            max_values=1,
            options=select_options,
            custom_id=f"rolebot:select:{menu_id}",
        )

    async def callback(self, interaction: discord.Interaction):
        cog = interaction.client.get_cog("RoleManagement")
        if cog is None:
            await interaction.response.send_message("⚠️ Modul role sedang tidak aktif.", ephemeral=True)
            return
        role_id = int(self.values[0])
        await cog.handle_toggle(interaction, role_id)


class RoleSelectView(discord.ui.View):
    def __init__(self, menu_id: int, options: List[Dict]):
        super().__init__(timeout=None)
        self.add_item(RoleSelect(menu_id, options))


def build_view(menu_type: str, menu_id: int, options: List[Dict]) -> Optional[discord.ui.View]:
    """Factory: bangun View yang sesuai (button/select) dari daftar opsi. None jika belum ada opsi."""
    if not options:
        return None
    if menu_type == "select":
        return RoleSelectView(menu_id, options)
    return RoleButtonView(options)

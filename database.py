"""
database.py
Lapisan database menggunakan PostgreSQL (via asyncpg) untuk menyimpan
konfigurasi Role Menu per-guild: menu (pesan) dan opsi role di dalamnya.

Kenapa PostgreSQL & bukan SQLite di production (mis. Render)?
- Render (dan kebanyakan PaaS) punya filesystem yang ephemeral -> file
  SQLite akan hilang tiap redeploy. Free PostgreSQL dari Render bersifat
  persistent dan tidak ikut ke-reset.

Catatan penting: ID Discord (guild_id, channel_id, message_id, role_id)
adalah snowflake 64-bit, jadi WAJIB disimpan sebagai BIGINT, bukan INTEGER
biasa (INTEGER Postgres hanya sanggup ~2.1 miliar, snowflake jauh lebih besar).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import asyncpg


class Database:
    def __init__(self, dsn: str):
        self.dsn = dsn
        self.pool: Optional[asyncpg.Pool] = None

    async def connect(self):
        self.pool = await asyncpg.create_pool(dsn=self.dsn, min_size=1, max_size=5)
        await self._create_tables()

    async def close(self):
        if self.pool:
            await self.pool.close()

    async def _create_tables(self):
        async with self.pool.acquire() as conn:
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS role_menus (
                    menu_id     BIGSERIAL PRIMARY KEY,
                    guild_id    BIGINT NOT NULL,
                    channel_id  BIGINT NOT NULL,
                    message_id  BIGINT,
                    menu_type   TEXT NOT NULL CHECK (menu_type IN ('button', 'select')),
                    title       TEXT NOT NULL,
                    description TEXT
                );
                """
            )
            await conn.execute(
                """
                CREATE TABLE IF NOT EXISTS role_options (
                    option_id BIGSERIAL PRIMARY KEY,
                    menu_id   BIGINT NOT NULL REFERENCES role_menus(menu_id) ON DELETE CASCADE,
                    role_id   BIGINT NOT NULL,
                    label     TEXT NOT NULL,
                    emoji     TEXT,
                    style     TEXT DEFAULT 'primary',
                    UNIQUE (menu_id, role_id)
                );
                """
            )

    # ------------------------------------------------------------------ #
    # Role Menus
    # ------------------------------------------------------------------ #
    async def create_menu(
        self, guild_id: int, channel_id: int, menu_type: str, title: str, description: str
    ) -> int:
        query = """
            INSERT INTO role_menus (guild_id, channel_id, menu_type, title, description)
            VALUES ($1, $2, $3, $4, $5)
            RETURNING menu_id;
        """
        async with self.pool.acquire() as conn:
            return await conn.fetchval(query, guild_id, channel_id, menu_type, title, description)

    async def set_message_id(self, menu_id: int, message_id: int):
        async with self.pool.acquire() as conn:
            await conn.execute(
                "UPDATE role_menus SET message_id = $1 WHERE menu_id = $2", message_id, menu_id
            )

    async def get_menu(self, menu_id: int) -> Optional[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM role_menus WHERE menu_id = $1", menu_id)
            return dict(row) if row else None

    async def get_menus_by_guild(self, guild_id: int) -> List[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM role_menus WHERE guild_id = $1 ORDER BY menu_id DESC", guild_id
            )
            return [dict(r) for r in rows]

    async def get_all_menus(self) -> List[Dict[str, Any]]:
        """Semua menu yang sudah punya pesan terpasang (dipakai saat startup bot)."""
        async with self.pool.acquire() as conn:
            rows = await conn.fetch("SELECT * FROM role_menus WHERE message_id IS NOT NULL")
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------ #
    # Role Options
    # ------------------------------------------------------------------ #
    async def add_option(
        self, menu_id: int, role_id: int, label: str, emoji: Optional[str], style: str
    ) -> int:
        query = """
            INSERT INTO role_options (menu_id, role_id, label, emoji, style)
            VALUES ($1, $2, $3, $4, $5)
            RETURNING option_id;
        """
        async with self.pool.acquire() as conn:
            return await conn.fetchval(query, menu_id, role_id, label, emoji, style)

    async def get_options(self, menu_id: int) -> List[Dict[str, Any]]:
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                "SELECT * FROM role_options WHERE menu_id = $1 ORDER BY option_id", menu_id
            )
            return [dict(r) for r in rows]

    async def role_exists_in_menu(self, menu_id: int, role_id: int) -> bool:
        async with self.pool.acquire() as conn:
            row = await conn.fetchval(
                "SELECT 1 FROM role_options WHERE menu_id = $1 AND role_id = $2", menu_id, role_id
            )
            return row is not None

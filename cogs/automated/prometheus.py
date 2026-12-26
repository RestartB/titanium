from typing import TYPE_CHECKING

from discord.ext import commands, tasks
from sqlalchemy import func, select

from lib.metrics import (
    guild_config_amounts,
    mod_case_amounts,
    scheduled_task_amounts,
)
from lib.sql.sql import GuildSettings, ModCase, ScheduledTask, get_session

if TYPE_CHECKING:
    from main import TitaniumBot


class PrometheusCog(commands.Cog):
    """Automatic task and event handlers to update some prometheus stats"""

    def __init__(self, bot: TitaniumBot) -> None:
        self.bot = bot

    async def cog_load(self) -> None:
        # Start tasks
        self.counter_update.start()

    async def cog_unload(self) -> None:
        # Stop tasks on unload
        self.counter_update.cancel()

    # Prometheus update task
    @tasks.loop(minutes=1)
    async def counter_update(self) -> None:
        await self.bot.wait_until_ready()

        async with get_session() as session:
            scheduled_task_amounts.set(
                (await session.execute(select(func.count()).select_from(ScheduledTask))).scalar()
                or 0
            )
            mod_case_amounts.set(
                (await session.execute(select(func.count()).select_from(ModCase))).scalar() or 0
            )
            guild_config_amounts.set(
                (await session.execute(select(func.count()).select_from(GuildSettings))).scalar()
                or 0
            )


async def setup(bot: TitaniumBot):
    await bot.add_cog(PrometheusCog(bot))

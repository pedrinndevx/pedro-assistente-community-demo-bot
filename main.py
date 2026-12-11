import asyncio
import logging
import os

import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
TEST_GUILD_ID = os.getenv("TEST_GUILD_ID", "").strip()


class PedroAssistente(commands.Bot):
    async def setup_hook(self) -> None:
        for extension in ("cogs.general", "cogs.tickets", "cogs.giveaways"):
            await self.load_extension(extension)

        if TEST_GUILD_ID:
            test_guild = discord.Object(id=int(TEST_GUILD_ID))
            self.tree.copy_global_to(guild=test_guild)
            synced = await self.tree.sync(guild=test_guild)
            logging.info("Sincronizei %s comando(s) no servidor de testes %s", len(synced), TEST_GUILD_ID)
        else:
            synced = await self.tree.sync()
            logging.info("Sincronizei %s comando(s) global(is)", len(synced))


intents = discord.Intents.default()
bot = PedroAssistente(command_prefix="?", intents=intents)


@bot.event
async def on_ready() -> None:
    if bot.user:
        logging.info("Pedro Assistente Community Demo conectado como %s (%s)", bot.user, bot.user.id)


async def run_bot() -> None:
    if not TOKEN:
        raise RuntimeError("DISCORD_TOKEN não foi definido. Copie .env.example para .env e informe o token do bot.")
    async with bot:
        await bot.start(TOKEN)


if __name__ == "__main__":
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        asyncio.run(run_bot())
    except KeyboardInterrupt:
        logging.info("Bot encerrado pelo usuário")

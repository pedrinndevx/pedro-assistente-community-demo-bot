import discord
from discord import app_commands
from discord.ext import commands


class GeneralCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="ping", description="Mostra o tempo de resposta do bot.")
    async def ping(self, interaction: discord.Interaction) -> None:
        latency_ms = round(self.bot.latency * 1000)
        await interaction.response.send_message(f"🏓 Pong! Latência: **{latency_ms} ms**.", ephemeral=True)

    @app_commands.command(name="sobre", description="Mostra o que esta versão de demonstração faz.")
    async def about(self, interaction: discord.Interaction) -> None:
        embed = discord.Embed(
            title="Pedro Assistente · Community Demo",
            description=(
                "Uma edição pública para testar fluxos do Discord em um servidor de testes.\n\n"
                "Use `/setup-demo` para publicar o painel de tickets e `/sorteio` para experimentar os sorteios."
            ),
            color=discord.Color.from_rgb(167, 139, 250),
        )
        embed.add_field(name="Tickets", value="Canais privados criados por um formulário de solicitação.", inline=True)
        embed.add_field(name="Sorteios", value="Botões de entrada e saída, contagem de participantes e resultado automático.", inline=True)
        embed.set_footer(text="Community Demo · versão independente do bot de produção")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(name="info-servidor", description="Mostra informações básicas deste servidor.")
    @app_commands.guild_only()
    async def server_info(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if guild is None:
            await interaction.response.send_message("Use este comando dentro de um servidor.", ephemeral=True)
            return
        embed = discord.Embed(title=guild.name, color=discord.Color.from_rgb(103, 232, 249))
        embed.add_field(name="Membros", value=str(guild.member_count or "Desconhecido"), inline=True)
        embed.add_field(name="Canais", value=str(len(guild.channels)), inline=True)
        if guild.icon:
            embed.set_thumbnail(url=guild.icon.url)
        await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(GeneralCog(bot))

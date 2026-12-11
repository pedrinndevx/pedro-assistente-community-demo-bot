import logging
import random
import time

import discord
from discord import app_commands
from discord.ext import commands, tasks

from core.storage import DATA, save_data

ACCENT = discord.Color.from_rgb(103, 232, 249)


def build_giveaway_embed(record: dict, *, ended: bool = False) -> discord.Embed:
    embed = discord.Embed(
        title=f"🎉 {record['prize'][:240]}",
        description=record.get("description") or "Entre pelo botão abaixo. Você pode sair quando quiser.",
        color=discord.Color.dark_grey() if ended else ACCENT,
    )
    embed.add_field(name="Vagas de ganhador", value=str(record["winner_count"]), inline=True)
    embed.add_field(name="Participantes", value=str(len(set(record.get("participants", [])))), inline=True)
    ends_at = int(record["ends_at"])
    embed.add_field(
        name="Encerrado" if ended else "Tempo restante",
        value=f"<t:{ends_at}:{'F' if ended else 'R'}>",
        inline=False,
    )
    if record.get("requirement"):
        embed.add_field(
            name="Observação do organizador",
            value=f"{record['requirement']}\nEsta observação é informativa e não é verificada automaticamente.",
            inline=False,
        )
    if ended:
        winners = record.get("winner_ids", [])
        result = ", ".join(f"<@{user_id}>" for user_id in winners) if winners else "Ninguém participou."
        embed.add_field(name="Resultado", value=result, inline=False)
    embed.set_footer(text="Pedro Assistente · Community Demo")
    return embed


class GiveawayView(discord.ui.View):
    def __init__(self, cog: "GiveawayCog", *, disabled: bool = False):
        super().__init__(timeout=None)
        self.cog = cog
        join = discord.ui.Button(
            label="Participar",
            style=discord.ButtonStyle.success,
            emoji="🎉",
            custom_id="pedro_demo:giveaway:join",
            disabled=disabled,
        )
        leave = discord.ui.Button(
            label="Sair do sorteio",
            style=discord.ButtonStyle.secondary,
            emoji="↩️",
            custom_id="pedro_demo:giveaway:leave",
            disabled=disabled,
        )

        async def join_callback(interaction: discord.Interaction) -> None:
            if interaction.message:
                await self.cog.change_entry(interaction, interaction.message.id, join=True)

        async def leave_callback(interaction: discord.Interaction) -> None:
            if interaction.message:
                await self.cog.change_entry(interaction, interaction.message.id, join=False)

        join.callback = join_callback
        leave.callback = leave_callback
        self.add_item(join)
        self.add_item(leave)


class GiveawayCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self) -> None:
        self.bot.add_view(GiveawayView(self))
        if not self.expiry_loop.is_running():
            self.expiry_loop.start()

    async def cog_unload(self) -> None:
        self.expiry_loop.cancel()

    async def change_entry(self, interaction: discord.Interaction, message_id: int, *, join: bool) -> None:
        record = DATA.setdefault("giveaways", {}).get(str(message_id))
        if not record or record.get("state") != "active" or time.time() >= float(record.get("ends_at", 0)):
            await interaction.response.send_message("Este sorteio terminou ou os dados da publicação não estão disponíveis.", ephemeral=True)
            return
        if interaction.user.bot:
            await interaction.response.send_message("Contas de bot não podem participar.", ephemeral=True)
            return
        if not interaction.message:
            await interaction.response.send_message("Não encontrei a publicação do sorteio.", ephemeral=True)
            return

        participants = record.setdefault("participants", [])
        user_id = str(interaction.user.id)
        if join and user_id in participants:
            await interaction.response.send_message("Você já está participando.", ephemeral=True)
            return
        if not join and user_id not in participants:
            await interaction.response.send_message("Você não está inscrito neste sorteio.", ephemeral=True)
            return

        if join:
            participants.append(user_id)
            reply = "Inscrição confirmada. Boa sorte!"
        else:
            participants.remove(user_id)
            reply = "Você saiu do sorteio."
        save_data()
        await interaction.response.defer(ephemeral=True, thinking=False)
        try:
            await interaction.message.edit(
                embed=build_giveaway_embed(record),
                view=GiveawayView(self),
            )
            await interaction.followup.send(reply, ephemeral=True)
        except discord.Forbidden:
            await interaction.followup.send("Salvei sua inscrição, mas não consegui atualizar o painel. Confira **Gerenciar mensagens** e **Incorporar links**.", ephemeral=True)
        except discord.HTTPException as error:
            logging.exception("Não consegui atualizar o painel do sorteio %s", message_id)
            await interaction.followup.send(f"Sua inscrição foi salva, mas o Discord recusou a atualização do painel (HTTP {error.status}).", ephemeral=True)

    async def publish_result(self, message_id: str, record: dict) -> None:
        guild = self.bot.get_guild(int(record.get("guild_id", 0)))
        channel = guild.get_channel(int(record.get("channel_id", 0))) if guild else None
        if not isinstance(channel, discord.TextChannel):
            return
        try:
            message = await channel.fetch_message(int(message_id))
            await message.edit(embed=build_giveaway_embed(record, ended=True), view=GiveawayView(self, disabled=True))
            if not record.get("result_message_sent"):
                winner_ids = record.get("winner_ids", [])
                mentions = ", ".join(f"<@{user_id}>" for user_id in winner_ids) if winner_ids else "Ninguém ganhou desta vez porque não houve participantes."
                await channel.send(f"🎊 Sorteio encerrado: **{record['prize']}**\n{mentions}")
                record["result_message_sent"] = True
                save_data()
        except discord.NotFound:
            record["result_message_sent"] = True
            save_data()
            logging.warning("A publicação do sorteio %s foi apagada antes do resultado", message_id)
        except discord.HTTPException:
            logging.exception("Não consegui publicar o resultado do sorteio %s; vou tentar novamente", message_id)

    @tasks.loop(seconds=30)
    async def expiry_loop(self) -> None:
        now = time.time()
        for message_id, record in list(DATA.setdefault("giveaways", {}).items()):
            if record.get("state") == "active" and now >= float(record.get("ends_at", 0)):
                participants = list(dict.fromkeys(str(value) for value in record.get("participants", [])))
                record["state"] = "ended"
                record["winner_ids"] = random.sample(participants, min(len(participants), int(record.get("winner_count", 1))))
                record["result_message_sent"] = False
                save_data()
            if record.get("state") == "ended" and not record.get("result_message_sent", False):
                await self.publish_result(message_id, record)

    @expiry_loop.before_loop
    async def before_expiry_loop(self) -> None:
        await self.bot.wait_until_ready()

    @app_commands.command(name="sorteio", description="Cria um sorteio de demonstração no servidor.")
    @app_commands.rename(
        prize="premio",
        duration_minutes="duracao_minutos",
        winners="ganhadores",
        channel="canal",
        description="descricao",
        requirement="requisito",
    )
    @app_commands.describe(
        prize="Nome do prêmio",
        duration_minutes="Minutos até o sorteio dos ganhadores",
        winners="Quantidade de ganhadores",
        channel="Canal onde o sorteio será publicado",
        description="Detalhes opcionais para os participantes",
        requirement="Observação opcional; não é verificada automaticamente",
    )
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.guild_only()
    async def create_giveaway(
        self,
        interaction: discord.Interaction,
        prize: str,
        duration_minutes: app_commands.Range[int, 1, 10080],
        winners: app_commands.Range[int, 1, 10] = 1,
        channel: discord.TextChannel | None = None,
        description: str | None = None,
        requirement: str | None = None,
    ) -> None:
        guild = interaction.guild
        target_channel = channel or interaction.channel
        if guild is None or not isinstance(target_channel, discord.TextChannel):
            await interaction.response.send_message("Escolha um canal de texto deste servidor.", ephemeral=True)
            return
        if guild.me is None:
            await interaction.response.send_message("Não consegui verificar as permissões do bot neste servidor.", ephemeral=True)
            return
        perms = target_channel.permissions_for(guild.me)
        if not perms.view_channel or not perms.send_messages or not perms.embed_links:
            await interaction.response.send_message(
                f"No canal {target_channel.mention}, libere **Ver canal**, **Enviar mensagens** e **Incorporar links** para o bot.",
                ephemeral=True,
            )
            return
        if len(prize.strip()) < 2 or len(prize) > 180:
            await interaction.response.send_message("O nome do prêmio precisa ter entre 2 e 180 caracteres.", ephemeral=True)
            return
        if description and len(description) > 900:
            await interaction.response.send_message("A descrição pode ter até 900 caracteres.", ephemeral=True)
            return
        if requirement and len(requirement) > 300:
            await interaction.response.send_message("A observação pode ter até 300 caracteres.", ephemeral=True)
            return

        ends_at = time.time() + int(duration_minutes) * 60
        record = {
            "guild_id": guild.id,
            "channel_id": target_channel.id,
            "prize": prize.strip(),
            "description": str(description or "").strip(),
            "requirement": str(requirement or "").strip(),
            "winner_count": int(winners),
            "participants": [],
            "ends_at": ends_at,
            "state": "active",
            "result_message_sent": False,
        }
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            message = await target_channel.send(embed=build_giveaway_embed(record), view=GiveawayView(self))
        except discord.Forbidden:
            await interaction.followup.send("O Discord bloqueou a publicação. Confira o acesso ao canal e as permissões **Enviar mensagens** e **Incorporar links**.", ephemeral=True)
            return
        except discord.HTTPException as error:
            await interaction.followup.send(f"O Discord recusou a publicação do sorteio (HTTP {error.status}).", ephemeral=True)
            return
        message_id = str(message.id)
        DATA.setdefault("giveaways", {})[message_id] = record
        storage_ok = save_data()
        persistence_note = "" if storage_ok else " O painel funciona nesta sessão, mas não consegui salvar os dados para preservar o sorteio após reiniciar."
        await interaction.followup.send(
            f"Sorteio publicado em {target_channel.mention}. Termina <t:{int(ends_at)}:R>. ID da publicação: `{message.id}`.{persistence_note}",
            ephemeral=True,
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(GiveawayCog(bot))

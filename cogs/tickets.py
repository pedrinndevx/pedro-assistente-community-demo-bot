import re
import time

import discord
from discord import app_commands
from discord.ext import commands

from core.storage import DATA, save_data

ACCENT = discord.Color.from_rgb(167, 139, 250)
TICKET_CATEGORY_NAME = "ATENDIMENTOS · DEMO"
ARCHIVE_CATEGORY_NAME = "ARQUIVADOS · DEMO"


def ticket_owner_id(channel: discord.TextChannel) -> int | None:
    match = re.search(r"(?:^|;)owner=(\d+)(?:;|$)", channel.topic or "")
    return int(match.group(1)) if match else None


def ticket_state(channel: discord.TextChannel) -> str | None:
    match = re.search(r"(?:^|;)state=([a-z]+)(?:;|$)", channel.topic or "")
    return match.group(1) if match else None


def is_staff(member: discord.Member, guild_id: int) -> bool:
    role_id = DATA.get("settings", {}).get(str(guild_id), {}).get("staff_role_id")
    return bool(role_id and any(role.id == int(role_id) for role in member.roles))


class TicketRequestModal(discord.ui.Modal):
    def __init__(self, cog: "TicketCog"):
        super().__init__(title="Abrir solicitação de teste")
        self.cog = cog
        self.subject = discord.ui.TextInput(
            label="Com o que você precisa de ajuda?",
            placeholder="Exemplo: uma dúvida sobre um projeto",
            min_length=3,
            max_length=80,
        )
        self.details = discord.ui.TextInput(
            label="Conte alguns detalhes",
            placeholder="Descreva o pedido para dar contexto à equipe.",
            style=discord.TextStyle.paragraph,
            min_length=10,
            max_length=900,
        )
        self.add_item(self.subject)
        self.add_item(self.details)

    async def on_submit(self, interaction: discord.Interaction) -> None:
        await self.cog.create_ticket(interaction, self.subject.value.strip(), self.details.value.strip())


class TicketPanelView(discord.ui.View):
    def __init__(self, cog: "TicketCog"):
        super().__init__(timeout=None)
        self.cog = cog
        button = discord.ui.Button(
            label="Abrir atendimento",
            style=discord.ButtonStyle.primary,
            emoji="🎫",
            custom_id="pedro_demo:ticket:open",
        )
        button.callback = self.open_ticket
        self.add_item(button)

    async def open_ticket(self, interaction: discord.Interaction) -> None:
        if interaction.guild is None:
            await interaction.response.send_message("Use este botão dentro de um servidor.", ephemeral=True)
            return
        settings = DATA.get("settings", {}).get(str(interaction.guild.id), {})
        if not settings.get("ticket_category_id") or not settings.get("staff_role_id"):
            await interaction.response.send_message("Um administrador precisa executar `/setup-demo` primeiro.", ephemeral=True)
            return
        await interaction.response.send_modal(TicketRequestModal(self.cog))


class TicketControlView(discord.ui.View):
    def __init__(self, cog: "TicketCog", *, disabled: bool = False):
        super().__init__(timeout=None)
        self.cog = cog
        claim = discord.ui.Button(
            label="Assumir atendimento",
            style=discord.ButtonStyle.secondary,
            emoji="🙋",
            custom_id="pedro_demo:ticket:claim",
            disabled=disabled,
        )
        close = discord.ui.Button(
            label="Fechar atendimento",
            style=discord.ButtonStyle.danger,
            emoji="🔒",
            custom_id="pedro_demo:ticket:close",
            disabled=disabled,
        )
        claim.callback = self.claim_ticket
        close.callback = self.close_ticket
        self.add_item(claim)
        self.add_item(close)

    async def claim_ticket(self, interaction: discord.Interaction) -> None:
        await self.cog.claim_ticket(interaction)

    async def close_ticket(self, interaction: discord.Interaction) -> None:
        await self.cog.close_ticket(interaction)


class TicketCog(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.panel_view = TicketPanelView(self)
        self.control_view = TicketControlView(self)

    async def cog_load(self) -> None:
        self.bot.add_view(self.panel_view)
        self.bot.add_view(self.control_view)

    async def create_ticket(self, interaction: discord.Interaction, subject: str, details: str) -> None:
        guild = interaction.guild
        member = interaction.user
        if guild is None or not isinstance(member, discord.Member):
            await interaction.response.send_message("A solicitação precisa ser feita dentro do servidor.", ephemeral=True)
            return
        settings = DATA.get("settings", {}).get(str(guild.id), {})
        category = guild.get_channel(int(settings.get("ticket_category_id", 0)))
        staff_role = guild.get_role(int(settings.get("staff_role_id", 0)))
        if not isinstance(category, discord.CategoryChannel) or staff_role is None:
            await interaction.response.send_message("A configuração dos tickets está incompleta. Peça a um administrador para executar `/setup-demo` novamente.", ephemeral=True)
            return
        existing = next(
            (
                channel for channel in guild.text_channels
                if ticket_owner_id(channel) == member.id and ticket_state(channel) == "open"
            ),
            None,
        )
        if existing:
            await interaction.response.send_message(f"Você já tem um atendimento aberto: {existing.mention}", ephemeral=True)
            return
        if guild.me is None:
            await interaction.response.send_message("Não consegui validar as permissões do bot no servidor.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True, thinking=True)
        safe_name = re.sub(r"[^a-z0-9-]+", "-", member.name.lower()).strip("-")[:35] or "member"
        channel_name = f"ticket-{safe_name}-{str(member.id)[-4:]}"
        overwrites: dict[discord.Role | discord.Member, discord.PermissionOverwrite] = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            staff_role: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            member: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, attach_files=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, manage_channels=True),
        }
        ticket_channel: discord.TextChannel | None = None
        try:
            ticket_channel = await guild.create_text_channel(
                channel_name,
                category=category,
                overwrites=overwrites,
                topic=f"owner={member.id};state=open;created={int(time.time())}",
                reason="Atendimento aberto pelo painel demo do Pedro Assistente",
            )
            embed = discord.Embed(
                title=f"🎫 {subject[:250]}",
                description=details[:4000],
                color=ACCENT,
            )
            embed.add_field(name="Solicitante", value=member.mention, inline=True)
            embed.add_field(name="Status", value="🟢 Aberto", inline=True)
            embed.set_footer(text="Pedro Assistente · Community Demo")
            await ticket_channel.send(
                content=f"{member.mention} · {staff_role.mention}",
                embed=embed,
                view=self.control_view,
                allowed_mentions=discord.AllowedMentions(users=[member], roles=[staff_role]),
            )
        except discord.Forbidden:
            if ticket_channel is not None:
                try:
                    await ticket_channel.delete(reason="Rollback: ticket message could not be sent")
                except discord.HTTPException:
                    pass
            await interaction.followup.send(
                "Não consegui criar o atendimento privado. Libere **Gerenciar canais**, **Ver canais**, **Enviar mensagens** e a permissão para editar permissões de canais; deixe o cargo do bot acima do cargo da equipe.",
                ephemeral=True,
            )
            return
        except discord.HTTPException as error:
            if ticket_channel is not None:
                try:
                    await ticket_channel.delete(reason="Rollback: ticket setup failed")
                except discord.HTTPException:
                    pass
            await interaction.followup.send(f"O Discord recusou a criação do atendimento (HTTP {error.status}). Confira as permissões do bot e tente novamente.", ephemeral=True)
            return

        assert ticket_channel is not None
        await interaction.followup.send(f"Seu atendimento privado está pronto: {ticket_channel.mention}", ephemeral=True)

    async def claim_ticket(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        channel = interaction.channel
        if guild is None or not isinstance(channel, discord.TextChannel) or not isinstance(interaction.user, discord.Member):
            await interaction.response.send_message("Este controle só funciona dentro de um atendimento.", ephemeral=True)
            return
        if not is_staff(interaction.user, guild.id):
            await interaction.response.send_message("Somente o cargo configurado da equipe pode assumir este atendimento.", ephemeral=True)
            return
        if ticket_state(channel) != "open":
            await interaction.response.send_message("Este atendimento já foi encerrado.", ephemeral=True)
            return
        topic = re.sub(r";?claimed_by=\d+", "", channel.topic or "").rstrip(";")
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            await channel.edit(topic=f"{topic};claimed_by={interaction.user.id}", reason="Atendimento assumido pela equipe")
            await channel.send(f"🙋 {interaction.user.mention} assumiu este atendimento.")
        except discord.Forbidden:
            await interaction.followup.send("Não consegui atualizar o atendimento. Confira **Gerenciar canais** e **Enviar mensagens**.", ephemeral=True)
            return
        except discord.HTTPException as error:
            await interaction.followup.send(f"O Discord recusou a atualização (HTTP {error.status}).", ephemeral=True)
            return
        await interaction.followup.send("Atendimento assumido.", ephemeral=True)

    async def close_ticket(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        channel = interaction.channel
        if guild is None or not isinstance(channel, discord.TextChannel):
            await interaction.response.send_message("Este controle só funciona dentro de um atendimento.", ephemeral=True)
            return
        owner_id = ticket_owner_id(channel)
        if owner_id is None:
            await interaction.response.send_message("Este canal não é um atendimento de demonstração.", ephemeral=True)
            return
        is_owner = interaction.user.id == owner_id
        is_team = isinstance(interaction.user, discord.Member) and is_staff(interaction.user, guild.id)
        if not is_owner and not is_team:
            await interaction.response.send_message("Somente o solicitante ou a equipe podem encerrar este atendimento.", ephemeral=True)
            return
        if ticket_state(channel) != "open":
            await interaction.response.send_message("Este atendimento já foi encerrado.", ephemeral=True)
            return
        settings = DATA.get("settings", {}).get(str(guild.id), {})
        archive = guild.get_channel(int(settings.get("archive_category_id", 0)))
        if not isinstance(archive, discord.CategoryChannel):
            await interaction.response.send_message("A categoria de arquivamento não existe. Execute `/setup-demo` novamente.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True, thinking=True)
        topic = re.sub(r";?state=[a-z]+", "", channel.topic or "").rstrip(";")
        try:
            await channel.send(f"🔒 Atendimento encerrado por {interaction.user.mention}.")
            await channel.edit(
                category=archive,
                sync_permissions=True,
                topic=f"{topic};state=closed;closed={int(time.time())}",
                reason="Atendimento de demonstração encerrado",
            )
            if interaction.message:
                await interaction.message.edit(view=TicketControlView(self, disabled=True))
        except discord.Forbidden:
            await interaction.followup.send("Não consegui arquivar o atendimento. Confira **Gerenciar canais** e as permissões da categoria de arquivados.", ephemeral=True)
            return
        except discord.HTTPException as error:
            await interaction.followup.send(f"O Discord recusou o arquivamento (HTTP {error.status}). O canal pode continuar aberto; confira a categoria e tente novamente.", ephemeral=True)
            return
        await interaction.followup.send("Atendimento encerrado e movido para a categoria privada de arquivados.", ephemeral=True)

    @app_commands.command(name="setup-demo", description="Cria categorias privadas de tickets e publica o painel demo.")
    @app_commands.rename(channel="canal", staff_role="equipe")
    @app_commands.describe(channel="Canal público onde o painel será enviado", staff_role="Cargo que pode ver e gerenciar os atendimentos")
    @app_commands.checks.has_permissions(manage_guild=True)
    @app_commands.guild_only()
    async def setup_demo(self, interaction: discord.Interaction, channel: discord.TextChannel, staff_role: discord.Role) -> None:
        guild = interaction.guild
        if guild is None or guild.me is None:
            await interaction.response.send_message("Use este comando dentro de um servidor.", ephemeral=True)
            return
        if staff_role.is_default() or staff_role.managed:
            await interaction.response.send_message("Escolha um cargo normal de equipe, não @everyone ou um cargo gerenciado por integração.", ephemeral=True)
            return
        channel_perms = channel.permissions_for(guild.me)
        if not channel_perms.view_channel or not channel_perms.send_messages or not channel_perms.embed_links:
            await interaction.response.send_message("No canal do painel, libere **Ver canal**, **Enviar mensagens** e **Incorporar links** para o bot.", ephemeral=True)
            return

        await interaction.response.defer(ephemeral=True, thinking=True)
        base_overwrites = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            staff_role: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, read_message_history=True, manage_channels=True),
        }
        try:
            ticket_category = discord.utils.get(guild.categories, name=TICKET_CATEGORY_NAME)
            if ticket_category is None:
                ticket_category = await guild.create_category(
                    TICKET_CATEGORY_NAME,
                    overwrites=base_overwrites,
                    reason="Configuração do painel demo do Pedro Assistente",
                )
            else:
                await ticket_category.edit(overwrites=base_overwrites, reason="Atualizando permissões da categoria demo")
            archive_category = discord.utils.get(guild.categories, name=ARCHIVE_CATEGORY_NAME)
            if archive_category is None:
                archive_category = await guild.create_category(
                    ARCHIVE_CATEGORY_NAME,
                    overwrites=base_overwrites,
                    reason="Configuração do arquivo demo do Pedro Assistente",
                )
            else:
                await archive_category.edit(overwrites=base_overwrites, reason="Atualizando permissões do arquivo demo")

            settings = DATA.setdefault("settings", {}).setdefault(str(guild.id), {})
            settings.update({
                "ticket_category_id": ticket_category.id,
                "archive_category_id": archive_category.id,
                "staff_role_id": staff_role.id,
                "panel_channel_id": channel.id,
            })
            storage_ok = save_data()

            embed = discord.Embed(
                title="📨 Community Demo · Central de atendimento",
                description=(
                    "Precisa de ajuda ou quer testar o fluxo de tickets? Abra uma solicitação privada pelo botão abaixo.\n\n"
                    "Um formulário curto pedirá o assunto e alguns detalhes."
                ),
                color=ACCENT,
            )
            embed.add_field(name="Privado por padrão", value="Só você e o cargo configurado da equipe podem ver o atendimento.", inline=True)
            embed.add_field(name="Servidor de testes", value="Este é um fluxo de demonstração. Você pode encerrar a solicitação quando quiser.", inline=True)
            embed.set_footer(text="Pedro Assistente · Community Demo")
            panel_message = None
            previous_id = settings.get("panel_message_id")
            if previous_id and int(settings.get("panel_channel_id", 0)) == channel.id:
                try:
                    panel_message = await channel.fetch_message(int(previous_id))
                except discord.NotFound:
                    panel_message = None
            if panel_message:
                await panel_message.edit(embed=embed, view=self.panel_view)
            else:
                panel_message = await channel.send(embed=embed, view=self.panel_view)
            settings["panel_message_id"] = panel_message.id
            storage_ok = save_data() and storage_ok
        except discord.Forbidden:
            await interaction.followup.send(
                "A configuração foi interrompida porque o Discord negou uma ação de canal. Libere **Gerenciar canais**, confira a posição do cargo do bot e as permissões do canal do painel.",
                ephemeral=True,
            )
            return
        except discord.HTTPException as error:
            await interaction.followup.send(f"O Discord recusou a configuração (HTTP {error.status}). Confira as permissões do bot e tente `/setup-demo` novamente.", ephemeral=True)
            return

        persistence_note = "" if storage_ok else " Não consegui salvar as configurações localmente; verifique a permissão de escrita no arquivo de dados."
        await interaction.followup.send(
            f"Painel demo publicado em {channel.mention}. As categorias privadas estão prontas. Cargo da equipe: {staff_role.mention}.{persistence_note}",
            ephemeral=True,
            allowed_mentions=discord.AllowedMentions.none(),
        )


async def setup(bot: commands.Bot) -> None:
    await bot.add_cog(TicketCog(bot))

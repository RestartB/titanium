import asyncio
import functools
import inspect
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from io import BytesIO
from textwrap import shorten
from typing import TYPE_CHECKING, ClassVar

import discord
from discord.utils import escape_markdown, format_dt, utcnow
from humanize.time import naturaldelta
from sqlalchemy import delete

from lib.embeds.mod_actions import banned, kicked, muted, unbanned, unmuted, warned
from lib.enums.automod import AutomodActionType
from lib.helpers.cache import get_or_fetch_member, get_or_fetch_user
from lib.helpers.log_error import log_error
from lib.helpers.shorten import shorten_preserve
from lib.sql.sql import (
    AnonymousPoll,
    AutomodAction,
    AutomodRule,
    AvailableWebhook,
    BouncerAction,
    BouncerRule,
    ModCase,
    get_session,
)

if TYPE_CHECKING:
    from discord.audit_logs import TargetType

    from main import TitaniumBot


@dataclass
class LoggingType:
    event: str
    name: str
    description: str
    category: str


# fmt: off
LOGGING_EVENTS = [
    LoggingType(event="app_command_perm_update", name="App Command Permissions Update", description="When an application command's permissions are edited.", category="App Commands"),
    LoggingType(event="channel_create", name="Channel Created", description="When a new channel is created.", category="Channels"),
    LoggingType(event="channel_update", name="Channel Updated", description="When a channel is edited.", category="Channels"),
    LoggingType(event="channel_delete", name="Channel Deleted", description="When a channel is deleted.", category="Channels"),
    LoggingType(event="dc_automod_rule_create", name="Discord AutoMod Rule Created", description="When a new Discord AutoMod rule is created.", category="Discord AutoMod"),
    LoggingType(event="dc_automod_rule_update", name="Discord AutoMod Rule Updated", description="When a Discord AutoMod rule is edited.", category="Discord AutoMod"),
    LoggingType(event="dc_automod_rule_delete", name="Discord AutoMod Rule Deleted", description="When a Discord AutoMod rule is deleted.", category="Discord AutoMod"),
    LoggingType(event="guild_name_update", name="Guild Name Updated", description="When the server's name is changed.", category="Server Settings"),
    LoggingType(event="guild_afk_channel_update", name="Guild AFK Channel Updated", description="When the server's AFK channel is changed.", category="Server Settings"),
    LoggingType(event="guild_afk_timeout_update", name="Guild AFK Timeout Updated", description="When the server's AFK timeout is changed.", category="Server Settings"),
    LoggingType(event="guild_icon_update", name="Guild Icon Updated", description="When the guild's icon is changed.", category="Server Settings"),
    LoggingType(event="guild_features_update", name="Guild Features Updated", description="When the guild's features are updated.", category="Server Settings"),
    LoggingType(event="guild_emoji_create", name="Guild Emoji Created", description="When a new guild emoji is created.", category="Server Settings"),
    LoggingType(event="guild_emoji_update", name="Guild Emoji Updated", description="When a guild emoji is updated.", category="Server Settings"),
    LoggingType(event="guild_emoji_delete", name="Guild Emoji Deleted", description="When a guild emoji is deleted.", category="Server Settings"),
    LoggingType(event="guild_sticker_create", name="Guild Sticker Created", description="When a new guild sticker is created.", category="Server Settings"),
    LoggingType(event="guild_sticker_update", name="Guild Sticker Updated", description="When a guild sticker is updated.", category="Server Settings"),
    LoggingType(event="guild_sticker_delete", name="Guild Sticker Deleted", description="When a guild sticker is deleted.", category="Server Settings"),
    LoggingType(event="guild_invite_create", name="Guild Invite Created", description="When a server invite is created.", category="Server Settings"),
    LoggingType(event="guild_invite_delete", name="Guild Invite Deleted", description="When a server invite is deleted.", category="Server Settings"),
    LoggingType(event="member_join", name="Member Joined", description="When a new member joins the server.", category="Members"),
    LoggingType(event="member_leave", name="Member Left", description="When a member leaves the server.", category="Members"),
    LoggingType(event="member_nickname_update", name="Member Nickname Updated", description="When a user changes their server nickname.", category="Members"),
    LoggingType(event="member_roles_update", name="Member Roles Updated", description="When a user's assigned roles changes.", category="Members"),
    LoggingType(event="member_user_pfp_update", name="Member PFP Updated", description="When a user updates their PFP. Use with caution as this can be quite a spammy event.", category="Members"),
    LoggingType(event="member_server_pfp_update", name="Member Server PFP Updated", description="When a user updates their server PFP.", category="Members"),
    LoggingType(event="member_ban", name="Member Banned", description="When a user is banned from the server.", category="Members"),
    LoggingType(event="member_unban", name="Member Unbanned", description="When a user is unbanned from the server.", category="Members"),
    LoggingType(event="member_kick", name="Member Kicked", description="When a user is kicked from the server.", category="Members"),
    LoggingType(event="member_timeout", name="Member Timed Out", description="When a user is timed out.", category="Members"),
    LoggingType(event="member_untimeout", name="Member Timeout Removed", description="When a user's timeout is removed.", category="Members"),
    LoggingType(event="message_edit", name="Message Edited", description="When a message is edited.", category="Messages"),
    LoggingType(event="message_delete", name="Message Deleted", description="When a message is deleted.", category="Messages"),
    LoggingType(event="message_bulk_delete", name="Message Bulk Deleted", description="When multiple messages are deleted, normally by the purge feature.", category="Messages"),
    LoggingType(event="poll_create", name="Poll Created", description="When a new poll is created.", category="Polls"),
    LoggingType(event="poll_delete", name="Poll Deleted", description="When a poll is deleted.", category="Polls"),
    LoggingType(event="reaction_clear", name="Reactions Cleared", description="When all reactions on a message are cleared.", category="Reactions"),
    LoggingType(event="reaction_clear_emoji", name="Reaction Cleared (Emoji)", description="When a specific reaction on a message is cleared.", category="Reactions"),
    LoggingType(event="role_create", name="Role Created", description="When a new role is created.", category="Roles"),
    LoggingType(event="role_update", name="Role Updated", description="When a role is edited.", category="Roles"),
    LoggingType(event="role_delete", name="Role Deleted", description="When a role is deleted.", category="Roles"),
    LoggingType(event="scheduled_event_create", name="Scheduled Event Created", description="When a new scheduled event is created.", category="Scheduled Events"),
    LoggingType(event="scheduled_event_update", name="Scheduled Event Updated", description="When a scheduled event is edited.", category="Scheduled Events"),
    LoggingType(event="scheduled_event_delete", name="Scheduled Event Deleted", description="When a scheduled event is deleted.", category="Scheduled Events"),
    LoggingType(event="soundboard_sound_create", name="Soundboard Sound Created", description="When a new soundboard sound is created.", category="Soundboard"),
    LoggingType(event="soundboard_sound_update", name="Soundboard Sound Updated", description="When a soundboard sound is edited.", category="Soundboard"),
    LoggingType(event="soundboard_sound_delete", name="Soundboard Sound Deleted", description="When a soundboard sound is deleted.", category="Soundboard"),
    LoggingType(event="stage_instance_create", name="Stage Instance Started", description="When a user starts a stage instance.", category="Stage Instances"),
    LoggingType(event="stage_instance_update", name="Stage Instance Updated", description="When a stage instance is edited.", category="Stage Instances"),
    LoggingType(event="stage_instance_delete", name="Stage Instance Finished", description="When a user finishes a stage instance.", category="Stage Instances"),
    LoggingType(event="thread_create", name="Thread Created", description="When a user creates a new thread.", category="Threads"),
    LoggingType(event="thread_update", name="Thread Updated", description="When a user edits a thread.", category="Threads"),
    LoggingType(event="thread_delete", name="Thread Deleted", description="When a thread is deleted.", category="Threads"),
    LoggingType(event="voice_join", name="Voice Joined", description="When a user joins a voice channel.", category="Voice"),
    LoggingType(event="voice_leave", name="Voice Left", description="When a user leaves a voice channel.", category="Voice"),
    LoggingType(event="voice_move", name="Voice Moved", description="When a user moves / is moved to a different voice channel.", category="Voice"),
    LoggingType(event="voice_mute", name="Voice Muted", description="When a user is muted server wide by a moderator.", category="Voice"),
    LoggingType(event="voice_unmute", name="Voice Unmuted", description="When a user is unmuted server wide by a moderator.", category="Voice"),
    LoggingType(event="voice_deafen", name="Voice Deafened", description="When a user is deafened server wide by a moderator.", category="Voice"),
    LoggingType(event="voice_undeafen", name="Voice Undeafened", description="When a user is undeafened server wide by a moderator.", category="Voice"),
    LoggingType(event="webhook_create", name="Webhook Created", description="When a webhook is created.", category="Webhooks"),
    LoggingType(event="webhook_name_update", name="Webhook Name Updated", description="When a webhook's name is updated.", category="Webhooks"),
    LoggingType(event="webhook_icon_update", name="Webhook Icon Updated", description="When a webhook's icon is updated.", category="Webhooks"),
    LoggingType(event="webhook_channel_update", name="Webhook Channel Updated", description="When a webhook's channel is updated.", category="Webhooks"),
    LoggingType(event="webhook_delete", name="Webhook Deleted", description="When a webhook is deleted.", category="Webhooks"),
    LoggingType(event="titanium_warn", name="Titanium Warn", description="When a user is warned using Titanium.", category="Titanium"),
    LoggingType(event="titanium_mute", name="Titanium Mute", description="When a user is muted using Titanium.", category="Titanium"),
    LoggingType(event="titanium_unmute", name="Titanium Unmute", description="When a user is unmuted using Titanium.", category="Titanium"),
    LoggingType(event="titanium_kick", name="Titanium Kick", description="When a user is kicked using Titanium.", category="Titanium"),
    LoggingType(event="titanium_ban", name="Titanium Ban", description="When a user is banned using Titanium.", category="Titanium"),
    LoggingType(event="titanium_unban", name="Titanium Unban", description="When a user is unbanned using Titanium.", category="Titanium"),
    LoggingType(event="titanium_case_delete", name="Titanium Case Deleted", description="When a moderator deletes a Titanium case.", category="Titanium"),
    LoggingType(event="titanium_case_comment", name="Titanium Case Commented", description="When a moderator comments on a Titanium case.", category="Titanium"),
    LoggingType(event="titanium_automod_trigger", name="Titanium AutoMod Triggered", description="When a message triggers a Titanium AutoMod rule.", category="Titanium"),
    LoggingType(event="titanium_bouncer_trigger", name="Titanium Bouncer Triggered", description="When a user triggers a Titanium Bouncer rule.", category="Titanium"),
    LoggingType(event="titanium_confession", name="Titanium Confession Posted", description="When a confession is posted using the confessions feature.", category="Titanium"),
    LoggingType(event="titanium_anon_poll", name="Titanium Anonymous Poll Created", description="When a user creates an anonymous poll using the confessions feature.", category="Titanium")
]
# fmt: on
LOGGING_EVENT_MAP = {event.event: event for event in LOGGING_EVENTS}


class UserIgnoredException(Exception):
    pass


# adapted from https://stackoverflow.com/a/24025335
def suppress_ignored(func):
    @functools.wraps(func)
    async def wrapper(*args, **kwargs):
        try:
            return await func(*args, **kwargs)
        except UserIgnoredException:
            return None

    return wrapper


class Meta(type):
    def __new__(cls, name, bases, attrs):
        for attr_name, value in attrs.items():
            if inspect.iscoroutinefunction(value) and not attr_name.startswith("_"):
                attrs[attr_name] = suppress_ignored(value)

        return super().__new__(cls, name, bases, attrs)


class GuildLogger(metaclass=Meta):
    """Server logging class, used to log Discord events to server webhooks"""

    _channel_locks: ClassVar[dict[int, asyncio.Lock]] = {}

    def __init__(self, bot: TitaniumBot, guild: discord.Guild | discord.PartialInviteGuild):
        self.bot = bot
        self.guild = guild
        self.config = None
        self.logger: logging.Logger = logging.getLogger("guild_logger")

    async def _ensure_config(self) -> None:
        """Fetch and cache the guild config if not already loaded"""
        if self.config is None:
            self.config = await self.bot.fetch_guild_config(self.guild.id)

    def _exists_and_enabled(self, entry: str) -> bool:
        if not self.config or not self.config.logging_enabled or not self.config.logging_settings:
            self.logger.debug(f"Logging in {self.guild.id} is disabled")
            return False

        if not self.config.logging_settings.channels.get(entry):
            self.logger.debug(f"{entry} log type is disabled")
            return False

        self.logger.debug(f"{entry} log type is enabled")
        return True

    def _ignored_creator(
        self,
        member: discord.Member | discord.User | discord.ClientUser | int | None,
        member_id: int | None = None,
    ) -> None:
        if not self.config or not self.config.logging_settings:
            return

        # no member available, but user id available
        if (
            not member
            and member_id
            and member_id in self.config.logging_settings.ignored_creator_user_ids
        ):
            raise UserIgnoredException
        elif not member:
            return

        # only id is available
        if isinstance(member, int):
            if member in self.config.logging_settings.ignored_creator_user_ids:
                raise UserIgnoredException
            else:
                return

        # user or member, so only check id for now
        if member.id in self.config.logging_settings.ignored_creator_user_ids:
            raise UserIgnoredException

        # member, so check their roles
        if isinstance(member, discord.Member) and any(
            role.id in self.config.logging_settings.ignored_creator_role_ids
            for role in member.roles
        ):
            raise UserIgnoredException

    async def _ignored_target(
        self,
        member: discord.Member | discord.User | discord.ClientUser | int | None,
        member_id: int | None = None,
        resolve_member: bool = True,
    ) -> None:
        if not self.config or not self.config.logging_settings:
            return

        # no member available, but user id available
        if (
            not member
            and member_id
            and member_id in self.config.logging_settings.ignored_target_user_ids
        ):
            raise UserIgnoredException
        elif not member:
            return

        # convert client to member, and resolve member if enabled and required
        if isinstance(member, discord.ClientUser) and isinstance(self.guild, discord.Guild):
            member = self.guild.me
        elif (
            not isinstance(member, discord.Member)
            and isinstance(self.guild, discord.Guild)
            and resolve_member
        ):
            fetched_member = await get_or_fetch_member(
                self.bot, self.guild, (member if isinstance(member, int) else member.id)
            )
            if fetched_member:
                member = fetched_member

        # only id is available
        if isinstance(member, int):
            if member in self.config.logging_settings.ignored_target_user_ids:
                raise UserIgnoredException
            else:
                return

        # user or member, so only check id for now
        if member.id in self.config.logging_settings.ignored_target_user_ids:
            raise UserIgnoredException

        # member, so check their roles
        if isinstance(member, discord.Member) and any(
            role.id in self.config.logging_settings.ignored_target_role_ids for role in member.roles
        ):
            raise UserIgnoredException

    async def _find_webhook(self, channel_id: int | None) -> str | None:
        if not channel_id:
            return None

        if channel_id not in self._channel_locks:
            self._channel_locks[channel_id] = asyncio.Lock()

        async with self._channel_locks[channel_id]:
            if self.guild.id in self.bot.available_webhooks:
                for webhook in self.bot.available_webhooks[self.guild.id]:
                    if webhook.channel_id == channel_id:
                        self.logger.debug(
                            f"Found existing webhook for channel {channel_id} in guild {self.guild.id}"
                        )
                        return webhook.webhook_url

            # Get channel
            if isinstance(self.guild, discord.PartialInviteGuild):
                self.guild = await self.bot.fetch_guild(self.guild.id)

            channel = self.guild.get_channel(channel_id)
            if channel is None or isinstance(channel, discord.CategoryChannel):
                return None

            if not channel.permissions_for(self.guild.me).manage_webhooks:
                return None

            try:
                # Create a webhook
                webhook = await channel.create_webhook(
                    name="Managed by Titanium", reason="Created by Titanium for logging."
                )

                async with get_session() as session:
                    session.add(
                        AvailableWebhook(
                            guild_id=self.guild.id,
                            channel_id=channel.id,
                            webhook_url=webhook.url,
                        )
                    )

                await self.bot.refresh_guild_config_cache(self.guild.id)
                return webhook.url
            except discord.Forbidden as e:
                await log_error(
                    bot=self.bot,
                    module="Logging",
                    guild_id=self.guild.id,
                    error=f"Missing permissions to create webhook in channel #{channel.name} ({channel.id})",
                    details=e.text,
                    exc=e,
                )

                return None
            except discord.HTTPException as e:
                await log_error(
                    bot=self.bot,
                    module="Logging",
                    guild_id=self.guild.id,
                    error=f"Unknown Discord error while creating webhook in channel #{channel.name} ({channel.id})",
                    details=e.text,
                    exc=e,
                )

                return None

    async def _send_to_webhook(
        self,
        url: str | None,
        embed: discord.Embed | None = None,
        embeds: list[discord.Embed] | None = None,
        view: discord.ui.View | None = None,
        files: list[discord.File] | None = None,
    ) -> None:
        files = files or []

        if url is None:
            return

        if embed is None and embeds is None:
            raise ValueError("Either embed or embeds must be provided")

        try:
            logging.debug(f"Logging with {url}...")
            webhook = discord.Webhook.from_url(url, client=self.bot)

            if view:
                if embed:
                    await webhook.send(
                        username=self.bot.user.name if self.bot.user else "Titanium",
                        avatar_url=self.bot.user.display_avatar.url if self.bot.user else None,
                        embed=embed,
                        view=view,
                        files=files,
                    )
                elif embeds:
                    await webhook.send(
                        username=self.bot.user.name if self.bot.user else "Titanium",
                        avatar_url=self.bot.user.display_avatar.url if self.bot.user else None,
                        embeds=embeds,
                        view=view,
                        files=files,
                    )
            else:
                if embed:
                    await webhook.send(
                        username=self.bot.user.name if self.bot.user else "Titanium",
                        avatar_url=self.bot.user.display_avatar.url if self.bot.user else None,
                        embed=embed,
                        files=files,
                    )
                elif embeds:
                    await webhook.send(
                        username=self.bot.user.name if self.bot.user else "Titanium",
                        avatar_url=self.bot.user.display_avatar.url if self.bot.user else None,
                        embeds=embeds,
                        files=files,
                    )

            return
        except discord.NotFound as e:
            async with get_session() as session:
                await session.execute(
                    delete(AvailableWebhook).where(
                        AvailableWebhook.guild_id == self.guild.id,
                        AvailableWebhook.webhook_url == url,
                    )
                )

            await self.bot.refresh_guild_config_cache(self.guild.id)

            await log_error(
                bot=self.bot,
                module="Logging",
                guild_id=self.guild.id if self.guild else None,
                error="Failed to find logging webhook.",
                exc=e,
            )
        except discord.HTTPException as e:
            await log_error(
                bot=self.bot,
                module="Logging",
                guild_id=self.guild.id if self.guild else None,
                error="Failed to send logging message.",
                details=e.text,
                exc=e,
            )
        except Exception as e:
            await log_error(
                bot=self.bot,
                module="Logging",
                guild_id=self.guild.id if self.guild else None,
                error="Internal Titanium error occurred while sending logging message.",
                exc=e,
            )

    async def _get_audit_log_entry(
        self,
        action: discord.AuditLogAction,
        target: "TargetType" = None,
    ) -> discord.AuditLogEntry | None:
        # Get audit log
        if not isinstance(self.guild, discord.Guild):
            return None

        if not self.guild.me.guild_permissions.view_audit_log:
            return None

        # let discord catch up
        # this might not really be needed but it's good to have
        await asyncio.sleep(1)

        logs = self.guild.audit_logs(
            action=action, after=utcnow() - timedelta(seconds=5), oldest_first=False
        )

        async for entry in logs:
            if target and (entry.target is None or entry.target.id != target.id):
                continue
            return entry

        return None

    async def _add_user_footer(
        self,
        embed: discord.Embed,
        log: discord.AuditLogEntry | None = None,
        user_id: int | None = None,
    ) -> None:
        if not log or user_id:
            return

        # try to resolve to member if possible
        # if it's a user and a member isn't available, no need to worry about it
        user = log.user
        if not user and log.user_id:
            user = await get_or_fetch_member(self.bot, log.guild, log.user_id)
        elif isinstance(user, discord.User):
            member = await get_or_fetch_member(self.bot, log.guild, user.id)
            if member:
                user = member

        # check if target is ignored and apply footer
        if user:
            self._ignored_creator(user)
            embed.set_footer(text=f"@{user.name}", icon_url=user.display_avatar.url)

    async def app_command_perm_update(
        self, event: discord.RawAppCommandPermissionsUpdateEvent
    ) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("app_command_perm_update"):
            return

        if not isinstance(self.guild, discord.Guild):
            return

        app_user = await get_or_fetch_member(
            bot=self.bot, guild=self.guild, user_id=event.application_id, user_fallback=True
        )

        embed = discord.Embed(
            title="App Command Permission Updated",
            description=f"**App:** {f'{app_user.mention} (`{app_user.name}#{app_user.discriminator}`)' if app_user else f'<@{event.application_id}>'}\n"
            f"**App ID:** `{event.application_id}`\n"
            f"**Command ID:** `{event.target_id}`",
            colour=discord.Colour.yellow(),
            timestamp=discord.utils.utcnow(),
        )

        if app_user:
            embed.set_thumbnail(url=app_user.display_avatar)

        channel_changes: list[discord.app_commands.AppCommandPermissions] = []
        role_changes: list[discord.app_commands.AppCommandPermissions] = []
        user_changes: list[discord.app_commands.AppCommandPermissions] = []

        for change in event.permissions:
            if change.type == discord.AppCommandPermissionType.channel:
                channel_changes.append(change)
            elif change.type == discord.AppCommandPermissionType.role:
                role_changes.append(change)
            else:
                user_changes.append(change)

        # server id - 1 = all channels
        embed.add_field(
            name="Channel Perms",
            value="\n".join(
                str(self.bot.success_emoji if change.permission else self.bot.error_emoji)
                + f" {change.target.mention if not isinstance(change.target, (discord.Object, discord.app_commands.AllChannels)) else ('All Channels' if change.id == event.guild.id - 1 else f'`{change.id}`')}"
                for change in channel_changes
            )
            if channel_changes
            else f"{self.bot.info_emoji} No channels to display",
            inline=False,
        )

        embed.add_field(
            name="Role Perms",
            value="\n".join(
                str(self.bot.success_emoji if change.permission else self.bot.error_emoji)
                + f" {change.target.mention if not isinstance(change.target, (discord.Object, discord.app_commands.AllChannels)) else f'`{change.id}`'}"
                for change in role_changes
            )
            if role_changes
            else f"{self.bot.info_emoji} No roles to display",
            inline=False,
        )

        embed.add_field(
            name="User Perms",
            value="\n".join(
                str(self.bot.success_emoji if change.permission else self.bot.error_emoji)
                + f" {change.target.mention if not isinstance(change.target, (discord.Object, discord.app_commands.AllChannels)) else f'`{change.id}`'}"
                for change in user_changes
            )
            if user_changes
            else f"{self.bot.info_emoji} No users to display",
            inline=False,
        )

        log = await self._get_audit_log_entry(
            discord.AuditLogAction.app_command_permission_update,
            target=discord.Object(id=event.target_id),
        )
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("app_command_perm_update")
            ),
            embed,
        )

    async def automod_rule_create(self, rule: discord.AutoModRule) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("dc_automod_rule_create"):
            return

        if rule.enabled:
            status = f"{self.bot.success_emoji} Yes"
        else:
            status = f"{self.bot.error_emoji} No"

        embed = discord.Embed(
            title="AutoMod Rule Created",
            description=f"**Name:** `{rule.name}`\n**ID:** `{rule.id}`\n**Trigger Type:** `{str(rule.trigger.type).split('.')[-1].replace('_', ' ').capitalize()}`\n**Enabled:** {status}",
            colour=discord.Colour.green(),
            timestamp=discord.utils.utcnow(),
        )
        await self._add_user_footer(embed, user_id=rule.creator_id)

        if rule.actions:
            embed.add_field(
                name="Actions",
                value="`"
                + "`, `".join(
                    str(action.type).split(".")[-1].replace("_", " ").capitalize()
                    for action in rule.actions
                )
                + "`",
            )

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("dc_automod_rule_create")
            ),
            embed,
        )

    async def automod_rule_delete(self, rule: discord.AutoModRule) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("dc_automod_rule_delete"):
            return

        embed = discord.Embed(
            title="AutoMod Rule Deleted",
            description=f"**Name:** `{rule.name}`\n**ID:** `{rule.id}`\n**Trigger Type:** `{str(rule.trigger.type).split('.')[-1].replace('_', ' ').capitalize()}`",
            colour=discord.Colour.red(),
            timestamp=discord.utils.utcnow(),
        )

        if rule.actions:
            embed.add_field(
                name="Actions",
                value="`"
                + "`, `".join(
                    str(action.type).split(".")[-1].replace("_", " ").capitalize()
                    for action in rule.actions
                )
                + "`",
            )

        log = await self._get_audit_log_entry(
            discord.AuditLogAction.automod_rule_delete, target=rule
        )
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("dc_automod_rule_delete")
            ),
            embed,
        )

    async def automod_rule_update(self, rule: discord.AutoModRule) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("dc_automod_rule_update"):
            return

        if rule.enabled:
            status = f"{self.bot.success_emoji} Yes"
        else:
            status = f"{self.bot.error_emoji} No"

        embed = discord.Embed(
            title="AutoMod Rule Updated",
            description=f"**Name:** `{rule.name}`\n**ID:** `{rule.id}`\n**Trigger Type:** `{str(rule.trigger.type).split('.')[-1].replace('_', ' ').capitalize()}`\n**Enabled:** {status}",
            colour=discord.Colour.yellow(),
            timestamp=discord.utils.utcnow(),
        )

        if rule.actions:
            embed.add_field(
                name="Actions",
                value="`"
                + "`, `".join(
                    str(action.type).split(".")[-1].replace("_", " ").capitalize()
                    for action in rule.actions
                )
                + "`",
            )

        log = await self._get_audit_log_entry(
            discord.AuditLogAction.automod_rule_update, target=rule
        )
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("dc_automod_rule_update")
            ),
            embed,
        )

    async def channel_create(self, channel: discord.abc.GuildChannel) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("channel_create"):
            return

        embed = discord.Embed(
            title="Channel Created",
            description=f"**Name:** `#{channel.name}` ({channel.mention})\n**ID:** `{channel.id}`\n**Type:** `{str(channel.type).split('.')[-1].title()}`\n**Position:** `{channel.position}`",
            colour=discord.Colour.green(),
            timestamp=discord.utils.utcnow(),
        )

        log = await self._get_audit_log_entry(discord.AuditLogAction.channel_create, target=channel)
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("channel_create")),
            embed,
        )

    async def channel_delete(self, channel: discord.abc.GuildChannel) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("channel_delete"):
            return

        embed = discord.Embed(
            title="Channel Deleted",
            description=f"**Name:** `#{channel.name}`\n**ID:** `{channel.id}`\n**Type:** `{str(channel.type).split('.')[-1].title()}`",
            colour=discord.Colour.red(),
            timestamp=discord.utils.utcnow(),
        )

        log = await self._get_audit_log_entry(discord.AuditLogAction.channel_delete, target=channel)
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("channel_delete")),
            embed,
        )

    async def channel_update(
        self,
        before: discord.abc.GuildChannel,
        after: discord.abc.GuildChannel,
    ) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("channel_update"):
            return

        changes = []

        if before.name != after.name:
            changes.append(f"**Name:** `#{before.name}` ➔ `#{after.name}`")
        if len(before.overwrites) != len(after.overwrites):
            changes.append(
                f"**Permission Overwrites:** `{len(before.overwrites)} overwrites` ➔ `{len(after.overwrites)} overwrites`"
            )

        if not changes:
            return

        embed = discord.Embed(
            title="Channel Updated",
            description=f"**Name:** `#{after.name}` ({after.mention})\n**ID:** `{after.id}`\n\n"
            + "\n".join(changes),
            colour=discord.Colour.yellow(),
            timestamp=discord.utils.utcnow(),
        )

        log = await self._get_audit_log_entry(discord.AuditLogAction.channel_update, target=after)
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("channel_update")),
            embed,
        )

    async def guild_name_update(self, before: discord.Guild, after: discord.Guild) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("guild_name_update"):
            return

        if before.name == after.name:
            return

        embed = discord.Embed(
            title="Guild Name Updated",
            description=f"**Old Name:** `{before.name}`\n**New Name:** `{after.name}`",
            colour=discord.Colour.yellow(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=after.icon.url if after.icon else None)

        log = await self._get_audit_log_entry(discord.AuditLogAction.guild_update)
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("guild_name_update")
            ),
            embed,
        )

    async def guild_afk_channel_update(self, before: discord.Guild, after: discord.Guild) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("guild_afk_channel_update"):
            return

        if before.afk_channel == after.afk_channel:
            return

        embed = discord.Embed(
            title="Guild AFK Channel Updated",
            description=f"**Old AFK Channel:** `{before.afk_channel.mention if before.afk_channel else 'None'}`\n**New AFK Channel:** `{after.afk_channel.mention if after.afk_channel else 'None'}`",
            colour=discord.Colour.yellow(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=after.icon.url if after.icon else None)

        log = await self._get_audit_log_entry(discord.AuditLogAction.guild_update)
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("guild_afk_channel_update")
            ),
            embed,
        )

    async def guild_afk_timeout_update(self, before: discord.Guild, after: discord.Guild) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("guild_afk_timeout_update"):
            return

        if before.afk_timeout == after.afk_timeout:
            return

        embed = discord.Embed(
            title="Guild AFK Timeout Updated",
            description=f"**Old AFK Timeout:** `{before.afk_timeout} seconds`\n**New AFK Timeout:** `{after.afk_timeout} seconds`",
            colour=discord.Colour.yellow(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=after.icon.url if after.icon else None)

        log = await self._get_audit_log_entry(discord.AuditLogAction.guild_update)
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("guild_afk_timeout_update")
            ),
            embed,
        )

    async def guild_icon_update(self, before: discord.Guild, after: discord.Guild) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("guild_icon_update"):
            return

        if before.icon == after.icon:
            return

        embed = discord.Embed(
            title="Guild Icon Updated",
            colour=discord.Colour.yellow(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_image(url=after.icon.url if after.icon else None)

        embed.description = (
            f"\n\n**Old Icon:** [Link]({before.icon.url})"
            if before.icon
            else "\n\n**Old Icon:** `None`"
        )
        embed.description += (
            f"\n**New Icon:** [Link]({after.icon.url})" if after.icon else "\n**New Icon:** `None`"
        )

        log = await self._get_audit_log_entry(discord.AuditLogAction.guild_update)
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("guild_icon_update")
            ),
            embed,
        )

    async def guild_features_update(self, before: discord.Guild, after: discord.Guild) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("guild_features_update"):
            return

        if before.features == after.features:
            return

        removed_features = set(before.features) - set(after.features)
        added_features = set(after.features) - set(before.features)

        changes = []
        if added_features:
            changes.append(f"**Added Features:** {', '.join(f'`{f}`' for f in added_features)}")
        if removed_features:
            changes.append(f"**Removed Features:** {', '.join(f'`{f}`' for f in removed_features)}")

        if not changes:
            return

        embed = discord.Embed(
            title="Guild Features Updated",
            description="\n".join(changes),
            colour=discord.Colour.yellow(),
            timestamp=discord.utils.utcnow(),
        )

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("guild_features_update")
            ),
            embed,
        )

    async def guild_emoji_create(
        self,
        before: Sequence[discord.Emoji],
        after: Sequence[discord.Emoji],
    ) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("guild_emoji_create"):
            return

        before_ids = {e.id for e in before}
        added = [e for e in after if e.id not in before_ids]

        embeds: list[discord.Embed] = []

        for emoji in added:
            embed = discord.Embed(
                title="Emoji Added",
                description=f"**Name:** `{emoji.name}` ({emoji})\n**ID:** `{emoji.id}`",
                colour=discord.Colour.green(),
                timestamp=discord.utils.utcnow(),
            )
            embed.set_thumbnail(url=emoji.url if emoji.url else None)

            log = await self._get_audit_log_entry(discord.AuditLogAction.emoji_create, target=emoji)
            await self._add_user_footer(embed, log)

            embeds.append(embed)

        for embed in embeds:
            assert self.config is not None and self.config.logging_settings is not None
            await self._send_to_webhook(
                await self._find_webhook(
                    self.config.logging_settings.channels.get("guild_emoji_create")
                ),
                embed,
            )

    async def guild_emoji_update(
        self,
        before: Sequence[discord.Emoji],
        after: Sequence[discord.Emoji],
    ) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("guild_emoji_update"):
            return

        before_ids = {e.id for e in before}
        updated = [e for e in after if e.id in before_ids]

        embeds: list[discord.Embed] = []

        for after_emoji in updated:
            before_emoji = next(emoji for emoji in before if emoji.id == after_emoji.id)
            changes = []

            if before_emoji.name != after_emoji.name:
                changes.append(f"**Name:** `{before_emoji.name}` ➔ `{after_emoji.name}`")

            if not changes:
                continue

            embed = discord.Embed(
                title="Emoji Updated",
                description=f"**Name:** `{after_emoji.name}` ({after_emoji})\n**ID:** `{after_emoji.id}`\n\n"
                + "\n".join(changes),
                colour=discord.Colour.yellow(),
                timestamp=discord.utils.utcnow(),
            )
            embed.set_thumbnail(url=after_emoji.url if after_emoji.url else None)

            log = await self._get_audit_log_entry(
                discord.AuditLogAction.emoji_update, target=after_emoji
            )
            await self._add_user_footer(embed, log)

            embeds.append(embed)

        for embed in embeds:
            assert self.config is not None and self.config.logging_settings is not None
            await self._send_to_webhook(
                await self._find_webhook(
                    self.config.logging_settings.channels.get("guild_emoji_update")
                ),
                embed,
            )

    async def guild_emoji_delete(
        self,
        before: Sequence[discord.Emoji],
        after: Sequence[discord.Emoji],
    ) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("guild_emoji_delete"):
            return

        after_ids = {e.id for e in after}
        removed = [e for e in before if e.id not in after_ids]

        embeds: list[discord.Embed] = []

        for emoji in removed:
            embed = discord.Embed(
                title="Emoji Removed",
                description=f"**Name:** `{emoji.name}`\n**ID:** `{emoji.id}`",
                colour=discord.Colour.red(),
                timestamp=discord.utils.utcnow(),
            )
            embed.set_thumbnail(url=emoji.url if emoji.url else None)

            log = await self._get_audit_log_entry(discord.AuditLogAction.emoji_delete, target=emoji)
            await self._add_user_footer(embed, log)

            embeds.append(embed)

        for embed in embeds:
            assert self.config is not None and self.config.logging_settings is not None
            await self._send_to_webhook(
                await self._find_webhook(
                    self.config.logging_settings.channels.get("guild_emoji_delete")
                ),
                embed,
            )

    async def guild_sticker_create(
        self,
        before: Sequence[discord.GuildSticker],
        after: Sequence[discord.GuildSticker],
    ) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("guild_sticker_create"):
            return

        before_ids = {e.id for e in before}
        added = [e for e in after if e.id not in before_ids]

        embeds: list[discord.Embed] = []

        for sticker in added:
            embed = discord.Embed(
                title="Sticker Added",
                description=f"**Name:** `{sticker.name}`\n**ID:** `{sticker.id}`\n**Related Emoji:** {sticker.emoji}",
                colour=discord.Colour.green(),
                timestamp=discord.utils.utcnow(),
            )
            embed.set_thumbnail(url=sticker.url if sticker.url else None)

            log = await self._get_audit_log_entry(
                discord.AuditLogAction.sticker_create, target=sticker
            )
            await self._add_user_footer(embed, log)

            embeds.append(embed)

        embed_groups: list[list[discord.Embed]] = []
        current_group: list[discord.Embed] = []

        for embed in embeds:
            if len(current_group) >= 10:
                embed_groups.append(current_group)
                current_group = []
            current_group.append(embed)

        if current_group:
            embed_groups.append(current_group)

        for group in embed_groups:
            assert self.config is not None and self.config.logging_settings is not None
            await self._send_to_webhook(
                await self._find_webhook(
                    self.config.logging_settings.channels.get("guild_sticker_create")
                ),
                embeds=group,
            )

    async def guild_sticker_update(
        self,
        before: Sequence[discord.GuildSticker],
        after: Sequence[discord.GuildSticker],
    ) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("guild_sticker_update"):
            return

        before_ids = {e.id for e in before}
        updated = [e for e in after if e.id in before_ids]

        embeds: list[discord.Embed] = []

        for after_sticker in updated:
            before_sticker = next(sticker for sticker in before if sticker.id == after_sticker.id)
            changes = []

            if before_sticker.name != after_sticker.name:
                changes.append(f"**Name:** `{before_sticker.name}` ➔ `{after_sticker.name}`")

            if before_sticker.emoji != after_sticker.emoji:
                changes.append(f"**Related Emoji:** {before_sticker.emoji} ➔ {after_sticker.emoji}")

            if before_sticker.description != after_sticker.description:
                changes.append(
                    f"**Description:** `{before_sticker.description.replace('`', '')}` ➔ `{after_sticker.description.replace('`', '')}`"
                )

            if not changes:
                continue

            embed = discord.Embed(
                title="Sticker Updated",
                description=f"**Name:** `{after_sticker.name}`\n**ID:** `{after_sticker.id}`\n\n"
                + "\n".join(changes),
                colour=discord.Colour.yellow(),
                timestamp=discord.utils.utcnow(),
            )
            embed.set_thumbnail(url=after_sticker.url if after_sticker.url else None)

            log = await self._get_audit_log_entry(
                discord.AuditLogAction.sticker_update, target=after_sticker
            )
            await self._add_user_footer(embed, log)

            embeds.append(embed)

        for embed in embeds:
            assert self.config is not None and self.config.logging_settings is not None
            await self._send_to_webhook(
                await self._find_webhook(
                    self.config.logging_settings.channels.get("guild_sticker_update")
                ),
                embed,
            )

    async def guild_sticker_delete(
        self,
        before: Sequence[discord.GuildSticker],
        after: Sequence[discord.GuildSticker],
    ) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("guild_sticker_delete"):
            return

        after_ids = {e.id for e in after}
        removed = [e for e in before if e.id not in after_ids]

        embeds: list[discord.Embed] = []

        for sticker in removed:
            embed = discord.Embed(
                title="Sticker Removed",
                description=f"**Name:** `{sticker.name}`\n**ID:** `{sticker.id}`\n**Related Emoji:** {sticker.emoji}",
                colour=discord.Colour.red(),
                timestamp=discord.utils.utcnow(),
            )
            embed.set_thumbnail(url=sticker.url if sticker.url else None)

            log = await self._get_audit_log_entry(
                discord.AuditLogAction.sticker_delete, target=sticker
            )
            await self._add_user_footer(embed, log)

            embeds.append(embed)

        embed_groups: list[list[discord.Embed]] = []
        current_group: list[discord.Embed] = []

        for embed in embeds:
            if len(current_group) >= 10:
                embed_groups.append(current_group)
                current_group = []
            current_group.append(embed)

        if current_group:
            embed_groups.append(current_group)

        for group in embed_groups:
            assert self.config is not None and self.config.logging_settings is not None
            await self._send_to_webhook(
                await self._find_webhook(
                    self.config.logging_settings.channels.get("guild_sticker_delete")
                ),
                embeds=group,
            )

    async def guild_invite_create(self, invite: discord.Invite) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("guild_invite_create"):
            return

        # Channel
        if invite.channel:
            if not isinstance(invite.channel, discord.Object):
                channel_display = f"{invite.channel.mention} (`#{invite.channel.name}`)"
            else:
                channel_display = f"<#{invite.channel.id}> (`{invite.channel.id}`)"
        else:
            channel_display = "`Unknown`"

        # Inviter name
        if invite.inviter:
            if not isinstance(invite.inviter, discord.Object):
                inviter_display = f"@{invite.inviter.name}"
            else:
                inviter_display = f"Inviter: {invite.inviter.id}"

        embed = discord.Embed(
            title="Invite Created",
            description=f"**Code:** `{invite.code}`\n"
            f"**Channel:** {channel_display}\n"
            f"**Max Uses:** `{invite.max_uses if invite.max_uses and invite.max_uses > 0 else 'Unlimited'}`\n"
            f"**Temporary:** `{invite.temporary}`",
            colour=discord.Colour.green(),
            timestamp=discord.utils.utcnow(),
        )

        if invite.inviter:
            embed.set_footer(
                text=inviter_display,
                icon_url=invite.inviter.display_avatar.url
                if not isinstance(invite.inviter, discord.Object) and invite.inviter.display_avatar
                else None,
            )

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("guild_invite_create")
            ),
            embed,
        )

    async def guild_invite_delete(self, invite: discord.Invite) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("guild_invite_delete"):
            return

        # Channel
        if invite.channel:
            if not isinstance(invite.channel, discord.Object):
                channel_display = f"{invite.channel.mention} (`#{invite.channel.name}`)"
            else:
                channel_display = f"<#{invite.channel.id}> (`{invite.channel.id}`)"
        else:
            channel_display = "`Unknown`"

        embed = discord.Embed(
            title="Invite Deleted",
            description=f"**Code:** `{invite.code}`\n"
            f"**Channel:** {channel_display}\n"
            f"**Max Uses:** `{invite.max_uses if invite.max_uses and invite.max_uses > 0 else 'Unlimited'}`\n"
            f"**Temporary:** `{invite.temporary}`",
            colour=discord.Colour.red(),
        )

        log = await self._get_audit_log_entry(discord.AuditLogAction.invite_delete, target=invite)
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("guild_invite_delete")
            ),
            embed,
        )

    async def member_join(self, member: discord.Member) -> None:
        await self._ensure_config()
        await self._ignored_target(member)
        if not self._exists_and_enabled("member_join"):
            return

        embed = discord.Embed(
            title="Member Joined",
            description=f"**Name:** {member.mention} (`@{member.name}`)"
            f"\n**ID:** `{member.id}`"
            f"\n**Account Created:** {format_dt(member.created_at, style='R')}",
            colour=discord.Colour.green(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=member.display_avatar.url)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("member_join")),
            embed,
        )

    async def member_leave(self, member: discord.User | discord.Member) -> None:
        await self._ensure_config()
        await self._ignored_target(member, resolve_member=False)
        if not self._exists_and_enabled("member_leave"):
            return

        embed = discord.Embed(
            title="Member Left",
            description=f"**Name:** {member.mention} (`@{member.name}`)"
            f"\n**ID:** `{member.id}`"
            f"\n**Account Created:** {format_dt(member.created_at, style='R')}",
            colour=discord.Colour.red(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=member.display_avatar.url)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("member_leave")),
            embed,
        )

    async def member_nickname_update(self, before: discord.Member, after: discord.Member) -> None:
        await self._ensure_config()
        await self._ignored_target(after)
        if not self._exists_and_enabled("member_nickname_update"):
            return

        if before.nick == after.nick:
            return

        embed = discord.Embed(
            title="Member Nickname Updated",
            description=f"**Name:** {after.mention} (`@{after.name}`)\n"
            f"**ID:** `{after.id}`\n\n"
            f"**Old Nickname:** `{before.nick}`\n"
            f"**New Nickname:** `{after.nick}`",
            colour=discord.Colour.yellow(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=after.display_avatar.url)

        log = await self._get_audit_log_entry(discord.AuditLogAction.member_update, target=after)
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("member_nickname_update")
            ),
            embed,
        )

    async def member_roles_update(self, before: discord.Member, after: discord.Member) -> None:
        await self._ensure_config()
        await self._ignored_target(after)
        if not self._exists_and_enabled("member_roles_update"):
            return

        # Get updated roles
        before_ids = [e.id for e in before.roles]
        after_ids = [e.id for e in after.roles]

        added = [e for e in after.roles if e.id not in before_ids]
        removed = [e for e in before.roles if e.id not in after_ids]

        if not added and not removed:
            return

        embed = discord.Embed(
            title="Member Roles Updated",
            description=f"**User:** {after.mention} (`@{after.name}`)\n**ID:** `{after.id}`",
            colour=discord.Colour.yellow(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=after.display_avatar.url)

        if added:
            embed.add_field(
                name="Roles Added",
                value=", ".join([e.mention for e in added]),
                inline=False,
            )

        if removed:
            embed.add_field(
                name="Roles Removed",
                value=", ".join([e.mention for e in removed]),
                inline=False,
            )

        log = await self._get_audit_log_entry(
            discord.AuditLogAction.member_role_update, target=after
        )
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("member_roles_update")
            ),
            embed,
        )

    async def member_user_pfp_update(self, before: discord.User, after: discord.User) -> None:
        await self._ensure_config()
        await self._ignored_target(after)
        if not self._exists_and_enabled("member_user_pfp_update"):
            return

        if before.avatar == after.avatar:
            return

        embed = discord.Embed(
            title="Member PFP Updated",
            description=f"**User:** {after.mention} (`@{after.name}`)\n**ID:** `{after.id}`",
            colour=discord.Colour.yellow(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=after.display_avatar.url)

        if not embed.description:
            embed.description = ""

        embed.description += (
            f"\n\n**Old PFP:** [Link]({before.avatar.url})"
            if before.avatar
            else "\n\n**Old PFP:** `None`"
        )
        embed.description += (
            f"\n**New PFP:** [Link]({after.avatar.url})"
            if after.avatar
            else "\n**New PFP:** `None`"
        )

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("member_user_pfp_update")
            ),
            embed,
        )

    async def member_server_pfp_update(self, before: discord.Member, after: discord.Member) -> None:
        await self._ensure_config()
        await self._ignored_target(after)
        if not self._exists_and_enabled("member_server_pfp_update"):
            return

        if before.guild_avatar == after.guild_avatar:
            return

        embed = discord.Embed(
            title="Member Server PFP Updated",
            description=f"**User:** {after.mention} (`@{after.name}`)\n**ID:** `{after.id}`",
            colour=discord.Colour.yellow(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=after.display_avatar.url)

        if not embed.description:
            embed.description = ""

        embed.description += (
            f"\n\n**Old PFP:** [Link]({before.guild_avatar.url})"
            if before.guild_avatar
            else "\n\n**Old PFP:** `None`"
        )
        embed.description += (
            f"\n**New PFP:** [Link]({after.guild_avatar.url})"
            if after.guild_avatar
            else "\n**New PFP:** `None`"
        )

        log = await self._get_audit_log_entry(discord.AuditLogAction.member_update, target=after)
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("member_server_pfp_update")
            ),
            embed,
        )

    async def member_ban(self, member: discord.User | discord.Member) -> None:
        await self._ensure_config()
        await self._ignored_target(member, resolve_member=False)
        if not self._exists_and_enabled("member_ban"):
            return

        log = await self._get_audit_log_entry(discord.AuditLogAction.ban, target=member)

        embed = discord.Embed(
            title="Member Banned",
            description=f"**User:** {member.mention} (`@{member.name}`)\n"
            f"**ID:** `{member.id}`\n"
            f"**Account Created:** {format_dt(member.created_at, style='R')}\n"
            f"**Reason:** {log.reason if log and log.reason else 'No reason provided'}",
            colour=discord.Colour.red(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("member_ban")),
            embed,
        )

    async def member_unban(self, member: discord.User | discord.Member) -> None:
        await self._ensure_config()
        await self._ignored_target(member, resolve_member=False)
        if not self._exists_and_enabled("member_unban"):
            return

        log = await self._get_audit_log_entry(discord.AuditLogAction.unban, target=member)

        embed = discord.Embed(
            title="Member Unbanned",
            description=f"**User:** {member.mention} (`@{member.name}`)\n"
            f"**ID:** `{member.id}`\n"
            f"**Account Created:** {format_dt(member.created_at, style='R')}\n"
            f"**Reason: {log.reason if log and log.reason else 'No reason provided'}",
            colour=discord.Colour.green(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("member_unban")),
            embed,
        )

    # We only get an audit log record for this
    async def member_kick(self, entry: discord.AuditLogEntry) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("member_kick"):
            return

        if entry.action != discord.AuditLogAction.kick:
            return

        if not isinstance(entry.target, discord.Member) and not isinstance(
            entry.target, discord.User
        ):
            return

        if isinstance(entry.target, discord.Object):
            entry.target = await get_or_fetch_user(self.bot, entry.target.id)

        if not entry.target:
            return
        await self._ignored_target(entry.target, resolve_member=False)

        embed = discord.Embed(
            title="Member Kicked",
            description=f"**User:** {entry.target.mention} (`@{entry.target.name}`)\n"
            f"**ID:** `{entry.target.id}`\n"
            f"**Account Created:** {format_dt(entry.target.created_at, style='R')}\n"
            f"**Reason:** {entry.reason if entry.reason else 'No reason provided'}",
            colour=discord.Colour.red(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=entry.target.display_avatar.url)
        await self._add_user_footer(embed, entry)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("member_kick")),
            embed,
        )

    async def member_timeout(self, before: discord.Member, after: discord.Member) -> None:
        await self._ensure_config()
        await self._ignored_target(after)
        if not self._exists_and_enabled("member_timeout"):
            return

        if before.timed_out_until == after.timed_out_until:
            return

        if after.timed_out_until is None:
            return

        log = await self._get_audit_log_entry(discord.AuditLogAction.member_update, target=after)

        # Timeout added or updated
        embed = discord.Embed(
            title="Member Timed Out",
            description=f"**User:** {after.mention} (`@{after.name}`)\n"
            f"**ID:** `{after.id}`\n"
            f"**Timeout Until:** {format_dt(after.timed_out_until, style='R')}\n"
            f"**Reason:** {log.reason if log and log.reason else 'No reason provided'}",
            colour=discord.Colour.yellow(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=after.display_avatar.url)
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("member_timeout")),
            embed,
        )

    async def member_untimeout(self, before: discord.Member, after: discord.Member) -> None:
        await self._ensure_config()
        await self._ignored_target(after)
        if not self._exists_and_enabled("member_untimeout"):
            return

        if before.timed_out_until == after.timed_out_until:
            return

        if after.timed_out_until is not None:
            return

        embed = discord.Embed(
            title="Member Timeout Removed",
            description=f"**User:** {after.mention} (`@{after.name}`)\n**ID:** `{after.id}`",
            colour=discord.Colour.green(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=after.display_avatar.url)

        log = await self._get_audit_log_entry(discord.AuditLogAction.member_update, target=after)
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("member_untimeout")),
            embed,
        )

    async def message_edit(self, event: discord.RawMessageUpdateEvent) -> None:
        await self._ensure_config()
        await self._ignored_target(event.message.author)
        if not self._exists_and_enabled("message_edit"):
            return

        embed = discord.Embed(
            title="Message Edited",
            description=f"**ID:** `{event.message_id}`\n"
            f"**Channel:** <#{event.channel_id}> (`{event.channel_id}`)\n"
            f"**Author:** {event.message.author.mention} (`{event.message.author.id}`)\n",
            colour=discord.Colour.yellow(),
            timestamp=discord.utils.utcnow(),
        )

        view = discord.ui.View()
        view.add_item(
            discord.ui.Button(
                label="Jump to Message",
                url=event.message.jump_url,
                style=discord.ButtonStyle.url,
            )
        )

        embed.set_author(
            name=f"@{event.message.author.name}",
            icon_url=event.message.author.display_avatar.url,
        )

        if event.cached_message:
            embed.add_field(
                name="Old Content",
                value=shorten_preserve(event.cached_message.content, width=1024),
                inline=False,
            )
        embed.add_field(
            name="New Content",
            value=shorten_preserve(event.message.content, width=1024),
            inline=False,
        )

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("message_edit")),
            embed,
            view=view,
        )

    async def message_delete(self, event: discord.RawMessageDeleteEvent) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("message_delete"):
            return

        embed = discord.Embed(
            title="Message Deleted",
            description=f"**ID:** `{event.message_id}`\n**Channel:** <#{event.channel_id}> (`{event.channel_id}`)",
            colour=discord.Colour.red(),
            timestamp=discord.utils.utcnow(),
        )

        if event.cached_message:
            await self._ignored_target(event.cached_message.author)

        if event.cached_message and event.cached_message.poll:
            return

        if event.cached_message and embed.description:
            embed.description += f"\n**Author:** {event.cached_message.author.mention} (`{event.cached_message.author.id}`)\n**Total Attachments:** `{len(event.cached_message.attachments)}`"

            if event.cached_message.content:
                embed.add_field(
                    name="Content",
                    value=shorten_preserve(event.cached_message.content, width=1024),
                    inline=False,
                )

            attachment_list = [
                f"[{attachment.filename}]({attachment.url})"
                for attachment in event.cached_message.attachments
            ]
            attachment_amount = 0
            attachment_string = ""

            for attachment in attachment_list:
                if len(attachment_string) + len(attachment) > 1024:
                    break

                if attachment_string:
                    attachment_string += "\n" + attachment
                else:
                    attachment_string = attachment

                attachment_amount += 1

            if attachment_amount > 1:
                embed.add_field(
                    name=f"Attachment List (showing {attachment_amount})",
                    value=attachment_string,
                    inline=False,
                )

            embed.set_author(
                name=f"@{event.cached_message.author.name}",
                icon_url=event.cached_message.author.display_avatar.url,
            )

        embeds: list[discord.Embed] = [embed]

        if event.cached_message and event.cached_message.attachments:
            for attachment in event.cached_message.attachments:
                if not attachment.content_type or not attachment.content_type.startswith("image/"):
                    continue

                embeds.append(
                    discord.Embed(
                        url="https://titanium.fyi", colour=discord.Colour.red()
                    ).set_image(url=attachment.url)
                )

                if len(embeds) == 5:
                    break

        log = await self._get_audit_log_entry(
            discord.AuditLogAction.message_delete,
            target=event.cached_message.author if event.cached_message else None,
        )
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("message_delete")),
            embeds=embeds,
        )

    async def message_bulk_delete(self, event: discord.RawBulkMessageDeleteEvent) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("message_bulk_delete"):
            return

        channel = self.bot.get_channel(event.channel_id)
        channel_str = ""
        if channel and not isinstance(channel, discord.abc.PrivateChannel):
            channel_str = f"`#{channel.name}`, `{channel.id}`"

        embed = discord.Embed(
            title=f"`{len(event.message_ids)}` Messages Bulk Deleted",
            description=f"**Channel:** <#{event.channel_id}> ({channel_str if channel_str else ''})\n",
            colour=discord.Colour.red(),
            timestamp=discord.utils.utcnow(),
        )

        guild = self.bot.get_guild(event.guild_id) if event.guild_id else None
        guild_str = str(event.guild_id)
        if guild:
            guild_str = guild.name

        text_file_time = discord.utils.utcnow().strftime("%Y/%m/%d %H:%M:%S")
        text_file_contents = f"Titanium Bulk Delete Logs - {guild_str}\n{len(event.message_ids)} messages deleted at {text_file_time} UTC\nChannel: {channel_str.replace('`', '') if channel_str else event.channel_id}"

        message_list: list[discord.Message | int] = []
        for message_id in event.message_ids:
            message = message_id
            for cached_message in event.cached_messages:
                if cached_message.id != message_id:
                    continue
                message = cached_message
            message_list.append(message)

        def get_msg_id(m: discord.Message | int) -> int:
            if isinstance(m, int):
                return m
            return m.id

        message_list.sort(key=get_msg_id)
        for message in message_list:
            if isinstance(message, discord.Message):
                text_file_contents += f"\n\n[{message.created_at.strftime('%Y/%m/%d %H:%M:%S')}] @{message.author.name} ({message.author.id}){f' (message has {len(message.attachments)} attachments)' if message.attachments else ''}\nMessage ID: {message.id}:\n{message.clean_content if message.clean_content else '(no content)'}"
            else:
                text_file_contents += f"\n\nMessage ID: {message}\nContent Unknown"

        text_file_bytes = BytesIO(text_file_contents.encode())
        text_file_bytes.seek(0)
        text_file = discord.File(
            fp=text_file_bytes,
            filename=f"{guild_str.replace(' ', '')}_BulkDeleteLogs_{text_file_time.replace(' ', '_').replace('/', '-').replace(':', '-')}.txt",
        )

        log = await self._get_audit_log_entry(
            discord.AuditLogAction.message_bulk_delete, target=discord.Object(id=event.channel_id)
        )
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("message_bulk_delete")
            ),
            embed,
            files=[text_file],
        )

    async def poll_create(self, message: discord.Message) -> None:
        await self._ensure_config()
        self._ignored_creator(message.author)
        if not self._exists_and_enabled("poll_create"):
            return

        if (
            isinstance(message.channel, (discord.DMChannel, discord.GroupChannel))
            or not message.poll
        ):
            return

        embed = discord.Embed(
            title="Poll Created",
            description=f"**ID:** `{message.id}`\n"
            f"**Channel:** {message.channel.mention} (`{message.channel.id}`)\n"
            f"**Author:** {message.author.mention} (`{message.author.id}`)\n"
            f"**Question:** `{message.poll.question}`",
            colour=discord.Colour.green(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=message.author.display_avatar.url)
        embed.set_author(
            name=f"@{message.author.name}",
            icon_url=message.author.display_avatar.url,
        )

        choice_strs = []
        for i, choice in enumerate(message.poll.answers, start=1):
            choice_strs.append(f"{i}. {choice.emoji if choice.emoji else ''}`{choice.text}`")

        embed.add_field(
            name="Choices",
            value="\n".join(choice_strs),
            inline=False,
        )

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("poll_create")),
            embed,
        )

    async def poll_delete(self, event: discord.RawMessageDeleteEvent) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("poll_delete"):
            return

        if (
            not event.cached_message
            or not event.cached_message.poll
            or isinstance(event.cached_message.channel, (discord.DMChannel, discord.GroupChannel))
        ):
            return

        await self._ignored_target(event.cached_message.author)

        embed = discord.Embed(
            title="Poll Deleted",
            description=f"**ID:** `{event.cached_message.id}`\n"
            f"**Channel:** {event.cached_message.channel.mention} (`{event.cached_message.channel.id}`)\n"
            f"**Author:** {event.cached_message.author.mention} (`{event.cached_message.author.id}`)\n"
            f"**Question:** `{event.cached_message.poll.question}`\n"
            f"**Total Votes:** `{event.cached_message.poll.total_votes}`",
            colour=discord.Colour.red(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=event.cached_message.author.display_avatar.url)
        embed.set_author(
            name=f"@{event.cached_message.author.name}",
            icon_url=event.cached_message.author.display_avatar.url,
        )

        choice_strs = []
        for i, choice in enumerate(event.cached_message.poll.answers, start=1):
            choice_strs.append(
                f"{i}. {choice.emoji if choice.emoji else ''}`{choice.text}`{'(👑)' if choice.victor else ''}"
            )

        embed.add_field(
            name="Choices",
            value="\n".join(choice_strs),
            inline=False,
        )

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("poll_delete")),
            embed,
        )

    async def reaction_clear(
        self, message: discord.Message, reactions: list[discord.Reaction]
    ) -> None:
        await self._ensure_config()
        await self._ignored_target(message.author)
        if not self._exists_and_enabled("reaction_clear"):
            return

        if isinstance(message.channel, (discord.DMChannel, discord.GroupChannel)):
            return

        embed = discord.Embed(
            title="Reactions Cleared",
            description=f"**ID:** `{message.id}`\n"
            f"**Channel:** {message.channel.mention} (`{message.channel.id}`)\n"
            f"**Author:** {message.author.mention} (`{message.author.id}`)\n"
            f"**Total Unique Reactions:** `{len(reactions)}`",
            colour=discord.Colour.red(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=message.author.display_avatar.url)

        view = discord.ui.View()
        view.add_item(
            discord.ui.Button(
                label="Jump to Message",
                url=message.jump_url,
                style=discord.ButtonStyle.url,
            )
        )

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("reaction_clear")),
            embed,
            view=view,
        )

    async def reaction_clear_emoji(self, reaction: discord.Reaction) -> None:
        await self._ensure_config()
        await self._ignored_target(reaction.message.author)
        if not self._exists_and_enabled("reaction_clear_emoji"):
            return

        message = reaction.message

        if isinstance(message.channel, (discord.DMChannel, discord.GroupChannel)):
            return

        embed = discord.Embed(
            title="Reaction Cleared",
            description=f"**Message ID:** `{message.id}`\n"
            f"**Channel:** {message.channel.mention}\n"
            f"**Author:** {message.author.mention}\n"
            f"**Reaction:** {reaction.emoji}",
            colour=discord.Colour.red(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=message.author.display_avatar.url)

        view = discord.ui.View()
        view.add_item(
            discord.ui.Button(
                label="Jump to Message",
                url=message.jump_url,
                style=discord.ButtonStyle.url,
            )
        )

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("reaction_clear_emoji")
            ),
            embed,
            view=view,
        )

    async def role_create(self, role: discord.Role) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("role_create"):
            return

        embed = discord.Embed(
            title="Role Created",
            description=f"**Role:** {role.mention} (`@{role.name}`)\n"
            f"**ID:** `{role.id}`\n"
            f"**Colour:** `#{role.colour.value:06x}`\n"
            f"**Display Separately:** `{'Yes' if role.hoist else 'No'}`\n"
            f"**Mentionable:** `{'Yes' if role.mentionable else 'No'}`\n"
            f"**Position:** `{role.position}`",
            colour=discord.Colour.green(),
            timestamp=discord.utils.utcnow(),
        )

        log = await self._get_audit_log_entry(discord.AuditLogAction.role_create, target=role)
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("role_create")),
            embed,
        )

    async def role_delete(self, role: discord.Role) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("role_delete"):
            return

        embed = discord.Embed(
            title="Role Deleted",
            description=f"**Role:** `@{role.name}`\n"
            f"**ID:** `{role.id}`\n"
            f"**Colour:** `#{role.colour.value:06x}`\n"
            f"**Display Separately:** `{'Yes' if role.hoist else 'No'}`\n"
            f"**Mentionable:** `{'Yes' if role.mentionable else 'No'}`\n"
            f"**Position:** `{role.position}`",
            colour=discord.Colour.red(),
            timestamp=discord.utils.utcnow(),
        )

        log = await self._get_audit_log_entry(discord.AuditLogAction.role_delete, target=role)
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("role_delete")),
            embed,
        )

    async def role_update(self, before: discord.Role, after: discord.Role) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("role_update"):
            return

        changes = []
        if before.name != after.name:
            changes.append(f"**Name:** `{before.name}` ➔ `{after.name}`")
        if before.colour != after.colour:
            changes.append(
                f"**Colour:** `#{before.colour.value:06x}` ➔ `#{after.colour.value:06x}`"
            )
        if before.hoist != after.hoist:
            changes.append(
                f"**Display Separately:** `{'Yes' if before.hoist else 'No'}` ➔ `{'Yes' if after.hoist else 'No'}`"
            )
        if before.mentionable != after.mentionable:
            changes.append(
                f"**Mentionable:** `{'Yes' if before.mentionable else 'No'}` ➔ `{'Yes' if after.mentionable else 'No'}`"
            )

        if len(changes) == 0:
            return

        embed = discord.Embed(
            title="Role Updated",
            description=f"**Role:** {after.mention} (`@{after.name}`)\n**ID:** `{after.id}`\n\n"
            + "\n".join(changes),
            colour=discord.Colour.yellow(),
            timestamp=discord.utils.utcnow(),
        )

        log = await self._get_audit_log_entry(discord.AuditLogAction.role_update, target=after)
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("role_update")),
            embed,
        )

    async def scheduled_event_create(self, event: discord.ScheduledEvent):
        await self._ensure_config()
        if not self._exists_and_enabled("scheduled_event_create"):
            return

        embed = discord.Embed(
            title="Scheduled Event Created",
            description=(
                f"**Name:** `{event.name}`\n"
                f"**ID:** `{event.id}`\n"
                f"**Start Time:** {format_dt(event.start_time, style='R')} ({format_dt(event.start_time, style='F')})\n"
                + (
                    f"**End Time:** {format_dt(event.end_time, style='R')} ({format_dt(event.end_time, style='F')})\n"
                    if event.end_time is not None
                    else "**End Time:** `None`\n"
                )
                + f"**Location:** `{event.location}`\n"
            ),
            colour=discord.Colour.green(),
            timestamp=discord.utils.utcnow(),
        )

        log = await self._get_audit_log_entry(
            discord.AuditLogAction.scheduled_event_create, target=event
        )
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("scheduled_event_create")
            ),
            embed,
        )

    async def scheduled_event_delete(self, event: discord.ScheduledEvent):
        await self._ensure_config()
        if not self._exists_and_enabled("scheduled_event_delete"):
            return

        embed = discord.Embed(
            title="Scheduled Event Deleted",
            description=(
                f"**Name:** `{event.name}`\n"
                f"**ID:** `{event.id}`\n"
                f"**Start Time:** {format_dt(event.start_time, style='R')} ({format_dt(event.start_time, style='F')})\n"
                + (
                    f"**End Time:** {format_dt(event.end_time, style='R')} ({format_dt(event.end_time, style='F')})\n"
                    if event.end_time is not None
                    else "**End Time:** `None`\n"
                )
                + f"**Location:** `{event.location}`\n"
            ),
            colour=discord.Colour.red(),
            timestamp=discord.utils.utcnow(),
        )

        log = await self._get_audit_log_entry(
            discord.AuditLogAction.scheduled_event_delete, target=event
        )
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("scheduled_event_delete")
            ),
            embed,
        )

    async def scheduled_event_update(
        self, before: discord.ScheduledEvent, after: discord.ScheduledEvent
    ):
        await self._ensure_config()
        if not self._exists_and_enabled("scheduled_event_update"):
            return

        changes = []
        if after.name != before.name:
            changes.append(f"**Name:** `{before.name}` ➔ `{after.name}`")

        if after.start_time != before.start_time:
            changes.append(
                f"**Start Time:** {format_dt(before.start_time, style='R')} ({format_dt(before.start_time, style='F')}) ➔ {format_dt(after.start_time, style='R')} ({format_dt(after.start_time, style='F')})"
            )

        if after.end_time != before.end_time:
            if before.end_time is not None:
                before_str = f"**End Time:** {format_dt(before.end_time, style='R')} ({format_dt(before.end_time, style='F')})"
            else:
                before_str = "**End Time:** `None`"

            if after.end_time is not None:
                after_str = f" ➔ {format_dt(after.end_time, style='R')} ({format_dt(after.end_time, style='F')})"
            else:
                after_str = " ➔ `None`"

            changes.append(before_str + after_str)

        if after.location != before.location:
            changes.append(f"**Location:** `{before.location}` ➔ `{after.location}`")

        if len(changes) == 0:
            return

        embed = discord.Embed(
            title="Scheduled Event Updated",
            description=f"**Name:** `{after.name}`\n**ID:** `{after.id}`\n\n" + "\n".join(changes),
            colour=discord.Colour.yellow(),
            timestamp=discord.utils.utcnow(),
        )

        log = await self._get_audit_log_entry(
            discord.AuditLogAction.scheduled_event_update, target=after
        )
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("scheduled_event_update")
            ),
            embed,
        )

    async def soundboard_sound_create(self, sound: discord.SoundboardSound) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("soundboard_sound_create"):
            return

        embed = discord.Embed(
            title="Soundboard Sound Created",
            description=(
                f"**Name:** `{sound.name}`\n"
                f"**ID:** `{sound.id}`\n"
                f"**Emoji:** {sound.emoji}\n"
                f"**Volume:** `{int(sound.volume * 100)}%`\n"
            ),
            colour=discord.Colour.green(),
            timestamp=discord.utils.utcnow(),
        )

        if sound.user:
            embed.set_footer(text=sound.user.name, icon_url=sound.user.display_avatar.url)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("soundboard_sound_create")
            ),
            embed,
        )

    async def soundboard_sound_delete(self, sound: discord.SoundboardSound) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("soundboard_sound_delete"):
            return

        embed = discord.Embed(
            title="Soundboard Sound Deleted",
            description=(
                f"**Name:** `{sound.name}`\n"
                f"**ID:** `{sound.id}`\n"
                f"**Emoji:** {sound.emoji}\n"
                f"**Volume:** `{int(sound.volume * 100)}%`\n"
            ),
            colour=discord.Colour.red(),
            timestamp=discord.utils.utcnow(),
        )

        log = await self._get_audit_log_entry(
            discord.AuditLogAction.soundboard_sound_delete, target=discord.Object(id=sound.id)
        )
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("soundboard_sound_delete")
            ),
            embed,
        )

    async def soundboard_sound_update(
        self, before: discord.SoundboardSound, after: discord.SoundboardSound
    ):
        await self._ensure_config()
        if not self._exists_and_enabled("soundboard_sound_update"):
            return

        changes = []
        if before.name != after.name:
            changes.append(f"**Name:** `{before.name}` ➔ `{after.name}`")
        if before.emoji != after.emoji:
            changes.append(f"**Emoji:** {before.emoji} ➔ {after.emoji}")
        if before.volume != after.volume:
            changes.append(
                f"**Volume:** `{int(before.volume * 100)}%` ➔ `{int(after.volume * 100)}%`"
            )

        embed = discord.Embed(
            title="Soundboard Sound Updated",
            description=(
                f"**Name:** `{after.name}`\n**ID:** `{after.id}`\n\n" + "\n".join(changes)
            ),
            colour=discord.Colour.yellow(),
            timestamp=discord.utils.utcnow(),
        )

        if after.user:
            embed.set_footer(text=after.user.name, icon_url=after.user.display_avatar.url)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("soundboard_sound_update")
            ),
            embed,
        )

    async def stage_instance_create(self, instance: discord.StageInstance) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("stage_instance_create"):
            return

        embed = discord.Embed(
            title="Stage Instance Started",
            description=(
                f"**Topic:** `{instance.topic}`\n"
                + f"**Channel:** {instance.channel.mention} (`#{instance.channel.name}`, `{instance.channel.id}`)\n"
                if instance.channel
                else "**Channel:** Unknown\n"
                + f"**Scheduled:** {'Yes' if instance.scheduled_event_id else 'No'}"
            ),
            colour=discord.Colour.green(),
            timestamp=discord.utils.utcnow(),
        )

        log = await self._get_audit_log_entry(
            discord.AuditLogAction.stage_instance_create, target=instance
        )
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("stage_instance_create")
            ),
            embed,
        )

    async def stage_instance_delete(self, instance: discord.StageInstance) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("stage_instance_delete"):
            return

        embed = discord.Embed(
            title="Stage Instance Finished",
            description=(
                f"**Topic:** `{instance.topic}`\n"
                + f"**Channel:** {instance.channel.mention} (`#{instance.channel.name}`, `{instance.channel.id}`)\n"
                if instance.channel
                else "**Channel:** Unknown\n"
                + f"**Scheduled:** {'Yes' if instance.scheduled_event_id else 'No'}"
            ),
            colour=discord.Colour.red(),
            timestamp=discord.utils.utcnow(),
        )

        log = await self._get_audit_log_entry(
            discord.AuditLogAction.stage_instance_delete, target=instance
        )
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("stage_instance_delete")
            ),
            embed,
        )

    async def stage_instance_update(
        self, before: discord.StageInstance, after: discord.StageInstance
    ) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("stage_instance_update"):
            return

        if before.topic == after.topic:
            return

        embed = discord.Embed(
            title="Stage Instance Updated",
            description=(
                f"**Topic:** `{before.topic}` ➔ `{after.topic}`\n"
                + f"**Channel:** {after.channel.mention} (`#{after.channel.name}`, `{after.channel.id}`)"
                if after.channel
                else "**Channel:** Unknown"
            ),
            colour=discord.Colour.yellow(),
            timestamp=discord.utils.utcnow(),
        )

        log = await self._get_audit_log_entry(
            discord.AuditLogAction.stage_instance_update, target=after
        )
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("stage_instance_update")
            ),
            embed,
        )

    async def thread_create(self, thread: discord.Thread) -> None:
        await self._ensure_config()
        await self._ignored_target(thread.owner, thread.owner_id)
        if not self._exists_and_enabled("thread_create"):
            return

        embed = discord.Embed(
            title="Thread Created",
            description=(
                f"**Name:** `{thread.name}`\n"
                f"**ID:** `{thread.id}`\n"
                + f"**Channel:** {thread.parent.mention} (`#{thread.parent.name}`, `{thread.parent.id}`)\n"
                if thread.parent
                else "**Channel:** `Unknown`"
                + f"**Auto Archive Duration:** `{thread.auto_archive_duration} minutes`\n"
                f"**Type:** `{str(thread.type).split('.')[-1].replace('_', ' ').title()}`\n"
                f"**Created By:** {thread.owner.mention if thread.owner else 'Unknown'}\n"
            ),
            colour=discord.Colour.green(),
            timestamp=discord.utils.utcnow(),
        )

        if thread.owner:
            embed.set_author(
                name=f"@{thread.owner.name}",
                icon_url=thread.owner.display_avatar.url,
            )

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("thread_create")),
            embed,
        )

    async def thread_update(self, before: discord.Thread, after: discord.Thread) -> None:
        await self._ensure_config()
        await self._ignored_target(after.owner, after.owner_id)
        if not self._exists_and_enabled("thread_update"):
            return

        changes = []
        if before.name != after.name:
            changes.append(f"**Name:** `{before.name}` ➔ `{after.name}`")
        if before.archived != after.archived:
            changes.append(
                f"**Archived:** `{'Yes' if before.archived else 'No'}` ➔ `{'Yes' if after.archived else 'No'}`"
            )
        if before.locked != after.locked:
            changes.append(
                f"**Locked:** `{'Yes' if before.locked else 'No'}` ➔ `{'Yes' if after.locked else 'No'}`"
            )
        if before.auto_archive_duration != after.auto_archive_duration:
            changes.append(
                f"**Auto Archive Duration:** `{before.auto_archive_duration} minutes` ➔ `{after.auto_archive_duration} minutes`"
            )

        if len(changes) == 0:
            return

        embed = discord.Embed(
            title="Thread Updated",
            description=(
                f"**Name:** `{after.name}`\n"
                + f"**ID:** `{after.id}`\n"
                + (
                    f"**Channel:** {after.parent.mention} (`#{after.parent.name}`, `{after.parent.id}`)\n\n"
                    if after.parent
                    else "**Channel:** `Unknown`\n\n"
                )
                + "\n".join(changes)
            ),
            colour=discord.Colour.yellow(),
            timestamp=discord.utils.utcnow(),
        )

        if after.owner:
            embed.set_author(
                name=f"@{after.owner.name}",
                icon_url=after.owner.display_avatar.url,
            )

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("thread_update")),
            embed,
        )

    # FIXME: get user who deleted thread
    async def thread_delete(self, payload: discord.RawThreadDeleteEvent) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("thread_delete"):
            return

        if payload.thread:
            embed = discord.Embed(
                title="Thread Deleted",
                description=(
                    f"**Name:** `{payload.thread.name}`\n"
                    + f"**ID:** `{payload.thread.id}`\n"
                    + f"**Channel:** {payload.thread.parent.mention} (`#{payload.thread.parent.name}`)\n"
                    if payload.thread.parent
                    else "**Channel:** `Unknown`"
                ),
                colour=discord.Colour.red(),
                timestamp=discord.utils.utcnow(),
            )

            if payload.thread.owner:
                await self._ignored_target(payload.thread.owner, payload.thread.owner_id)
                embed.set_author(
                    name=f"@{payload.thread.owner.name}",
                    icon_url=payload.thread.owner.display_avatar.url,
                )
        else:
            embed = discord.Embed(
                title="Thread Deleted",
                description=(
                    f"**ID:** `{payload.thread_id}`\n"
                    + f"**Channel:** <#{payload.parent_id}> (`#{payload.parent_id}`)\n"
                ),
                colour=discord.Colour.red(),
                timestamp=discord.utils.utcnow(),
            )

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("thread_delete")),
            embed,
        )

    async def voice_join(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        await self._ensure_config()
        await self._ignored_target(member)
        if not self._exists_and_enabled("voice_join"):
            return

        if before.channel is not None or after.channel is None:
            return

        embed = discord.Embed(
            title="Joined Voice Chat",
            description=(
                f"**User:** {member.mention} (`@{member.name}`, `{member.id}`)\n"
                f"**Channel:** {after.channel.mention} (`#{after.channel.name}`, `{after.channel.id}`)\n"
            ),
            colour=discord.Colour.green(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=member.display_avatar.url)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("voice_join")),
            embed,
        )

    async def voice_leave(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        await self._ensure_config()
        await self._ignored_target(member)
        if not self._exists_and_enabled("voice_leave"):
            return

        if before.channel is None or after.channel is not None:
            return

        embed = discord.Embed(
            title="Left Voice Chat",
            description=(
                f"**User:** {member.mention} (`@{member.name}`, `{member.id}`)\n"
                f"**Channel:** {before.channel.mention} (`#{before.channel.name}`, `{before.channel.id}`)\n"
            ),
            colour=discord.Colour.red(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=member.display_avatar.url)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("voice_leave")),
            embed,
        )

    async def voice_move(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        await self._ensure_config()
        await self._ignored_target(member)
        if not self._exists_and_enabled("voice_move"):
            return

        if before.channel == after.channel or before.channel is None or after.channel is None:
            return

        embed = discord.Embed(
            title="Switched Voice Channel",
            description=(
                f"**User:** {member.mention} (`@{member.name}`, `{member.id}`)\n"
                f"**From:** {before.channel.mention} (`#{before.channel.name}`, `{before.channel.id}`)\n"
                f"**To:** {after.channel.mention} (`#{after.channel.name}`, `{after.channel.id}`)\n"
            ),
            colour=discord.Colour.light_grey(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=member.display_avatar.url)

        log = await self._get_audit_log_entry(discord.AuditLogAction.member_move)
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("voice_move")),
            embed,
        )

    async def voice_mute(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        await self._ensure_config()
        await self._ignored_target(member)
        if not self._exists_and_enabled("voice_mute"):
            return

        if before.mute == after.mute:
            return

        if not after.mute:
            return

        embed = discord.Embed(
            title="Server Member VC Muted",
            description=(
                f"**User:** {member.mention} (`@{member.name}`)\n"
                f"**ID:** `{member.id}`\n"
                + f"**In Channel:** {after.channel.mention} (`#{after.channel.name}`, `{after.channel.id}`)\n"
                if after.channel
                else "**In Channel:** `Unknown`"
            ),
            colour=discord.Colour.red(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=member.display_avatar.url)

        log = await self._get_audit_log_entry(discord.AuditLogAction.member_update, target=member)
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("voice_mute")),
            embed,
        )

    async def voice_unmute(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        await self._ensure_config()
        await self._ignored_target(member)
        if not self._exists_and_enabled("voice_unmute"):
            return

        if before.mute == after.mute:
            return

        if after.mute:
            return

        embed = discord.Embed(
            title="Server Member VC Unmuted",
            description=(
                f"**User:** {member.mention} (`@{member.name}`)\n"
                f"**ID:** `{member.id}`\n"
                + f"**In Channel:** {after.channel.mention} (`#{after.channel.name}`, `{after.channel.id}`)\n"
                if after.channel
                else "**In Channel:** `Unknown`"
            ),
            colour=discord.Colour.green(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=member.display_avatar.url)

        log = await self._get_audit_log_entry(discord.AuditLogAction.member_update, target=member)
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("voice_unmute")),
            embed,
        )

    async def voice_deafen(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        await self._ensure_config()
        await self._ignored_target(member)
        if not self._exists_and_enabled("voice_deafen"):
            return

        if before.deaf == after.deaf:
            return

        if not after.deaf:
            return

        embed = discord.Embed(
            title="Server Member VC Deafened",
            description=(
                f"**User:** {member.mention} (`@{member.name}`)\n"
                f"**ID:** `{member.id}`\n"
                + f"**In Channel:** {after.channel.mention} (`#{after.channel.name}`, `{after.channel.id}`)\n"
                if after.channel
                else "**In Channel:** `Unknown`"
            ),
            colour=discord.Colour.red(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=member.display_avatar.url)

        log = await self._get_audit_log_entry(discord.AuditLogAction.member_update, target=member)
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("voice_deafen")),
            embed,
        )

    async def voice_undeafen(
        self,
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        await self._ensure_config()
        await self._ignored_target(member)
        if not self._exists_and_enabled("voice_undeafen"):
            return

        if before.deaf == after.deaf:
            return

        if after.deaf:
            return

        embed = discord.Embed(
            title="Server Member VC Undeafened",
            description=(
                f"**User:** {member.mention} (`@{member.name}`)\n"
                f"**ID:** `{member.id}`\n"
                + f"**In Channel:** {after.channel.mention} (`#{after.channel.name}`, `{after.channel.id}`)\n"
                if after.channel
                else "**In Channel:** `Unknown`"
            ),
            colour=discord.Colour.green(),
            timestamp=discord.utils.utcnow(),
        )
        embed.set_thumbnail(url=member.display_avatar.url)

        log = await self._get_audit_log_entry(discord.AuditLogAction.member_update, target=member)
        await self._add_user_footer(embed, log)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("voice_undeafen")),
            embed,
        )

    async def webhook_create(self, entry: discord.AuditLogEntry) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("webhook_create"):
            return

        embed = discord.Embed(
            title="Webhook Created",
            description=(
                f"**Name:** `{entry.after.name}`\n"
                f"**ID:** `{entry.target.id if entry.target else 'Unknown'}`\n"
                f"**Channel:** {f'{entry.after.channel.mention} (`#{entry.after.channel.name}`, `{entry.after.channel.id}`)' if entry.after.channel else '`Unknown`'}"
            ),
            colour=discord.Colour.green(),
            timestamp=entry.created_at,
        )
        await self._add_user_footer(embed, entry)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("webhook_create")),
            embed,
        )

    async def webhook_name_update(
        self, entry: discord.AuditLogEntry, webhook: discord.Webhook | None
    ) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("webhook_name_update"):
            return

        if (
            not hasattr(entry.before, "name")
            or not hasattr(entry.after, "name")
            or not entry.before.name
            or not entry.after.name
            or entry.before.name == entry.after.name
        ):
            return

        embed = discord.Embed(
            title="Webhook Name Updated",
            description=(
                f"**Name:** `{entry.before.name}` ➔ `{entry.after.name}`\n"
                f"**ID:** `{entry.target.id if entry.target else 'Unknown'}`\n"
                f"**Channel:** {f'{webhook.channel.mention} (`#{webhook.channel.name}`, `{webhook.channel_id}`)' if webhook and webhook.channel else '`Unknown`'}"
            ),
            colour=discord.Colour.yellow(),
            timestamp=entry.created_at,
        )
        await self._add_user_footer(embed, entry)

        if webhook and webhook.display_avatar:
            embed.set_thumbnail(url=webhook.display_avatar.url)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("webhook_name_update")
            ),
            embed,
        )

    async def webhook_icon_update(
        self, entry: discord.AuditLogEntry, webhook: discord.Webhook | None
    ) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("webhook_icon_update"):
            return

        if (
            not hasattr(entry.before, "avatar") and not hasattr(entry.after, "avatar")
        ) or entry.before.avatar == entry.after.avatar:
            return

        embed = discord.Embed(
            title="Webhook Icon Updated",
            description=(
                f"**Name:** `{webhook.name if webhook and webhook.name else 'Unknown'}`\n"
                f"**ID:** `{entry.target.id if entry.target else 'Unknown'}`\n"
                f"**Channel:** {f'{webhook.channel.mention} (`#{webhook.channel.name}`, `{webhook.channel_id}`)' if webhook and webhook.channel else '`Unknown`'}"
            ),
            colour=discord.Colour.yellow(),
            timestamp=entry.created_at,
        )
        await self._add_user_footer(embed, entry)

        if not embed.description:
            embed.description = ""

        embed.description += (
            f"\n\n**Old Icon:** [Link]({entry.before.avatar.url})"
            if entry.before.avatar
            else "\n\n**Old Icon:** `None`"
        )
        embed.description += (
            f"\n**New Icon:** [Link]({entry.after.avatar.url})"
            if entry.after.avatar
            else "\n**New Icon:** `None`"
        )

        if webhook and webhook.display_avatar:
            embed.set_thumbnail(url=webhook.display_avatar.url)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("webhook_icon_update")
            ),
            embed,
        )

    async def webhook_channel_update(
        self, entry: discord.AuditLogEntry, webhook: discord.Webhook | None
    ) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("webhook_channel_update"):
            return

        if (
            not hasattr(entry.before, "channel")
            or not hasattr(entry.after, "channel")
            or not entry.before.channel
            or not entry.after.channel
            or entry.before.channel.id == entry.after.channel.id
        ):
            return

        embed = discord.Embed(
            title="Webhook Channel Updated",
            description=(
                f"**Name:** `{webhook.name if webhook and webhook.name else 'Unknown'}`\n"
                f"**ID:** `{entry.target.id if entry.target else 'Unknown'}`\n\n"
                f"**Old Channel:** {f'{entry.before.channel.mention} (`#{entry.before.channel.name}`, `{entry.before.channel.id}`)' if entry.before.channel else '`Unknown`'}\n"
                f"**New Channel:** {f'{entry.after.channel.mention} (`#{entry.after.channel.name}`, `{entry.after.channel.id}`)' if entry.after.channel else '`Unknown`'}"
            ),
            colour=discord.Colour.yellow(),
            timestamp=entry.created_at,
        )
        await self._add_user_footer(embed, entry)

        if webhook and webhook.display_avatar:
            embed.set_thumbnail(url=webhook.display_avatar.url)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("webhook_channel_update")
            ),
            embed,
        )

    async def webhook_delete(self, entry: discord.AuditLogEntry) -> None:
        await self._ensure_config()
        if not self._exists_and_enabled("webhook_delete"):
            return

        embed = discord.Embed(
            title="Webhook Deleted",
            description=(
                f"**Name:** `{entry.before.name or 'Unknown'}`\n"
                f"**ID:** `{entry.target.id if entry.target else 'Unknown'}`\n"
                f"**Channel:** {f'{entry.before.channel.mention} (`#{entry.before.channel.name}`, `{entry.before.channel.id}`)' if entry.before.channel else '`Unknown`'}"
            ),
            colour=discord.Colour.red(),
            timestamp=entry.created_at,
        )
        await self._add_user_footer(embed, entry)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("webhook_delete")),
            embed,
        )

    async def titanium_warn(
        self,
        case: ModCase,
        creator: discord.User | discord.Member | discord.ClientUser,
        target: discord.User | discord.Member,
        dm_success: bool,
        dm_error: str,
    ) -> None:
        await self._ensure_config()
        await self._ignored_target(target)
        self._ignored_creator(creator)

        if not self._exists_and_enabled("titanium_warn"):
            return

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("titanium_warn")),
            warned(self.bot, target, creator, case, dm_success, dm_error, log=True),
        )

    async def titanium_mute(
        self,
        case: ModCase,
        creator: discord.User | discord.Member | discord.ClientUser,
        target: discord.User | discord.Member,
        dm_success: bool,
        dm_error: str,
    ) -> None:
        await self._ensure_config()
        await self._ignored_target(target)
        self._ignored_creator(creator)

        if not self._exists_and_enabled("titanium_mute"):
            return

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("titanium_mute")),
            muted(self.bot, target, creator, case, dm_success, dm_error, log=True),
        )

    async def titanium_unmute(
        self,
        case: ModCase,
        creator: discord.User | discord.Member | discord.ClientUser,
        target: discord.User | discord.Member,
        dm_success: bool,
        dm_error: str,
    ) -> None:
        await self._ensure_config()
        await self._ignored_target(target)
        self._ignored_creator(creator)

        if not self._exists_and_enabled("titanium_unmute"):
            return

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("titanium_unmute")),
            unmuted(self.bot, target, creator, case, dm_success, dm_error, log=True),
        )

    async def titanium_kick(
        self,
        case: ModCase,
        creator: discord.User | discord.Member | discord.ClientUser,
        target: discord.User | discord.Member,
        dm_success: bool,
        dm_error: str,
    ) -> None:
        await self._ensure_config()
        await self._ignored_target(target, resolve_member=False)
        self._ignored_creator(creator)

        if not self._exists_and_enabled("titanium_kick"):
            return

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("titanium_kick")),
            kicked(self.bot, target, creator, case, dm_success, dm_error, log=True),
        )

    async def titanium_ban(
        self,
        case: ModCase,
        creator: discord.User | discord.Member | discord.ClientUser,
        target: discord.User | discord.Member,
        dm_success: bool,
        dm_error: str,
    ) -> None:
        await self._ensure_config()
        await self._ignored_target(target, resolve_member=False)
        self._ignored_creator(creator)

        if not self._exists_and_enabled("titanium_ban"):
            return

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("titanium_ban")),
            banned(self.bot, target, creator, case, dm_success, dm_error, log=True),
        )

    async def titanium_unban(
        self,
        creator: discord.User | discord.Member | discord.ClientUser,
        target: discord.User | discord.Member,
        case: ModCase,
    ) -> None:
        await self._ensure_config()
        await self._ignored_target(target, resolve_member=False)
        self._ignored_creator(creator)

        if not self._exists_and_enabled("titanium_unban"):
            return

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(self.config.logging_settings.channels.get("titanium_unban")),
            unbanned(self.bot, target, creator, case, log=True),
        )

    async def titanium_case_comment(
        self, case: ModCase, creator: discord.Member, comment: str
    ) -> None:
        await self._ensure_config()
        self._ignored_creator(creator)
        if not self._exists_and_enabled("titanium_case_comment"):
            return

        embed = discord.Embed(
            title=f"Comment added to `{case.id}`",
            description=comment,
            colour=discord.Colour.green(),
            timestamp=discord.utils.utcnow(),
        )

        embed.set_footer(text=f"@{creator.name}", icon_url=creator.display_avatar.url)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("titanium_case_comment")
            ),
            embed=embed,
        )

    async def titanium_case_delete(
        self, case: ModCase, deleted_by: discord.Member | None = None
    ) -> None:
        await self._ensure_config()
        self._ignored_creator(deleted_by)
        if not self._exists_and_enabled("titanium_case_delete"):
            return

        embed = discord.Embed(
            title=f"Case `{case.id}` Deleted",
            description=f"Created: {format_dt(case.time_created, style='R')}\nCreator: <@{case.creator_user_id}> (`{case.creator_user_id}`)\nDescription: `{case.description}`",
            colour=discord.Colour.red(),
            timestamp=discord.utils.utcnow(),
        )

        if deleted_by:
            embed.set_footer(text=f"@{deleted_by.name}", icon_url=deleted_by.display_avatar.url)

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("titanium_case_comment")
            ),
            embed=embed,
        )

    def __generate_action_str(self, action: AutomodAction) -> str:
        action_str = f"- **{action.type.replace('_', ' ').capitalize()}**"

        if action.type in [
            AutomodActionType.ADD_ROLE,
            AutomodActionType.REMOVE_ROLE,
            AutomodActionType.TOGGLE_ROLE,
        ]:
            action_str += f" - `{len(action.role_ids)}` roles"
        elif action.type in [
            AutomodActionType.MUTE,
            AutomodActionType.KICK,
            AutomodActionType.BAN,
        ]:
            duration_str = naturaldelta(action.duration) if action.duration else "Permenant"
            action_str += f" - `{duration_str}`: `{shorten(escape_markdown(action.reason), 50) if action.reason else 'No reason provided'}`"
        elif action.type == AutomodActionType.WARN:
            action_str += f" - `{shorten(escape_markdown(action.reason), 50) if action.reason else 'No reason provided'}`"

        return action_str

    async def titanium_automod_trigger(
        self,
        rules: list[AutomodRule],
        successful_actions: list[AutomodAction],
        failed_actions: dict[AutomodAction, str],
        message: discord.Message,
    ) -> None:
        await self._ensure_config()
        await self._ignored_target(message.author)
        if not self._exists_and_enabled("titanium_automod_trigger"):
            return

        if isinstance(message.channel, (discord.DMChannel, discord.GroupChannel)):
            return

        embed = discord.Embed(
            title="Titanium Automod Triggered",
            description=f"{message.author.mention} (`@{message.author.name}`, `{message.author.id}`) triggered automod in {message.channel.mention}"
            f"({f'`#{message.channel.name}`, ' if not isinstance(message.channel, discord.PartialMessageable) else ''}`{message.channel.id}`).",
            colour=discord.Colour.red(),
            timestamp=discord.utils.utcnow(),
        )

        embed.add_field(
            name="Triggered Rules",
            value="\n".join(
                f"- `{escape_markdown(rule.rule_name or f'Rule {i}')}` (`{len(rule.criteria)}` criteria, `{len(rule.actions)}` actions)"
                for i, rule in enumerate(rules, start=1)
            ),
            inline=False,
        )

        if successful_actions:
            embed.add_field(
                name="Successful Actions",
                value="\n".join(
                    [self.__generate_action_str(action) for action in successful_actions]
                ),
                inline=False,
            )

        if failed_actions:
            embed.add_field(
                name="Failed Actions",
                value="\n".join(
                    [
                        f"{self.__generate_action_str(action)} - `{reason}`"
                        for action, reason in failed_actions.items()
                    ]
                ),
                inline=False,
            )

        embed.add_field(
            name="Message Content",
            value=shorten_preserve(message.clean_content, width=1024),
            inline=False,
        )

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("titanium_automod_trigger")
            ),
            embed=embed,
        )

    async def titanium_bouncer_trigger(
        self,
        rules: list[BouncerRule],
        successful_actions: list[BouncerAction],
        failed_actions: dict[BouncerAction, str],
        member: discord.Member,
    ) -> None:
        await self._ensure_config()
        await self._ignored_target(member)
        if not self._exists_and_enabled("titanium_bouncer_trigger"):
            return

        embed = discord.Embed(
            title="Titanium Bouncer Triggered",
            description=f"{member.mention} (`@{member.name}`, `{member.id}`) triggered bouncer.",
            colour=discord.Colour.red(),
            timestamp=discord.utils.utcnow(),
        )

        embed.add_field(
            name="Triggered Rules",
            value="\n".join(
                f"- `{escape_markdown(rule.rule_name or f'Rule {i}')}` (`{len(rule.criteria)}` criteria, `{len(rule.actions)}` actions)"
                for i, rule in enumerate(rules, start=1)
            ),
        )

        if successful_actions:
            embed.add_field(
                name="Successful Actions",
                value="\n".join(
                    [self.__generate_action_str(action) for action in successful_actions]
                ),
                inline=False,
            )

        if failed_actions:
            embed.add_field(
                name="Failed Actions",
                value="\n".join(
                    [
                        f"{self.__generate_action_str(action)} - `{reason}`"
                        for action, reason in failed_actions.items()
                    ]
                ),
                inline=False,
            )

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("titanium_bouncer_trigger")
            ),
            embed=embed,
        )

    async def titanium_confession(
        self,
        interaction: discord.Interaction["TitaniumBot"],
        confession_channel: discord.abc.GuildChannel,
        message: str,
        image: discord.Attachment | None,
    ) -> None:
        await self._ensure_config()
        self._ignored_creator(interaction.user)
        if not self._exists_and_enabled("titanium_confession"):
            return

        if isinstance(interaction.channel, (discord.DMChannel, discord.GroupChannel)):
            return

        embed = discord.Embed(
            title="Confession Created",
            description=(
                f"**User:** {interaction.user.mention} (`@{interaction.user.name}`, `{interaction.user.id}`)\n"
                + (
                    f"**Channel:** {interaction.channel.mention} (`#{interaction.channel.name}`, `{interaction.channel.id}`)\n"
                    if interaction.channel
                    else "**Channel:** `Unknown`\n"
                )
                + f"**Message ID:** `{interaction.id}`"
            ),
            colour=discord.Colour.green(),
            timestamp=discord.utils.utcnow(),
        )

        embed.add_field(
            name="Content",
            value=shorten(message or "*No content*", width=1024),
            inline=False,
        )

        if image:
            embed.set_image(url=image.url)

        view = discord.ui.View()
        view.add_item(
            discord.ui.Button(
                label="Jump to Channel",
                url=confession_channel.jump_url,
                style=discord.ButtonStyle.url,
            )
        )

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("titanium_confession")
            ),
            embed=embed,
            view=view,
        )

    async def titanium_anon_poll(
        self,
        poll: AnonymousPoll,
        poll_creator: discord.User | discord.Member,
        poll_message: discord.Message,
        attachment: discord.Attachment | None,
    ) -> None:
        if not isinstance(poll_message.channel, discord.abc.GuildChannel):
            raise TypeError("Message channel is not a guild channel")

        await self._ensure_config()
        self._ignored_creator(poll_creator)
        if not self._exists_and_enabled("titanium_anon_poll"):
            return

        embed = discord.Embed(
            title="Anonymous Poll Created",
            description=f"**ID:** `{poll_message.id}`\n"
            f"**Channel:** {poll_message.channel.mention} (`{poll_message.channel.id}`)\n"
            f"**Author:** {poll_creator.mention} (`{poll_creator.id}`)\n"
            f"**Question:** `{poll.content.replace('`', '\\`')}`",
            colour=discord.Colour.green(),
            timestamp=discord.utils.utcnow(),
        )

        choice_strs = []
        for i, choice in enumerate(poll.choices, start=1):
            # shorten is a hack fix to remove new lines, these already have a 100 char limit
            choice_strs.append(f"{i}. `{shorten(choice, width=100)}`")

        embed.add_field(
            name="Choices",
            value="\n".join(choice_strs),
            inline=False,
        )

        view = discord.ui.View()
        view.add_item(
            discord.ui.Button(
                label="Jump to Channel",
                url=poll_message.channel.jump_url,
                style=discord.ButtonStyle.url,
            )
        )

        if attachment and attachment.content_type and attachment.content_type.startswith("image/"):
            embed.set_image(url=attachment.url)
        elif attachment and (
            not attachment.content_type or attachment.content_type.startswith("video/")
        ):
            view.add_item(
                discord.ui.Button(
                    label="View Attachment",
                    url=poll.image_url,
                    style=discord.ButtonStyle.url,
                )
            )

        assert self.config is not None and self.config.logging_settings is not None
        await self._send_to_webhook(
            await self._find_webhook(
                self.config.logging_settings.channels.get("titanium_anon_poll")
            ),
            embed=embed,
            view=view,
        )

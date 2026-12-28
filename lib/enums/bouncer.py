from enum import StrEnum


class BouncerEventType(StrEnum):
    JOIN = "join"
    UPDATE = "update"
    REACTION = "reaction"


class BouncerCriteriaType(StrEnum):
    USERNAME = "username"
    TAG = "tag"
    AGE = "age"
    AVATAR = "avatar"
    VERIFIED = "verified"
    USERNAME_GENERAL = "username_general"
    USERNAME_LGBTQ = "username_lgbtq"
    USERNAME_RACIAL = "username_racial"
    USERNAME_RELIGIOUS = "username_religious"
    USERNAME_SEXUAL = "username_sexual"
    USERNAME_SHOCK = "username_shock"


class BouncerActionType(StrEnum):
    WARN = "warn"
    MUTE = "mute"
    KICK = "kick"
    BAN = "ban"
    RESET_NICK = "reset_nick"
    ADD_ROLE = "add_role"
    REMOVE_ROLE = "remove_role"
    TOGGLE_ROLE = "toggle_role"

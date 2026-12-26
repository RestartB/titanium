from prometheus_client import Counter, Gauge, Histogram

ws_latency_now = Gauge("dc_ws_latency_now", "Discord Websocket latency - live")
api_latency_now = Gauge("dc_api_latency_now", "Discord API latency - live")
ws_latency = Histogram("dc_ws_latency", "Discord Websocket latency")
api_latency = Histogram("dc_api_latency", "Discord API latency")

user_installs = Gauge("user_installs", "Amount of user installs")
guild_installs = Gauge("guild_installs", "Amount of guild installs / total guild count")
guild_member_count = Gauge("guild_member_count", "Amount of members across all guilds")

scheduled_task_amounts = Gauge("scheduled_task_amount", "Amount of pending scheduled tasks")
mod_case_amounts = Gauge("stored_mod_cases", "Amount of stored mod cases in database")
guild_config_amounts = Gauge("stored_guild_configs", "Amount of stored guild configs in database")

scheduled_tasks_queue_length = Gauge(
    "scheduled_task_queue_length", "Amount of scheduled tasks in the processing queue"
)

commands_counter = Counter(
    "commands_executed",
    "Total commands executed",
    ["name", "type"],
)

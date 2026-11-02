"""Hosted account tables share the SQL project's metadata and engine."""

from sqlalchemy import Boolean, Column, Index, Integer, Table, Text

from mentor.storage.sql_store import metadata

users = Table(
    "users",
    metadata,
    Column("email", Text, primary_key=True),
    Column("name", Text, nullable=False),
    Column("role", Text, nullable=False),
    Column("status", Text, nullable=False),
    Column("expires_at", Text),
    Column("key_policy", Text, nullable=False),
    Column("monthly_token_quota", Integer, nullable=False),
    Column("sessions_revoked_before", Integer, nullable=False, default=0, server_default="0"),
    Column("created_at", Text, nullable=False),
    Column("updated_at", Text, nullable=False),
)
sessions = Table(
    "sessions",
    metadata,
    Column("email", Text, primary_key=True),
    Column("session_id", Text, nullable=False),
    Column("login_iat", Integer, nullable=False),
    Column("device_label", Text, nullable=False),
    Column("ua_hash", Text, nullable=False),
    Column("started_at", Text, nullable=False),
    Column("last_seen", Text, nullable=False),
)
usage = Table(
    "usage",
    metadata,
    Column("row_id", Integer, primary_key=True, autoincrement=True),
    Column("email", Text, nullable=False),
    Column("ts", Text, nullable=False),
    Column("provider", Text, nullable=False),
    Column("model", Text, nullable=False),
    Column("key_source", Text, nullable=False),
    Column("input_tokens", Integer, nullable=False),
    Column("output_tokens", Integer, nullable=False),
    Column("estimated", Boolean, nullable=False),
    Column("ok", Boolean, nullable=False),
    Column("error_kind", Text),
)
Index("ix_usage_email_ts", usage.c.email, usage.c.ts)
audit = Table(
    "audit",
    metadata,
    Column("row_id", Integer, primary_key=True, autoincrement=True),
    Column("ts", Text, nullable=False),
    Column("admin_email", Text, nullable=False),
    Column("action", Text, nullable=False),
    Column("target", Text, nullable=False),
    Column("detail", Text, nullable=False),
)
app_settings = Table(
    "app_settings",
    metadata,
    Column("name", Text, primary_key=True),
    Column("value_json", Text, nullable=False),
    Column("updated_at", Text, nullable=False),
)

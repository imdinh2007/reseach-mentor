"""Admin dashboard; all authority checks and database changes live in services."""

from __future__ import annotations

import json
import logging
from datetime import UTC, date, datetime

import pandas as pd
import streamlit as st
from streamlit.runtime.scriptrunner_utils.exceptions import ScriptControlException

from mentor.hosted import admin
from mentor.hosted.access import expiry_label
from mentor.hosted.authorization import _account_store, authorize
from mentor.hosted.secrets import secret_section
from mentor.i18n import t
from mentor.storage.backend import StoreError

TABS = ("users", "sessions", "usage", "projects", "practice", "audit", "settings")
logger = logging.getLogger(__name__)


def _bootstrap():
    value = secret_section("admin").get("emails", [])
    return [str(email).strip().lower() for email in value]


def _show_result():
    result = st.session_state.get("adm-message")
    if result:
        kind, message = result
        getattr(st, kind)(message)


def _fresh_admin_session():
    """Privileged buttons recheck this browser session before touching the database."""
    cfg = st.session_state.get("adm-cfg")
    actor = st.session_state.get("_hosted_email")
    if cfg is None or not actor:
        return False
    try:
        decision = authorize(cfg, fresh=True)
    except Exception:
        return False
    return decision.status == "ok" and decision.email == actor


def _callback(service_name, args=(), kwargs=None, success=None):
    """Run a role-checked service callback and keep only a safe UI message."""
    kwargs = kwargs or {}
    if not _fresh_admin_session():
        st.session_state["adm-message"] = ("error", t("admin.not_allowed"))
        return
    try:
        result = getattr(admin, service_name)(
            st.session_state["adm-store"],
            st.session_state["_hosted_email"],
            *args,
            bootstrap_emails=_bootstrap(),
            **kwargs,
        )
        st.session_state["adm-message"] = ("success", success or t("admin.updated"))
        st.session_state.pop("adm-result", None)
        if result is not None:
            st.session_state["adm-result"] = result
    except admin.PermissionDenied:
        st.session_state["adm-message"] = ("error", t("admin.not_allowed"))
    except ValueError as exc:
        key = {
            "invalid role": "admin.invalid_role",
            "invalid status": "admin.invalid_status",
            "invalid key policy": "admin.invalid_key_policy",
            "invalid quota": "admin.invalid_quota",
            "invalid expiry date": "admin.invalid_expiry",
            "invalid name": "admin.invalid_name",
            "invalid maintenance setting": "admin.invalid_maintenance",
        }.get(str(exc), "admin.db_unavailable")
        st.session_state["adm-message"] = ("error", t(key))
    except StoreError as exc:
        st.session_state["adm-message"] = (
            "error",
            t("admin.not_found" if exc.kind == "not_found" else "admin.db_unavailable"),
        )
    except Exception:
        st.session_state["adm-message"] = ("error", t("admin.db_unavailable"))


def _add_users_callback():
    if not _fresh_admin_session():
        st.session_state["adm-message"] = ("error", t("admin.not_allowed"))
        return
    try:
        result = admin.add_users(
            st.session_state["adm-store"],
            st.session_state["_hosted_email"],
            st.session_state.get("adm-add-text", ""),
            bootstrap_emails=_bootstrap(),
        )
        st.session_state["adm-add-result"] = result
        st.session_state["adm-message"] = ("success", t("admin.updated"))
    except admin.PermissionDenied:
        st.session_state["adm-message"] = ("error", t("admin.not_allowed"))
    except StoreError as exc:
        st.session_state["adm-message"] = (
            "error",
            t("admin.not_found" if exc.kind == "not_found" else "admin.db_unavailable"),
        )
    except Exception:
        st.session_state["adm-message"] = ("error", t("admin.db_unavailable"))


def _view_project_callback():
    if not _fresh_admin_session():
        st.session_state["adm-message"] = ("error", t("admin.not_allowed"))
        return
    try:
        owner, project_id = st.session_state["adm-project"]
        project = admin.view_project(
            st.session_state["adm-store"],
            st.session_state["_hosted_email"],
            owner,
            project_id,
            bootstrap_emails=_bootstrap(),
        )
        from mentor.export.markdown import project_to_markdown

        language = st.session_state.get("ui_language", "en")
        st.session_state["adm-view"] = project_to_markdown(project, language)
        st.session_state["adm-message"] = ("success", t("admin.updated"))
    except admin.PermissionDenied:
        st.session_state["adm-message"] = ("error", t("admin.not_allowed"))
    except StoreError as exc:
        st.session_state["adm-message"] = (
            "error",
            t("admin.not_found" if exc.kind == "not_found" else "admin.db_unavailable"),
        )
    except Exception:
        st.session_state["adm-message"] = ("error", t("admin.project_error"))


def _close_project():
    st.session_state.pop("adm-view", None)


def _tab_changed():
    # A project view is limited to the tab where it was opened.
    st.session_state.pop("adm-view", None)


def _display_user(row, bootstrap):
    result = dict(row)
    if row["email"] in bootstrap:
        result["role"] = t("admin.owner_list")
    else:
        result["role"] = t("admin.admin" if row["role"] == "admin" else "admin.student")
    result["status"] = t(f"admin.{row['status']}")
    result["expires_at"] = expiry_label(row.get("expires_at"))
    return result


def _stage_title(stage_id):
    from mentor.i18n import stage_title
    from mentor.stages import stage_by_id

    try:
        return stage_title(stage_by_id(stage_id))
    except KeyError:
        return stage_id


def _skill_title(skill):
    if not isinstance(skill, str) or not skill:
        skill = "unknown"
    key = f"gym.skill.{skill}"
    try:
        translated = t(key)
    except KeyError:
        return skill.replace("_", " ")
    return skill.replace("_", " ") if translated == key else translated


def _practice_day(value):
    if not isinstance(value, str) or not value:
        return "—"
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return "—"
    parsed = parsed.replace(tzinfo=UTC) if parsed.tzinfo is None else parsed.astimezone(UTC)
    return parsed.date().isoformat()


def _users(store, actor, bootstrap):
    rows = admin.list_users(store, actor, bootstrap)
    month_rows = _month_tokens(store, actor, bootstrap, rows)
    st.text_input(t("admin.filter"), key="adm-filter")
    query = st.session_state.get("adm-filter", "").casefold()
    visible = [row for row in rows if query in (row["email"] + " " + row["name"]).casefold()]
    table = []
    for row in visible:
        item = _display_user(row, bootstrap)
        item["tokens_used"] = month_rows.get(row["email"], 0)
        table.append(
            {
                "email": item["email"],
                "name": item["name"],
                "role": item["role"],
                "status": item["status"],
                "access_ends": item["expires_at"],
                "key_policy": t(
                    "admin.policy_student" if item["key_policy"] == "student" else "admin.policy_owner"
                ),
                "monthly_quota": item["monthly_token_quota"],
                "tokens_used": item["tokens_used"],
                "created": item["created_at"],
            }
        )
    st.dataframe(
        pd.DataFrame(table).rename(
            columns={
                "email": t("admin.email"),
                "name": t("admin.name"),
                "role": t("admin.role"),
                "status": t("admin.status"),
                "access_ends": t("admin.access_ends"),
                "key_policy": t("admin.key_policy"),
                "monthly_quota": t("admin.quota"),
                "tokens_used": t("admin.tokens_used"),
                "created": t("admin.created"),
            }
        ),
        hide_index=True,
        width="stretch",
        column_config={
            t("admin.created"): st.column_config.DatetimeColumn(t("admin.created")),
            t("admin.quota"): st.column_config.NumberColumn(t("admin.quota"), format="%,d"),
            t("admin.tokens_used"): st.column_config.NumberColumn(t("admin.tokens_used"), format="%,d"),
        },
    )
    defaults = admin.get_settings(store, actor, bootstrap).get("defaults") or {
        "key_policy": "student",
        "monthly_token_quota": 200000,
    }
    st.caption(
        t(
            "admin.defaults_caption",
            policy=t("admin.policy_student" if defaults["key_policy"] == "student" else "admin.policy_owner"),
            quota=f"{defaults['monthly_token_quota']:,}",
        )
    )
    with st.form("adm-add-form"):
        st.text_area(t("admin.paste_emails"), key="adm-add-text")
        st.form_submit_button(t("admin.add"), on_click=_add_users_callback)
    result = st.session_state.pop("adm-add-result", None)
    if result:
        st.code(
            t(
                "admin.add_result",
                count=len(result["added"]),
                added=", ".join(result["added"]) or "0",
                already=", ".join(result["already_listed"]) or "—",
                invalid=", ".join(result["invalid"]) or "—",
            )
        )
    _edit_form(rows, store, actor, bootstrap)
    if rows:
        target = st.selectbox(t("admin.remove"), [row["email"] for row in rows], key="adm-remove-user")
        st.caption(t("admin.remove_caption"))
        confirmed = st.checkbox(t("admin.confirm"), key="adm-remove-confirm")
        st.button(
            t("admin.remove"),
            key="adm-remove-button",
            disabled=not confirmed,
            on_click=_callback,
            args=("remove_user", (target,)),
        )
        st.button(
            t("admin.sign_out_everywhere"),
            key="adm-user-signout",
            on_click=_callback,
            args=("sign_out_everywhere", (target,), None, t("admin.signed_out")),
        )
    _show_result()


def _month_tokens(store, actor, bootstrap, rows):
    return admin.month_usage_totals(store, actor, bootstrap)


def _edit_form(rows, store, actor, bootstrap):
    if not rows:
        return
    emails = [row["email"] for row in rows]
    chosen = st.selectbox(
        t("admin.edit_user"),
        emails,
        key="adm-edit-email",
        format_func=lambda email: email + " · " + next((r["name"] for r in rows if r["email"] == email), ""),
        on_change=_initialize_edit_widgets,
        args=(rows,),
    )
    selected = next(row for row in rows if row["email"] == chosen)
    if st.session_state.get("adm-edit-current") != chosen:
        _initialize_edit_widgets(rows, chosen=chosen)
    protected = chosen in bootstrap or chosen == actor
    with st.form("adm-edit-form"):
        st.text_input(t("admin.name"), key="adm-edit-name")
        st.selectbox(
            t("admin.role"),
            ["student", "admin"],
            key="adm-edit-role",
            disabled=protected,
            format_func=lambda value: t("admin.student" if value == "student" else "admin.admin"),
        )
        st.selectbox(
            t("admin.status"),
            ["active", "suspended"],
            key="adm-edit-status",
            disabled=protected,
            format_func=lambda value: t("admin.active" if value == "active" else "admin.suspended"),
        )
        st.checkbox(t("admin.no_end"), key="adm-edit-noend", disabled=protected)
        st.date_input(
            t("admin.access_ends"),
            key="adm-edit-end",
            disabled=protected,
        )
        st.selectbox(
            t("admin.key_policy"),
            ["student", "owner"],
            key="adm-edit-policy",
            format_func=lambda value: t(
                "admin.policy_student" if value == "student" else "admin.policy_owner"
            ),
        )
        st.number_input(t("admin.quota"), min_value=0, step=10000, key="adm-edit-quota")
        if protected:
            st.caption(t("admin.protected"))
        st.form_submit_button(t("admin.save"), on_click=_save_user_changes, args=(selected,))


def _save_user_changes(selected):
    target = st.session_state["adm-edit-email"]
    fields = {
        "name": st.session_state["adm-edit-name"],
        "role": st.session_state["adm-edit-role"],
        "status": st.session_state["adm-edit-status"],
        "expires_at": None
        if st.session_state["adm-edit-noend"]
        else st.session_state["adm-edit-end"].isoformat(),
        "key_policy": st.session_state["adm-edit-policy"],
        "monthly_token_quota": st.session_state["adm-edit-quota"],
    }
    changes = {key: val for key, val in fields.items() if val != selected.get(key)}
    _callback("update_user", (target,), changes, t("admin.updated"))


def _initialize_edit_widgets(rows, chosen=None):
    """Reset keyed edit fields from the selected account before they render."""
    chosen = chosen or st.session_state.get("adm-edit-email")
    selected = next((row for row in rows if row["email"] == chosen), None)
    if not selected:
        return
    st.session_state["adm-edit-current"] = chosen
    try:
        expires = date.fromisoformat(selected["expires_at"]) if selected["expires_at"] else date.today()
    except (TypeError, ValueError):
        expires = date.today()
        st.session_state["adm-message"] = ("error", t("admin.tab_data_error"))
    for suffix, value in (
        ("name", selected["name"]),
        ("role", selected["role"]),
        ("status", selected["status"]),
        ("policy", selected["key_policy"]),
        ("quota", selected["monthly_token_quota"]),
        ("noend", not selected["expires_at"]),
        ("end", expires),
    ):
        st.session_state[f"adm-edit-{suffix}"] = value


def _sessions(store, actor, bootstrap, cfg):
    sessions = admin.list_sessions(store, actor, bootstrap)
    users = {row["email"]: row for row in admin.list_users(store, actor, bootstrap)}
    now = datetime.now(UTC)
    items = []
    for row in sessions:
        last = datetime.fromisoformat(row["last_seen"])
        items.append(
            {
                "email": row["email"],
                "name": users.get(row["email"], {}).get("name", ""),
                "device": row["device_label"],
                "signed_in": row["started_at"],
                "last_seen": (
                    f"{t('admin.minutes_ago', minutes=int((now - last).total_seconds() // 60))} · "
                    f"{last.strftime('%Y-%m-%d %H:%M UTC')}"
                ),
                "status": t(
                    "admin.active_chip"
                    if (now - last).total_seconds() <= 2 * cfg.deploy.session_touch_seconds
                    else "admin.idle_chip"
                ),
            }
        )
    st.dataframe(
        pd.DataFrame(items).rename(
            columns={
                "email": t("admin.email"),
                "name": t("admin.name"),
                "device": t("admin.device"),
                "signed_in": t("admin.signed_in_at"),
                "last_seen": t("admin.last_seen"),
                "status": t("admin.status"),
            }
        ),
        hide_index=True,
        width="stretch",
    )
    st.caption(t("admin.sessions_caption"))
    if sessions:
        target = st.selectbox(
            t("admin.session_user"), [row["email"] for row in sessions], key="adm-session-user"
        )
        confirmed = st.checkbox(t("admin.confirm"), key="adm-session-confirm")
        st.button(
            t("admin.sign_out_everywhere"),
            key="adm-session-signout",
            disabled=not confirmed,
            on_click=_callback,
            args=("sign_out_everywhere", (target,), None, t("admin.signed_out")),
        )
    _show_result()


def _projects(store, actor, bootstrap):
    rows = admin.list_project_meta(store, actor, bootstrap)
    users = {row["email"] for row in admin.list_users(store, actor, bootstrap)}
    st.caption(t("admin.project_privacy"))
    owner_filter = st.text_input(t("admin.filter_owner"), key="adm-project-filter").casefold()
    visible = [row for row in rows if owner_filter in row["owner_email"].casefold()]
    st.dataframe(
        pd.DataFrame(
            [
                {
                    t("admin.owner"): row["owner_email"]
                    + (" · " + t("admin.not_listed") if row["owner_email"] not in users else ""),
                    t("admin.project"): row["name"],
                    t("admin.stage"): _stage_title(row["stage_id"]),
                    t("admin.progress"): row["progress"],
                    t("admin.updated_at"): row["updated_at"],
                }
                for row in visible
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    if visible:
        options = [(r["owner_email"], r["id"]) for r in visible]
        st.selectbox(
            t("admin.project"),
            options,
            format_func=lambda pair: (
                f"{pair[0]} · {next((r['name'] for r in visible if (r['owner_email'], r['id']) == pair), '')}"
            ),
            key="adm-project",
        )
        reason = st.checkbox(t("admin.reason"), key="adm-project-reason")
        st.button(
            t("admin.view_project"),
            key="adm-view-button",
            on_click=_view_project_callback,
            disabled=not reason,
        )
    if st.session_state.get("adm-view"):
        with st.expander(t("admin.view_project"), expanded=True):
            st.code(st.session_state["adm-view"], language="markdown", wrap_lines=True)
            st.button(t("admin.close"), key="adm-view-close", on_click=_close_project)
    _show_result()


def _practice(store, actor, bootstrap):
    today = datetime.now(UTC).date()
    rows = admin.practice_overview(store, actor, today=today, bootstrap_emails=bootstrap)
    practice_labels = {
        "email": t("admin.email"),
        "name": t("admin.name"),
        "attempts": t("admin.attempts"),
        "average_score": t("admin.average_score"),
        "pass_rate": t("admin.pass_rate"),
        "streak": t("admin.streak"),
        "last_practised": t("admin.last_practised"),
        "last_7_days": t("admin.last7_attempts"),
    }
    st.dataframe(
        pd.DataFrame(
            [
                {
                    practice_labels[key]: row[key]
                    for key in (
                        "email",
                        "name",
                        "attempts",
                        "average_score",
                        "pass_rate",
                        "streak",
                        "last_practised",
                        "last_7_days",
                    )
                }
                for row in rows
            ]
        ),
        hide_index=True,
        width="stretch",
        column_config={
            practice_labels["attempts"]: st.column_config.NumberColumn(format="%,d"),
            practice_labels["average_score"]: st.column_config.NumberColumn(format="%.1f"),
            practice_labels["pass_rate"]: st.column_config.NumberColumn(format="%.1f%%"),
            practice_labels["streak"]: st.column_config.NumberColumn(format="%,d"),
            practice_labels["last_7_days"]: st.column_config.NumberColumn(format="%,d"),
        },
    )
    st.caption(t("admin.practice_privacy"))
    if rows:
        email = st.selectbox(t("admin.email"), [row["email"] for row in rows], key="adm-practice-user")
        detail = admin.practice_detail(store, actor, email, today=today, bootstrap_emails=bootstrap)
        summary = detail["summary"]
        cols = st.columns(4)
        for col, label, value in zip(
            cols,
            ("admin.attempts", "admin.average_score", "admin.pass_rate", "admin.streak"),
            (
                summary["attempts"],
                f"{summary['average_score']:.1f}",
                f"{summary['pass_rate']:.1f}%",
                summary["streak"],
            ),
            strict=True,
        ):
            col.metric(t(label), value)
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        t("admin.skill"): _skill_title(key),
                        t("admin.attempts"): value["attempts"],
                        t("admin.passed"): round(value["rate"] * value["attempts"] / 100),
                        t("admin.rate"): value["rate"],
                    }
                    for key, value in summary["skill_rates"].items()
                ]
            ),
            hide_index=True,
            width="stretch",
            column_config={
                t("admin.attempts"): st.column_config.NumberColumn(format="%,d"),
                t("admin.passed"): st.column_config.NumberColumn(format="%,d"),
                t("admin.rate"): st.column_config.NumberColumn(format="%.1f%%"),
            },
        )
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        t("admin.date"): _practice_day(row.get("ts")),
                        t("admin.mode"): row["mode"],
                        t("admin.item"): row["item_id"],
                        t("admin.skill"): _skill_title(row.get("skill") or ""),
                        t("admin.score"): row["score"],
                        t("admin.passed"): row["passed"],
                        t("admin.issues"): row["issue_kinds"],
                    }
                    for row in detail["attempts"]
                ]
            ),
            hide_index=True,
            width="stretch",
            column_config={
                t("admin.score"): st.column_config.NumberColumn(format="localized"),
            },
        )


def _audit(store, actor, bootstrap):
    limit = st.selectbox(t("admin.limit"), [100, 500, 1000], key="adm-audit-limit")
    rows = admin.list_audit(store, actor, limit, bootstrap)
    actions = sorted({row["action"] for row in rows})
    all_label = t("admin.all")
    action = st.selectbox(
        t("admin.action"),
        [all_label, *actions],
        key="adm-audit-action",
        format_func=lambda value: all_label if value == all_label else _audit_action(value),
    )
    admins = sorted({row["admin_email"] for row in rows})
    email = st.selectbox(t("admin.admin_user"), [all_label, *admins], key="adm-audit-admin")
    rows = [
        row
        for row in rows
        if (action == all_label or row["action"] == action)
        and (email == all_label or row["admin_email"] == email)
    ]
    data = [
        {
            t("admin.signed_in_at"): row["ts"],
            t("admin.admin_user"): row["admin_email"],
            t("admin.action"): _audit_action(row["action"]),
            t("admin.target"): row["target"],
            t("admin.details"): _audit_detail(row.get("detail")),
        }
        for row in rows
    ]
    st.dataframe(pd.DataFrame(data), hide_index=True, width="stretch")
    _csv_button(data, "adm-audit.csv")


def _audit_action(action):
    key = f"admin.action.{action}"
    try:
        label = t(key)
    except KeyError:
        return action
    return action if label == key else label


def _audit_detail(raw):
    try:
        detail = json.loads(raw)
    except (TypeError, ValueError):
        return str(raw or "")
    if not isinstance(detail, dict):
        return str(detail)
    return ", ".join(f"{key}: {value}" for key, value in detail.items())


def _csv_button(rows, filename):
    import csv
    import io

    from mentor.textsafe import csv_safe

    if not rows:
        return
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=list(rows[0]))
    writer.writeheader()
    for row in rows:
        writer.writerow({key: csv_safe(str(value)) for key, value in row.items()})
    st.download_button(
        t("admin.download_csv"),
        output.getvalue(),
        file_name=filename,
        mime="text/csv",
        key="adm-download-" + filename,
    )


def _settings(store, actor, bootstrap, cfg):
    settings = admin.get_settings(store, actor, bootstrap)
    maintenance = settings.get("maintenance") or {"on": False, "message": ""}
    st.caption(t("admin.maintenance_on" if maintenance["on"] else "admin.maintenance_off"))
    with st.form("adm-maintenance-form"):
        st.toggle(t("admin.maintenance"), value=maintenance["on"], key="adm-maintenance-on")
        message = st.text_area(
            t("admin.maintenance_message"),
            value=maintenance["message"],
            max_chars=300,
            key="adm-maintenance-message",
        )
        st.caption(t("admin.characters", count=len(message)))
        st.form_submit_button(t("admin.save"), on_click=_save_maintenance)
    st.caption(t("admin.maintenance_caption"))
    defaults = settings.get("defaults") or {
        "key_policy": cfg.deploy.default_key_policy,
        "monthly_token_quota": cfg.deploy.default_monthly_token_quota,
    }
    with st.form("adm-defaults-form"):
        st.radio(
            t("admin.key_policy"),
            ["student", "owner"],
            index=["student", "owner"].index(defaults["key_policy"]),
            key="adm-default-policy",
            format_func=lambda value: t(
                "admin.policy_student" if value == "student" else "admin.policy_owner"
            ),
        )
        st.number_input(
            t("admin.quota"),
            min_value=0,
            step=10000,
            value=int(defaults["monthly_token_quota"]),
            key="adm-default-quota",
        )
        st.form_submit_button(t("admin.save"), on_click=_save_defaults)
    st.caption(t("admin.defaults_caption2"))
    owner_keys = secret_section("llm_keys")
    info_rows = [
        {t("admin.setting"): t("admin.deploy_mode"), t("admin.value"): cfg.deploy.mode},
        {
            t("admin.setting"): t("admin.rate_limit"),
            t("admin.value"): f"{cfg.deploy.rate_limit_per_minute} {t('admin.per_minute')}",
        },
        {
            t("admin.setting"): t("admin.recheck"),
            t("admin.value"): f"{cfg.deploy.access_recheck_seconds} {t('admin.seconds_short')}",
        },
        {
            t("admin.setting"): t("admin.owner_keys"),
            t("admin.value"): t(
                "admin.owner_keys_value",
                deepseek=t("admin.configured" if owner_keys.get("deepseek") else "admin.not_set"),
                anthropic=t("admin.configured" if owner_keys.get("anthropic") else "admin.not_set"),
            ),
        },
    ]
    info_rows.extend(
        {
            t("admin.setting"): t("admin.price_model", model=price.model),
            t("admin.value"): t(
                "admin.price_value",
                input=f"{price.input_usd_per_mtok:.2f}",
                output=f"{price.output_usd_per_mtok:.2f}",
            ),
        }
        for price in cfg.pricing.models
    )
    with st.container(border=True):
        st.dataframe(pd.DataFrame(info_rows), hide_index=True, width="stretch")
    _show_result()


def _save_maintenance():
    _callback(
        "set_maintenance",
        (st.session_state["adm-maintenance-on"], st.session_state["adm-maintenance-message"]),
    )


def _save_defaults():
    _callback(
        "set_defaults",
        (st.session_state["adm-default-policy"], int(st.session_state["adm-default-quota"])),
    )


def _render_tab_safely(key, render):
    """Keep one malformed tab from hiding the rest of the dashboard."""
    try:
        render()
    except ScriptControlException:
        raise
    except (admin.PermissionDenied, StoreError):
        raise
    except Exception as exc:
        logger.error("Admin tab %s failed (%s)", key, type(exc).__name__)
        st.error(t("admin.tab_data_error"))


def render_admin_page(cfg):
    """Fail closed before loading dashboard data; services independently recheck each call."""
    decision = authorize(cfg)
    email = st.session_state.get("_hosted_email")
    if cfg.deploy.mode != "hosted" or decision.status != "ok" or not email:
        st.error(t("admin.denied"))
        return
    store = _account_store(cfg)
    if store is None:
        st.error(t("admin.db_unavailable"))
        return
    bootstrap = _bootstrap()
    try:
        admin.require_admin(store, email, bootstrap)
    except (admin.PermissionDenied, StoreError):
        st.error(t("admin.denied"))
        return
    st.session_state["adm-cfg"] = cfg
    st.session_state["adm-store"] = store
    try:
        st.title(t("admin.title"))
        users = admin.list_users(store, email, bootstrap)
        sessions = admin.list_sessions(store, email, bootstrap)
        st.caption(t("admin.signed_in", email=email, users=len(users), sessions=len(sessions)))
        tab_prefix = "admin.tab."
        labels = [t(tab_prefix + key) for key in TABS]
        tabs = st.tabs(labels, key="adm-tab", on_change=_tab_changed)
        for key, tab in zip(TABS, tabs, strict=True):
            if not tab.open:
                continue
            with tab:
                with st.container(border=True):
                    def render_tab(tab_key=key):
                        if tab_key == "users":
                            _users(store, email, bootstrap)
                        elif tab_key == "sessions":
                            _sessions(store, email, bootstrap, cfg)
                        elif tab_key == "projects":
                            _projects(store, email, bootstrap)
                        elif tab_key == "practice":
                            _practice(store, email, bootstrap)
                        elif tab_key == "audit":
                            _audit(store, email, bootstrap)
                        elif tab_key == "settings":
                            _settings(store, email, bootstrap, cfg)
                        elif tab_key == "usage":
                            from mentor.ui.admin_usage import render_usage

                            render_usage(store, email, bootstrap, cfg)

                    _render_tab_safely(key, render_tab)
    except admin.PermissionDenied:
        st.error(t("admin.not_allowed"))
    except StoreError:
        st.error(t("admin.db_unavailable"))

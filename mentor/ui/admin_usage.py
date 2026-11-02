"""Usage filters, database aggregation, and accessible single-series charts."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from html import escape

import altair as alt
import pandas as pd
import streamlit as st

from mentor.hosted import admin
from mentor.hosted.reports import by_day, by_model, by_user, estimate_cost, summarize_usage
from mentor.i18n import t

VIOLET = "#6250d6"
MUTED = "#6B7085"
GRID = "#ECEEF4"
TEXT = "#1E2233"


def chart_style(chart):
    return chart.configure_axis(
        labelColor=MUTED, titleColor=MUTED, gridColor=GRID, gridWidth=1
    ).configure_view(stroke=None)


def _section_heading(title):
    st.markdown(f'<div class="admin-card-title">{escape(title)}</div>', unsafe_allow_html=True)


def usage_csv(rows):
    import csv
    import io

    from mentor.textsafe import csv_safe

    output = io.StringIO(newline="")
    if rows:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {key: "" if value is None else csv_safe(str(value)) for key, value in row.items()}
            )
    return output.getvalue()


def tokens_day_chart(rows):
    frame = pd.DataFrame(
        [
            {
                **row,
                "tokens": row["input_tokens"] + row["output_tokens"],
                "day_order": row["day"],
                "day_label": date.fromisoformat(row["day"]).strftime("%d %b"),
                "cost_label": "—" if row.get("cost") is None else f"${row['cost']:.4f}",
            }
            for row in rows
        ]
    )
    chart = (
        alt.Chart(frame)
        .mark_bar(
            color=VIOLET,
            size=max(2, min(22, int(280 / max(1, len(rows)) * 0.7))),
            cornerRadiusTopLeft=4,
            cornerRadiusTopRight=4,
        )
        .encode(
            x=alt.X(
                "day_label:O",
                sort=alt.SortField(field="day_order", order="ascending"),
                title=None,
                axis=alt.Axis(labelColor=MUTED, grid=False),
            ),
            y=alt.Y("tokens:Q", title=None, scale=alt.Scale(zero=True), axis=alt.Axis(grid=True)),
            tooltip=[
                alt.Tooltip("day:N", title=t("admin.date")),
                alt.Tooltip("requests:Q", title=t("admin.requests"), format=","),
                alt.Tooltip("input_tokens:Q", title=t("admin.input_tokens"), format=","),
                alt.Tooltip("output_tokens:Q", title=t("admin.output_tokens"), format=","),
                alt.Tooltip("errors:Q", title=t("admin.errors"), format=","),
                alt.Tooltip("cost_label:N", title=t("admin.cost")),
            ],
        )
    )
    return chart_style(chart)


def tokens_user_chart(rows):
    frame = pd.DataFrame(
        [
            {
                "order": index,
                "email": row["email"],
                "tokens": row["tokens"],
                "requests": row["requests"],
                "cost_label": "—" if row["cost"] is None else f"${row['cost']:.4f}",
            }
            for index, row in enumerate(rows)
        ]
    )
    chart = (
        alt.Chart(frame)
        .mark_bar(color=VIOLET, size=14, cornerRadiusTopRight=4, cornerRadiusBottomRight=4)
        .encode(
            y=alt.Y(
                "email:N",
                sort=alt.SortField(field="order", order="ascending"),
                scale=alt.Scale(paddingInner=0.4),
                title=None,
                axis=alt.Axis(labelColor=MUTED, grid=False),
            ),
            x=alt.X("tokens:Q", title=None, scale=alt.Scale(zero=True), axis=alt.Axis(grid=True)),
            tooltip=[
                alt.Tooltip("email:N", title=t("admin.email")),
                alt.Tooltip("requests:Q", title=t("admin.requests"), format=","),
                alt.Tooltip("tokens:Q", title=t("admin.tokens"), format=","),
                alt.Tooltip("cost_label:N", title=t("admin.cost")),
            ],
        )
    )
    labels = chart.mark_text(align="left", dx=5, color=TEXT).encode(text=alt.Text("tokens:Q", format=","))
    return chart_style((chart + labels).properties(height=max(140, 36 * len(frame))))


def render_usage(store, actor, bootstrap, cfg):
    today = datetime.now(UTC).date()
    pcol, ucol, mcol = st.columns(3)
    periods = [t("admin.last7"), t("admin.last30"), t("admin.this_month"), t("admin.last90")]
    period = pcol.selectbox(t("admin.period"), periods, key="adm-period")
    users = admin.list_users(store, actor, bootstrap)
    email = ucol.selectbox(
        t("admin.email"), [t("admin.all"), *[row["email"] for row in users]], key="adm-usage-email"
    )
    # Model choices are discovered from the bounded maximum report.
    until = today
    if period == t("admin.last7"):
        since = today - timedelta(days=6)
    elif period == t("admin.last30"):
        since = today - timedelta(days=29)
    elif period == t("admin.this_month"):
        since = today.replace(day=1)
    else:
        since = today - timedelta(days=89)
    all_rows = admin.usage_report(
        store,
        actor,
        since=since,
        until=until,
        email=None if email == t("admin.all") else email,
        bootstrap_emails=bootstrap,
    )
    models = sorted({row["model"] for row in all_rows})
    model = mcol.selectbox(t("admin.model"), [t("admin.all"), *models], key="adm-usage-model")
    rows = (
        all_rows
        if model == t("admin.all")
        else admin.usage_report(
            store,
            actor,
            since=since,
            until=until,
            email=None if email == t("admin.all") else email,
            model=model,
            bootstrap_emails=bootstrap,
        )
    )
    prices = {item.model: item for item in cfg.pricing.models}
    if not rows:
        st.info(t("admin.no_requests"))
        return
    for row in rows:
        row["cost"] = estimate_cost(row["model"], row["input_tokens"], row["output_tokens"], prices)
    summary = summarize_usage(rows, prices)
    cols = st.columns(5)
    values = [
        ("admin.requests", f"{summary['requests']:,}"),
        ("admin.input_tokens", f"{summary['input_tokens']:,}"),
        ("admin.output_tokens", f"{summary['output_tokens']:,}"),
        ("admin.cost", "—" if summary["cost"] is None else f"${summary['cost']:.4f}"),
        ("admin.errors", f"{summary['errors']:,} · {summary['error_rate']:.1%}"),
    ]
    for col, (label, value) in zip(cols, values, strict=True):
        col.metric(t(label), value)
    days = by_day(rows, since, until)
    day_chart = tokens_day_chart(days)
    _section_heading(t("admin.tokens_day"))
    st.altair_chart(day_chart, width="stretch")
    with st.expander(t("admin.show_table")):
        st.dataframe(
            pd.DataFrame(days).rename(
                columns={
                    "day": t("admin.date"),
                    "requests": t("admin.requests"),
                    "input_tokens": t("admin.input_tokens"),
                    "output_tokens": t("admin.output_tokens"),
                    "errors": t("admin.errors"),
                    "cost": t("admin.cost"),
                    "estimated": t("admin.estimated"),
                }
            ),
            hide_index=True,
            width="stretch",
            column_config={
                t("admin.requests"): st.column_config.NumberColumn(format="%,d"),
                t("admin.input_tokens"): st.column_config.NumberColumn(format="%,d"),
                t("admin.output_tokens"): st.column_config.NumberColumn(format="%,d"),
                t("admin.errors"): st.column_config.NumberColumn(format="%,d"),
                t("admin.cost"): st.column_config.NumberColumn(format="$%.4f"),
                t("admin.estimated"): st.column_config.NumberColumn(format="%,d"),
            },
        )
    users_rows = by_user(rows, prices)
    for row in users_rows:
        if row["email"].startswith("Other ("):
            count = row["email"][7:-7]
            row["email"] = t("admin.other_users", count=count)
    user_chart = tokens_user_chart(users_rows)
    _section_heading(t("admin.tokens_user"))
    st.altair_chart(user_chart, width="stretch")
    with st.expander(t("admin.show_table")):
        st.dataframe(
            pd.DataFrame(users_rows).rename(
                columns={
                    "email": t("admin.email"),
                    "requests": t("admin.requests"),
                    "input_tokens": t("admin.input_tokens"),
                    "output_tokens": t("admin.output_tokens"),
                    "errors": t("admin.errors"),
                    "error_rate": t("admin.error_rate"),
                    "cost": t("admin.cost"),
                    "unpriced_tokens": t("admin.unpriced_tokens"),
                    "tokens": t("admin.tokens"),
                    "estimated": t("admin.estimated"),
                }
            ),
            hide_index=True,
            width="stretch",
            column_config={
                t("admin.requests"): st.column_config.NumberColumn(format="%,d"),
                t("admin.input_tokens"): st.column_config.NumberColumn(format="%,d"),
                t("admin.output_tokens"): st.column_config.NumberColumn(format="%,d"),
                t("admin.errors"): st.column_config.NumberColumn(format="%,d"),
                t("admin.error_rate"): st.column_config.NumberColumn(format="percent"),
                t("admin.cost"): st.column_config.NumberColumn(format="$%.4f"),
                t("admin.unpriced_tokens"): st.column_config.NumberColumn(format="%,d"),
                t("admin.tokens"): st.column_config.NumberColumn(format="%,d"),
                t("admin.estimated"): st.column_config.NumberColumn(format="%,d"),
            },
        )
    models_rows = by_model(rows, prices)
    _section_heading(t("admin.per_model"))
    st.dataframe(
        pd.DataFrame(models_rows).rename(
            columns={
                "provider": t("admin.provider"),
                "model": t("admin.model"),
                "requests": t("admin.requests"),
                "input_tokens": t("admin.input_tokens"),
                "output_tokens": t("admin.output_tokens"),
                "errors": t("admin.errors"),
                "error_rate": t("admin.error_rate"),
                "cost": t("admin.cost"),
                "unpriced_tokens": t("admin.unpriced_tokens"),
                "estimated": t("admin.estimated"),
            }
        ),
        hide_index=True,
        width="stretch",
        column_config={
            t("admin.requests"): st.column_config.NumberColumn(format="%,d"),
            t("admin.input_tokens"): st.column_config.NumberColumn(format="%,d"),
            t("admin.output_tokens"): st.column_config.NumberColumn(format="%,d"),
            t("admin.errors"): st.column_config.NumberColumn(format="%,d"),
            t("admin.error_rate"): st.column_config.NumberColumn(format="percent"),
            t("admin.cost"): st.column_config.NumberColumn(format="$%.4f"),
            t("admin.unpriced_tokens"): st.column_config.NumberColumn(format="%,d"),
            t("admin.estimated"): st.column_config.NumberColumn(format="%,d"),
        },
    )
    per_user_day = {}
    for row in rows:
        key = (row["email"], row["day"])
        item = per_user_day.setdefault(
            key,
            {
                "email": row["email"],
                "day": row["day"],
                "requests": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "errors": 0,
                "cost": None,
                "estimated": 0,
            },
        )
        for field in ("requests", "input_tokens", "output_tokens", "errors"):
            item[field] += row[field]
        item["estimated"] += row.get("estimated", 0)
        if row["cost"] is not None:
            item["cost"] = (item["cost"] or 0.0) + row["cost"]
    table = list(per_user_day.values())
    _section_heading(t("admin.per_user_day"))
    st.dataframe(
        pd.DataFrame(table).rename(
            columns={
                "email": t("admin.email"),
                "day": t("admin.date"),
                "requests": t("admin.requests"),
                "input_tokens": t("admin.input_tokens"),
                "output_tokens": t("admin.output_tokens"),
                "errors": t("admin.errors"),
                "cost": t("admin.cost"),
                "estimated": t("admin.estimated"),
            }
        ),
        hide_index=True,
        width="stretch",
        column_config={
            t("admin.requests"): st.column_config.NumberColumn(format="%,d"),
            t("admin.input_tokens"): st.column_config.NumberColumn(format="%,d"),
            t("admin.output_tokens"): st.column_config.NumberColumn(format="%,d"),
            t("admin.errors"): st.column_config.NumberColumn(format="%,d"),
            t("admin.cost"): st.column_config.NumberColumn(format="$%.4f"),
            t("admin.estimated"): st.column_config.NumberColumn(format="%,d"),
        },
    )
    csv_content = usage_csv(table)
    if table:
        st.download_button(
            t("admin.download_csv"),
            csv_content,
            file_name="usage.csv",
            mime="text/csv",
            key="adm-usage-csv",
        )
    st.caption(t("admin.cost_note", checked=cfg.pricing.checked))
    if summary["unpriced_tokens"]:
        st.caption(t("admin.unpriced_token_count", count=f"{summary['unpriced_tokens']:,}"))
    unpriced = sorted({row["model"] for row in rows if row["model"] not in prices})
    if unpriced:
        st.caption(t("admin.unpriced", models=", ".join(unpriced)))

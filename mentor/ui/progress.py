"""My progress report with compact KPIs and single-series Altair charts."""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime
from zoneinfo import ZoneInfo

import altair as alt
import pandas as pd
import streamlit as st

from mentor.gym.srs import mastered_count
from mentor.gym.stats import attempts_csv, focus_next, pass_rates, streak_days
from mentor.gym.store import SessionPracticeStore
from mentor.i18n import t

ACCENT = "#6D5DF6"
MUTED = "#6B7085"
GRID = "#ECEEF4"


def _practice_timezone():
    try:
        return ZoneInfo(st.context.timezone or "UTC")
    except (AttributeError, KeyError, ValueError):
        from datetime import UTC

        return UTC


def _practice_today() -> date:
    return datetime.now(_practice_timezone()).date()


def _chart_style(chart):
    return chart.configure_axis(labelColor=MUTED, titleColor=MUTED,
                               gridColor=GRID, gridWidth=1).configure_view(stroke=None)


def _show_chart(chart, rows: list[dict], title: str, key: str) -> None:
    with st.container(key=f"card-progress-{key}"):
        from mentor.ui.cards import render_heading

        render_heading("monitoring", title)
        st.altair_chart(_chart_style(chart), width="stretch")
        with st.expander(t("progress.table")):
            headers = {
                "time": "time", "score": "score", "item": "item", "skill": "skill",
                "pass_rate": "rate", "attempts": "attempts", "kind": "kind", "count": "count",
                "box": "box", "cards": "cards",
            }
            display = [{t(f"progress.axis.{headers[key]}"): value for key, value in row.items()}
                       for row in rows]
            st.dataframe(pd.DataFrame(display), hide_index=True, width="stretch")


def _empty_chart(title: str, key: str) -> None:
    with st.container(key=f"card-progress-{key}"):
        from mentor.ui.cards import render_heading

        render_heading("monitoring", title)
        st.markdown(f'<div class="mentor-empty">{t("progress.no_attempts")}</div>',
                    unsafe_allow_html=True)


def _charts(attempts: list[dict], srs: dict, pass_score: int) -> None:
    drills = [row for row in attempts if row.get("mode") == "drill" and row.get("score") is not None]
    if drills:
        rows = [{"time": datetime.fromisoformat(row["ts"].replace("Z", "+00:00")),
                 "score": row["score"], "item": row["item_id"]} for row in drills]
        frame = pd.DataFrame(rows)
        line = alt.Chart(frame).mark_line(color=ACCENT, strokeWidth=2).encode(
            x=alt.X("time:T", title=None), y=alt.Y("score:Q", scale=alt.Scale(domain=[0, 100]),
                                                   axis=alt.Axis(tickMinStep=1), title=None),
            tooltip=[alt.Tooltip("time:T", title=t("progress.axis.time")),
                     alt.Tooltip("score:Q", title=t("progress.axis.score")),
                     alt.Tooltip("item:N", title=t("progress.axis.item"))])
        points = alt.Chart(frame).mark_point(filled=True, color=ACCENT, size=80,
                                             stroke="white", strokeWidth=2).encode(
            x="time:T", y=alt.Y("score:Q", axis=alt.Axis(tickMinStep=1)),
            tooltip=[alt.Tooltip("time:T", title=t("progress.axis.time")),
                     alt.Tooltip("score:Q", title=t("progress.axis.score")),
                     alt.Tooltip("item:N", title=t("progress.axis.item"))])
        rule = alt.Chart(pd.DataFrame([{"score": pass_score}])).mark_rule(color=MUTED, strokeWidth=1).encode(
            y=alt.Y("score:Q", axis=alt.Axis(tickMinStep=1)),
            tooltip=[alt.Tooltip("score:Q", title=t("progress.axis.score"))])
        label_data = pd.DataFrame(
            [{"score": pass_score, "label": t("progress.pass_line", score=pass_score)}]
        )
        label = alt.Chart(label_data).mark_text(align="left", dx=6, dy=-5, color=MUTED).encode(
            y=alt.Y("score:Q", axis=alt.Axis(tickMinStep=1)), text="label:N",
            tooltip=[alt.Tooltip("label:N", title=t("progress.axis.score"))]
        )
        _show_chart(line + points + rule + label, rows, t("progress.score_chart"), "score")
    else:
        _empty_chart(t("progress.score_chart"), "score")

    rates = pass_rates(attempts)
    rows = sorted([{"skill": t(f"gym.skill.{key}"), "pass_rate": round(float(value["rate"]), 1),
                    "attempts": value["attempts"]} for key, value in rates.items()],
                  key=lambda row: (-row["pass_rate"], row["skill"]))
    if rows:
        frame = pd.DataFrame(rows)
        bars = alt.Chart(frame).mark_bar(color=ACCENT, cornerRadiusEnd=4, height=24).encode(
            x=alt.X("pass_rate:Q", scale=alt.Scale(domain=[0, 100]), title=None),
            y=alt.Y("skill:N", sort="-x", title=None),
            tooltip=[alt.Tooltip("skill:N", title=t("progress.axis.skill")),
                     alt.Tooltip("pass_rate:Q", title=t("progress.axis.rate")),
                     alt.Tooltip("attempts:Q", title=t("progress.axis.attempts"))])
        labels = alt.Chart(frame).mark_text(align="left", dx=4, color=MUTED).encode(
            x="pass_rate:Q", y=alt.Y("skill:N", sort="-x"), text=alt.Text("pass_rate:Q", format=".1f"),
            tooltip=[alt.Tooltip("pass_rate:Q", title=t("progress.axis.rate"))])
        _show_chart(bars + labels, rows, t("progress.pass_chart"), "pass-rate")
    else:
        _empty_chart(t("progress.pass_chart"), "pass-rate")

    counts = Counter(kind for row in attempts for kind in row.get("issue_kinds", []))
    rows = sorted([{"kind": t(f"gym.issue.{key}"), "count": count} for key, count in counts.items()],
                  key=lambda row: (-row["count"], row["kind"]))
    if rows:
        frame = pd.DataFrame(rows)
        bars = alt.Chart(frame).mark_bar(color=ACCENT, cornerRadiusEnd=4, height=24).encode(
            x=alt.X("count:Q", title=None), y=alt.Y("kind:N", sort="-x", title=None),
            tooltip=[alt.Tooltip("kind:N", title=t("progress.axis.kind")),
                     alt.Tooltip("count:Q", title=t("progress.axis.count"))])
        labels = alt.Chart(frame).mark_text(align="left", dx=4, color=MUTED).encode(
            x="count:Q", y=alt.Y("kind:N", sort="-x"), text="count:Q",
            tooltip=[alt.Tooltip("count:Q", title=t("progress.axis.count"))])
        _show_chart(bars + labels, rows, t("progress.issue_chart"), "issues")
    else:
        _empty_chart(t("progress.issue_chart"), "issues")

    if not srs:
        _empty_chart(t("progress.box_chart"), "boxes")
        return
    rows = [{"box": t("progress.box_label", box=box),
             "cards": sum(int(value.get("box", 1)) == box for value in srs.values())}
            for box in range(1, 6)]
    frame = pd.DataFrame(rows)
    bars = alt.Chart(frame).mark_bar(color=ACCENT, cornerRadiusEnd=4).encode(
        x=alt.X("box:N", sort=None, title=None),
        y=alt.Y("cards:Q", axis=alt.Axis(tickMinStep=1), title=None),
        tooltip=[alt.Tooltip("box:N", title=t("progress.axis.box")),
                 alt.Tooltip("cards:Q", title=t("progress.axis.cards"))])
    _show_chart(bars, rows, t("progress.box_chart"), "boxes")


def render_progress_page(cfg) -> None:
    """Render session history, local stats, charts and the safe CSV download."""
    st.markdown(f'<div class="mentor-page-header"><h1>{t("progress.title")}</h1>'
                f'<div class="mentor-subline">{t("progress.subtitle")}</div></div>',
                unsafe_allow_html=True)
    store = SessionPracticeStore()
    attempts, srs = store.attempts(), store.load_state("srs_state")
    if not attempts:
        with st.container(key="card-progress-empty"):
            from mentor.ui.cards import render_heading

            render_heading("insights", t("progress.title"))
            st.markdown(f'<div class="mentor-empty">{t("progress.empty")}</div>',
                        unsafe_allow_html=True)
            if st.button(t("progress.go_gym"), type="primary", key="progress-go-gym"):
                st.switch_page("mentor/pages/gym.py")
    drill_scores = [row["score"] for row in attempts
                    if row.get("mode") == "drill" and row.get("score") is not None]
    average = round(sum(drill_scores) / len(drill_scores)) if drill_scores else None
    seconds = sum(float(row.get("seconds", 0)) for row in attempts)
    streak = streak_days(attempts, _practice_today(), _practice_timezone())
    minutes = "< 1 min" if 0 < seconds < 60 else str(round(seconds / 60))
    metrics = [("progress.attempts", str(len(attempts))),
               ("progress.average", str(average) if average is not None else "—"),
               ("progress.streak", t("progress.day" if streak == 1 else "progress.days",
                                     days=streak)),
               ("progress.time", minutes),
               ("progress.mastered", str(mastered_count(srs)))]
    cols = st.columns(len(metrics))
    for index, (col, (label, value)) in enumerate(zip(cols, metrics, strict=True)):
        with col:
            with st.container(key=f"card-progress-kpi-{index}"):
                st.markdown(f'<div class="mentor-kpi-label">{t(label)}</div>'
                            f'<div class="mentor-kpi-value">{value}</div>', unsafe_allow_html=True)
    _charts(attempts, srs, cfg.gym.pass_score)
    from mentor.ui.cards import render_heading

    with st.container(key="card-progress-focus"):
        render_heading("center_focus_strong", t("progress.focus"))
        focus_skills = focus_next(attempts)
        if focus_skills:
            with st.container(horizontal=True):
                for skill in focus_skills:
                    if st.button(t(f"gym.skill.{skill}"), key=f"focus-{skill}"):
                        st.session_state.gym_focus_skill = skill
                        st.session_state["gym-mode"] = "drill"
                        st.switch_page("mentor/pages/gym.py")
        else:
            st.markdown(f'<div class="mentor-empty">{t("progress.no_attempts")}</div>',
                        unsafe_allow_html=True)
        st.download_button(t("progress.download"), attempts_csv(attempts), file_name="practice-history.csv",
                           mime="text/csv")

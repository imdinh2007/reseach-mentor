import json
from datetime import date, timedelta

import pytest
from sqlalchemy import create_engine, insert, select
from sqlalchemy.pool import StaticPool

from mentor.hosted import admin
from mentor.hosted.accounts import AccountStore, now_text
from mentor.hosted.reports import by_day, by_model, by_user, estimate_cost, summarize_usage
from mentor.hosted.tables import usage
from mentor.models import Message, Project
from mentor.storage.backend import StoreError
from mentor.storage.migrations import migrate
from mentor.storage.sql_store import configure_sqlite_engine, practice_attempts, projects


def row(
    day="2026-11-01",
    email="a@example.edu",
    model="m",
    provider="deepseek",
    requests=1,
    input_tokens=100,
    output_tokens=50,
    errors=0,
    estimated=0,
    key_source="owner",
):
    return locals()


def test_usage_report_helpers_cost_totals_and_zero_fill():
    prices = {"m": {"input_usd_per_mtok": 1, "output_usd_per_mtok": 2}}
    rows = [row(), row(email="b@example.edu", model="x", input_tokens=0, output_tokens=0, errors=1)]
    assert estimate_cost("m", 100, 50, prices) == 0.0002
    assert estimate_cost("x", 2, 3, prices) is None
    assert estimate_cost("m", 0, 0, prices) == 0
    summary = summarize_usage(rows, prices)
    assert (summary["requests"], summary["errors"], summary["unpriced_tokens"]) == (2, 1, 0)
    assert len(by_day(rows, date(2026, 10, 31), date(2026, 11, 2))) == 3
    assert by_day(rows, date(2026, 10, 31), date(2026, 11, 2))[0]["requests"] == 0
    assert len(by_model(rows, prices)) == 2


def test_usage_aggregates_keep_unpriced_cost_empty_and_track_estimates():
    prices = {"priced": {"input_usd_per_mtok": 1, "output_usd_per_mtok": 2}}
    unpriced = row(model="unknown", estimated=1)
    unpriced["cost"] = estimate_cost("unknown", 100, 50, prices)
    by_day_only = by_day([unpriced], date(2026, 11, 1), date(2026, 11, 1))[0]
    assert by_day_only["cost"] is None
    assert by_day_only["estimated"] == 1
    assert by_model([unpriced], prices)[0]["cost"] is None
    assert by_model([unpriced], prices)[0]["estimated"] == 1
    assert by_user([unpriced], prices)[0]["cost"] is None
    assert by_user([unpriced], prices)[0]["estimated"] == 1

    priced = row(model="priced", estimated=0)
    priced["cost"] = estimate_cost("priced", 100, 50, prices)
    mixed = by_day([unpriced, priced], date(2026, 11, 1), date(2026, 11, 1))[0]
    assert mixed["cost"] == priced["cost"]
    assert summarize_usage([unpriced, priced], prices)["estimated"] == 1


def test_by_user_folds_after_top_ten():
    rows = [row(email=f"u{n}@example.edu", input_tokens=1000 - n) for n in range(12)]
    grouped = by_user(rows, {"m": {"input_usd_per_mtok": 1, "output_usd_per_mtok": 1}})
    assert len(grouped) == 11
    assert grouped[-1]["email"] == "Other (2 users)"
    assert grouped[-1]["tokens"] == (1040 + 1039)


def test_admin_usage_charts_are_single_series_and_accessible():
    from mentor.ui.admin_usage import tokens_day_chart

    day = tokens_day_chart(
        [
            {
                "day": "2026-11-01",
                "requests": 2,
                "input_tokens": 10,
                "output_tokens": 20,
                "errors": 1,
                "cost": 0.001,
            }
        ]
    ).to_dict()
    assert day["mark"]["color"] == "#6250d6"
    assert day["mark"]["cornerRadiusTopLeft"] == day["mark"]["cornerRadiusTopRight"] == 4
    assert day["mark"]["size"] <= 24
    assert day["encoding"]["tooltip"]
    assert "color" not in day["encoding"]
    assert "y" in day["encoding"] and "y2" not in day["encoding"]
    assert day["config"]["axis"]["gridColor"] == "#ECEEF4"
    assert day["config"]["axis"]["gridWidth"] == 1
    assert "gridDash" not in day["config"]["axis"]
    assert day["encoding"]["x"]["field"] == "day_label"
    assert day["encoding"]["x"]["type"] == "ordinal"
    assert day["encoding"]["x"]["sort"] == {"field": "day_order", "order": "ascending"}


def test_daily_chart_bar_size_tracks_narrow_plot_width():
    from mentor.ui.admin_usage import tokens_day_chart, tokens_user_chart

    for days, expected in ((7, 22), (30, 6), (90, 2)):
        rows = [
            {
                "day": (date(2026, 1, 1) + timedelta(days=i)).isoformat(),
                "requests": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "errors": 0,
                "cost": None,
            }
            for i in range(days)
        ]
        assert tokens_day_chart(rows).to_dict()["mark"]["size"] == expected
    user = tokens_user_chart(
        [
            {
                "email": "a@example.edu",
                "tokens": 30,
                "requests": 1,
                "cost": 0.01,
            }
        ]
    ).to_dict()
    bar = user["layer"][0]
    assert bar["mark"]["color"] == "#6250d6"
    assert bar["mark"]["cornerRadiusTopRight"] == bar["mark"]["cornerRadiusBottomRight"] == 4
    assert bar["mark"]["size"] <= 24
    assert bar["encoding"]["tooltip"]
    assert "color" not in bar["encoding"]
    assert "y" in bar["encoding"] and "y2" not in bar["encoding"]
    assert user["layer"][1]["mark"]["type"] == "text"
    assert user["layer"][1]["mark"]["color"] != "#6250d6"
    folded = tokens_user_chart(
        [
            {"email": f"u{number}@example.edu", "tokens": 100 - number, "requests": 1, "cost": 0.01}
            for number in range(10)
        ]
        + [{"email": "Other (15 users)", "tokens": 100, "requests": 15, "cost": 0.15}]
    ).to_dict()
    assert folded["layer"][0]["encoding"]["y"]["sort"] == {
        "field": "order", "order": "ascending"
    }
    assert folded["layer"][0]["encoding"]["y"]["scale"]["paddingInner"] > 0
    dataset = folded["datasets"][next(iter(folded["datasets"]))]
    assert dataset[-1]["email"] == "Other (15 users)"


def test_project_metadata_hides_writing_and_view_is_audited():
    engine = configure_sqlite_engine(
        create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    )
    migrate(engine)
    store = AccountStore(engine)
    now = now_text()
    for email, role in (("admin@example.edu", "admin"), ("student@example.edu", "student")):
        store.put_user(
            {
                "email": email,
                "name": "",
                "role": role,
                "status": "active",
                "expires_at": None,
                "key_policy": "student",
                "monthly_token_quota": 1000,
                "sessions_revoked_before": 0,
                "created_at": now,
                "updated_at": now,
            }
        )
    project = Project.new("A title")
    project.messages.append(Message("user", "distinctive private student sentence", "topic_gap"))
    with engine.begin() as conn:
        conn.execute(
            insert(projects).values(
                owner_email="student@example.edu",
                id=project.id,
                name=project.name,
                stage_id=project.current_stage_id,
                progress=0,
                data_json=json.dumps(project.to_dict()),
                memory_md="",
                updated_at=now,
            )
        )
    rows = admin.list_project_meta(store, "admin@example.edu")
    assert len(rows) == 1
    assert "distinctive private student sentence" not in repr(rows)
    for call in (
        lambda actor: admin.list_project_meta(store, actor),
        lambda actor: admin.practice_overview(store, actor, today=date(2026, 11, 2)),
        lambda actor: admin.practice_detail(store, actor, "student@example.edu", today=date(2026, 11, 2)),
    ):
        for actor in ("student@example.edu", "unknown@example.edu"):
            with pytest.raises(admin.PermissionDenied):
                call(actor)
    viewed = admin.view_project(store, "admin@example.edu", "student@example.edu", project.id)
    assert viewed.messages[0].content == "distinctive private student sentence"
    with engine.connect() as conn:
        audit_rows = conn.execute(select(admin.audit)).all()
    assert len(audit_rows) == 1
    assert audit_rows[0].action == "view_project"


def test_project_read_returns_nothing_when_audit_insert_fails(monkeypatch):
    engine = configure_sqlite_engine(
        create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    )
    migrate(engine)
    store = AccountStore(engine)
    now = now_text()
    store.put_user(
        {
            "email": "admin@example.edu",
            "name": "",
            "role": "admin",
            "status": "active",
            "expires_at": None,
            "key_policy": "student",
            "monthly_token_quota": 1000,
            "sessions_revoked_before": 0,
            "created_at": now,
            "updated_at": now,
        }
    )
    project = Project.new("Private")
    with engine.begin() as conn:
        conn.execute(
            insert(projects).values(
                owner_email="student@example.edu",
                id=project.id,
                name=project.name,
                stage_id=project.current_stage_id,
                progress=0,
                data_json=json.dumps(project.to_dict()),
                memory_md="",
                updated_at=now,
            )
        )
    monkeypatch.setattr(admin, "_audit", lambda *_args: (_ for _ in ()).throw(RuntimeError("audit failure")))
    with pytest.raises(StoreError) as error:
        admin.view_project(store, "admin@example.edu", "student@example.edu", project.id)
    assert error.value.kind == "unavailable"
    with engine.connect() as conn:
        assert conn.execute(select(admin.audit)).all() == []


def test_practice_admin_reports_summarize_without_answer_text():
    engine = configure_sqlite_engine(
        create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    )
    migrate(engine)
    store = AccountStore(engine)
    now = now_text()
    for email, role in (("admin@example.edu", "admin"), ("student@example.edu", "student")):
        store.put_user(
            {
                "email": email,
                "name": "Learner",
                "role": role,
                "status": "active",
                "expires_at": None,
                "key_policy": "student",
                "monthly_token_quota": 1000,
                "sessions_revoked_before": 0,
                "created_at": now,
                "updated_at": now,
            }
        )
    today = date(2026, 11, 2)
    attempts = [
        {
            "row_id": 1,
            "email": "student@example.edu",
            "attempt_id": "a" * 32,
            "ts": "2026-11-01T12:00:00+00:00",
            "mode": "drill",
            "item_id": "one",
            "skill": "contractions",
            "score": 80,
            "passed": True,
            "issue_kinds": '["grammar"]',
        },
        {
            "row_id": 2,
            "email": "student@example.edu",
            "attempt_id": "b" * 32,
            "ts": "2026-11-02T12:00:00+00:00",
            "mode": "drill",
            "item_id": "two",
            "skill": "contractions",
            "score": 60,
            "passed": False,
            "issue_kinds": '["spelling"]',
        },
    ]
    with engine.begin() as conn:
        conn.execute(insert(practice_attempts), attempts)
    overview = admin.practice_overview(store, "admin@example.edu", today=today)
    learner = next(row for row in overview if row["email"] == "student@example.edu")
    assert (learner["attempts"], learner["average_score"], learner["pass_rate"]) == (2, 70, 50)
    assert (learner["streak"], learner["last_practised"], learner["last_7_days"]) == (2, "2026-11-02", 2)
    detail = admin.practice_detail(store, "admin@example.edu", "student@example.edu", today=today)
    assert detail["summary"]["skill_rates"]["contractions"] == {"rate": 50, "attempts": 2}
    assert len(detail["attempts"]) == 2
    assert all("answer" not in row for row in detail["attempts"])


def test_practice_summary_ignores_bad_dates_and_keeps_unknown_skills():
    from mentor.hosted.reports import practice_summary

    attempts = [
        {"ts": "2026-11-02T12:00:00+00:00", "score": 90, "passed": True,
         "mode": "drill", "skill": "cohesion"},
        {"ts": None, "score": 40, "passed": False, "mode": "drill", "skill": "vocab"},
        {"ts": "", "score": 70, "passed": True, "mode": "drill", "skill": "register"},
        {"ts": "not-a-date", "score": 20, "passed": False, "mode": "drill", "skill": "cohesion"},
    ]
    summary = practice_summary(attempts, date(2026, 11, 2))
    assert summary["attempts"] == 4
    assert summary["average_score"] == 55
    assert summary["last_practised"] == "2026-11-02"
    assert summary["streak"] == 1
    assert set(summary["skill_rates"]) == {"cohesion", "vocab", "register"}


def test_practice_detail_summary_uses_all_attempts_over_five_thousand():
    engine = configure_sqlite_engine(
        create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    )
    migrate(engine)
    store = AccountStore(engine)
    now = now_text()
    for email, role in (("admin@example.edu", "admin"), ("student@example.edu", "student")):
        store.put_user(
            {
                "email": email, "name": "", "role": role, "status": "active", "expires_at": None,
                "key_policy": "student", "monthly_token_quota": 1000, "sessions_revoked_before": 0,
                "created_at": now, "updated_at": now,
            }
        )
    attempts = [
        {
            "email": "student@example.edu", "attempt_id": f"{number:032d}",
            "ts": "2026-11-02T12:00:00+00:00", "mode": "drill", "item_id": str(number),
            "skill": "cohesion", "score": 100, "passed": True, "issue_kinds": "[]", "seconds": 1,
        }
        for number in range(5001)
    ]
    with engine.begin() as conn:
        conn.execute(insert(practice_attempts), attempts)
    detail = admin.practice_detail(
        store, "admin@example.edu", "student@example.edu", today=date(2026, 11, 2)
    )
    assert detail["summary"]["attempts"] == 5001
    assert len(detail["attempts"]) == 30


def test_month_usage_totals_excludes_next_month_rows():
    from datetime import UTC, datetime, timedelta

    engine = configure_sqlite_engine(
        create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    )
    migrate(engine)
    store = AccountStore(engine)
    now = now_text()
    store.put_user(
        {
            "email": "admin@example.edu", "name": "", "role": "admin", "status": "active",
            "expires_at": None, "key_policy": "student", "monthly_token_quota": 1000,
            "sessions_revoked_before": 0, "created_at": now, "updated_at": now,
        }
    )
    month_start = datetime.now(UTC).date().replace(day=1)
    next_month = (month_start.replace(day=28) + timedelta(days=4)).replace(day=1)
    with engine.begin() as conn:
        conn.execute(insert(usage), [
            {
                "email": "student@example.edu", "ts": f"{month_start.isoformat()}T00:00:00+00:00",
                "provider": "p", "model": "m", "key_source": "owner", "input_tokens": 10,
                "output_tokens": 5, "estimated": False, "ok": True, "error_kind": None,
            },
            {
                "email": "student@example.edu", "ts": f"{next_month.isoformat()}T00:00:00+00:00",
                "provider": "p", "model": "m", "key_source": "owner", "input_tokens": 999,
                "output_tokens": 999, "estimated": False, "ok": True, "error_kind": None,
            },
        ])
    assert admin.month_usage_totals(store, "admin@example.edu") == {"student@example.edu": 15}


def test_usage_service_groups_filters_and_checks_actor():
    engine = configure_sqlite_engine(
        create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    )
    migrate(engine)
    store = AccountStore(engine)
    now = now_text()
    for email, role in (("admin@example.edu", "admin"), ("student@example.edu", "student")):
        store.put_user(
            {
                "email": email,
                "name": "",
                "role": role,
                "status": "active",
                "expires_at": None,
                "key_policy": "student",
                "monthly_token_quota": 1000,
                "sessions_revoked_before": 0,
                "created_at": now,
                "updated_at": now,
            }
        )
    rows = [
        ("2026-10-01T00:00:00+00:00", "a@example.edu", "m1", 10, 20, True, False),
        ("2026-10-02T00:00:00+00:00", "a@example.edu", "m1", 30, 40, False, True),
        ("2026-10-02T01:00:00+00:00", "b@example.edu", "m2", 50, 60, True, False),
        ("2026-10-04T00:00:00+00:00", "b@example.edu", "m2", 70, 80, True, False),
    ]
    with engine.begin() as conn:
        conn.execute(
            insert(usage),
            [
                {
                    "ts": ts,
                    "email": email,
                    "provider": "deepseek",
                    "model": model,
                    "key_source": "owner",
                    "input_tokens": incoming,
                    "output_tokens": outgoing,
                    "estimated": estimated,
                    "ok": ok,
                    "error_kind": None,
                }
                for ts, email, model, incoming, outgoing, ok, estimated in rows
            ],
        )
    result = admin.usage_report(store, "admin@example.edu", since=date(2026, 10, 1), until=date(2026, 10, 3))
    assert len(result) == 3
    m1 = next(row for row in result if row["model"] == "m1" and row["day"] == "2026-10-02")
    assert (m1["requests"], m1["input_tokens"], m1["output_tokens"], m1["errors"], m1["estimated"]) == (
        1,
        30,
        40,
        1,
        1,
    )
    assert (
        len(
            admin.usage_report(
                store,
                "admin@example.edu",
                since=date(2026, 10, 1),
                until=date(2026, 10, 3),
                email="a@example.edu",
            )
        )
        == 2
    )
    assert (
        len(
            admin.usage_report(
                store, "admin@example.edu", since=date(2026, 10, 1), until=date(2026, 10, 3), model="m2"
            )
        )
        == 1
    )
    with pytest.raises(ValueError):
        admin.usage_report(store, "admin@example.edu", since=date(2026, 1, 1), until=date(2026, 4, 3))
    for actor in ("student@example.edu", "missing@example.edu"):
        with pytest.raises(admin.PermissionDenied):
            admin.usage_report(store, actor, since=date(2026, 10, 1), until=date(2026, 10, 3))

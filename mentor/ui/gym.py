"""Writing Gym interface; all learning content and quiz decisions stay local."""

from __future__ import annotations

import html
import random
import secrets
import uuid
from collections import OrderedDict
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st

from mentor.gym.bank import BankError, Banks, load_banks
from mentor.gym.drill import GradeError, generate_topic_sentences, grade_paraphrase
from mentor.gym.modes import GYM_MODES
from mentor.gym.quiz import daily_mix, shuffled_options
from mentor.gym.srs import due_cards, review
from mentor.gym.store import practice_store
from mentor.gym.weak import add_weak, mark_weak
from mentor.i18n import t
from mentor.llm.client import LLMError
from mentor.ui.cards import render_heading
from mentor.ui.llm_session import get_session_client

MODES = GYM_MODES
MODE_KEYS = dict(
    zip(MODES, ("gym.drill", "gym.cards", "gym.gapfill", "gym.phrases", "gym.weak", "gym.daily"), strict=True)
)
DAILY_MODE_KEYS = {
    "card": "gym.cards",
    "nawl_card": "gym.cards",
    "phrase": "gym.phrases",
    "gapfill": "gym.gapfill",
    "weak": "gym.weak",
    "drill": "gym.drill",
}


def _banks(cfg) -> Banks:
    return load_banks(str(Path(__file__).resolve().parents[2] / "data" / "gym"))


def _attempt(
    store,
    mode: str,
    item_id: str,
    skill: str,
    score: int | None,
    passed: bool,
    issue_kinds: list[str],
    started: float,
) -> None:
    now = datetime.now(UTC)
    store.add_attempt(
        {
            "attempt_id": uuid.uuid4().hex,
            "ts": now.isoformat(),
            "mode": mode,
            "item_id": item_id,
            "skill": skill,
            "score": score,
            "passed": passed,
            "issue_kinds": issue_kinds,
            "seconds": min(300.0, max(0.0, now.timestamp() - started)),
        }
    )


def _practice_timezone():
    try:
        return ZoneInfo(st.context.timezone or "UTC")
    except (AttributeError, KeyError, ValueError):
        return UTC


def _practice_today() -> date:
    return datetime.now(_practice_timezone()).date()


def _feedback(grade, sentence: str) -> None:
    palette = {
        "excellent": "#22A06B",
        "good": "#6D5DF6",
        "needs_work": "#C98A00",
        "meaning_changed": "#D64545",
    }
    issue_colors = {
        "grammar": "#D64545",
        "word_choice": "#6D5DF6",
        "register": "#C98A00",
        "meaning": "#D64545",
    }
    pieces, cursor = [], 0
    for issue in grade.issues:
        pieces.append(html.escape(sentence[cursor : issue.start]))
        pieces.append(
            f'<span style="text-decoration:underline wavy {issue_colors[issue.kind]};">'
            f"{html.escape(sentence[issue.start : issue.end])}</span>"
        )
        cursor = issue.end
    pieces.append(html.escape(sentence[cursor:]))
    with st.container(key="card-gym-feedback"):
        render_heading("rate_review", t("gym.feedback"))
        st.html(
            f'<div style="background:#fff;border:1px solid #ECEEF4;border-radius:12px;padding:16px;">'
            f'<strong style="color:{palette[grade.band]}">'
            f"{t('gym.score', score=grade.score, band=html.escape(t(f'gym.band.{grade.band}')))}</strong>"
            f"<p>{''.join(pieces).replace(chr(10), '<br>')}</p></div>"
        )
        if grade.issues:
            rows = "".join(
                f"<li><strong>{html.escape(t(f'gym.issue.{issue.kind}'))}</strong>: "
                f"{html.escape(issue.original)} → "
                f"{html.escape(issue.fix)} · {html.escape(issue.reason)}</li>"
                for issue in grade.issues
            )
            st.html(f'<ul style="padding-left:22px">{rows}</ul>')
        st.caption(t("gym.meaning") if grade.meaning_kept else t("gym.meaning_changed"))


def _drill(banks: Banks, cfg, project, store) -> None:
    sentences = list(banks.sentences) + list(st.session_state.get("gym_topic_sentences", []))
    skill_options = ["all", *sorted({row.skill for row in sentences})]
    initial_skill = st.session_state.pop("gym_focus_skill", None)
    if initial_skill in skill_options:
        st.session_state["gym-skill-filter"] = initial_skill
    else:
        st.session_state.setdefault("gym-skill-filter", "all")
    skill_labels = {
        value: t("gym.filter_all") if value == "all" else t(f"gym.skill.{value}") for value in skill_options
    }
    difficulty_labels = {0: t("gym.diff_all"), 1: "1", 2: "2", 3: "3"}
    col1, col2 = st.columns(2)
    skill = col1.selectbox(
        t("gym.skill"),
        skill_options,
        format_func=skill_labels.__getitem__,
        key="gym-skill-filter",
    )
    difficulty = col2.selectbox(
        t("gym.difficulty"),
        (0, 1, 2, 3),
        format_func=difficulty_labels.__getitem__,
        key="gym-difficulty",
    )
    candidates = [
        row
        for row in sentences
        if (skill == "all" or row.skill == skill) and (difficulty == 0 or row.difficulty == difficulty)
    ]
    if not candidates:
        candidates = list(banks.sentences)
    if "gym_current_sentence" not in st.session_state or st.session_state.get("gym_draw_filter") != (
        skill,
        difficulty,
    ):
        previous = st.session_state.get("gym_recent_sentences", [])
        available = [row for row in candidates if row.id not in previous[-5:]] or candidates
        seed = st.session_state.setdefault("gym_seed", secrets.randbits(64))
        draw_count = st.session_state.get("gym_draw_count", 0)
        sentence = random.Random(seed + draw_count).choice(available)
        st.session_state.gym_draw_count = draw_count + 1
        st.session_state.gym_current_sentence = sentence
        st.session_state.gym_draw_filter = (skill, difficulty)
        st.session_state.gym_recent_sentences = (previous + [sentence.id])[-8:]
        st.session_state.gym_tries = 0
        st.session_state.gym_grade = None
        st.session_state.gym_show_example = False
        st.session_state.gym_item_started = datetime.now(UTC).timestamp()
    sentence = st.session_state.gym_current_sentence
    drill_card = st.container(key="card-gym-drill")
    with drill_card:
        render_heading("edit_note", t("gym.drill"))
        st.markdown(f"**{t('gym.original')}**")
        st.html(
            f'<div style="background:#EEEBFE;border-radius:10px;padding:12px;">'
            f"{html.escape(sentence.text).replace(chr(10), '<br>')}</div>"
        )
        paraphrase = st.text_area(
            t("gym.paraphrase"), max_chars=cfg.gym.max_paraphrase_chars, key=f"gym-paraphrase-{sentence.id}"
        )
    if st.session_state.get("gym_graded_text") is not None and st.session_state.gym_graded_text != paraphrase:
        st.session_state.gym_grade = None
        st.session_state.gym_graded_text = None
    provider = st.session_state.get("llm_provider", cfg.llm.provider)
    from mentor.config import has_api_key

    has_key = has_api_key(cfg, provider)
    with drill_card:
        grade = st.session_state.get("gym_grade")
        tries = st.session_state.get("gym_tries", 0)
        can_show = tries >= cfg.gym.example_after_tries or bool(grade and grade.passed)
        with st.container(horizontal=True):
            submitted = st.button(t("gym.submit"), type="primary", disabled=not has_key, key="gym-submit")
            new_clicked = st.button(t("gym.new_sentence"), key="gym-new")
            next_clicked = st.button(t("gym.next"), disabled=not (grade and grade.passed), key="gym-next")
            example_clicked = st.button(t("gym.example"), disabled=not can_show, key="gym-show-example")
        if not has_key:
            st.caption(t("gym.missing_key"))
        if submitted:
            if not paraphrase.strip():
                st.warning(t("gym.empty"))
            else:
                st.session_state.gym_tries = st.session_state.get("gym_tries", 0) + 1
                from mentor.gym.drill import normalised_similarity

                if normalised_similarity(sentence.text, paraphrase) >= cfg.gym.near_copy_ratio:
                    st.warning(t("gym.near_copy"))
                    if st.session_state.gym_tries >= cfg.gym.example_after_tries:
                        st.rerun()
                else:
                    cache = st.session_state.setdefault("gym_grade_cache", OrderedDict())
                    try:
                        reason_language = "Vietnamese" if st.session_state.ui_language == "vi" else "English"
                        grade = grade_paraphrase(
                            get_session_client(cfg), sentence.text, paraphrase, reason_language, cfg, cache
                        )
                        st.session_state.gym_grade = grade
                        st.session_state.gym_graded_text = paraphrase
                        started = st.session_state.gym_item_started
                        _attempt(
                            store,
                            "drill",
                            sentence.id,
                            sentence.skill,
                            grade.score,
                            grade.passed,
                            [issue.kind for issue in grade.issues],
                            started,
                        )
                        st.session_state.gym_item_started = datetime.now(UTC).timestamp()
                        recurring = st.session_state.setdefault("gym_issue_counts", {})
                        seen_issues = set()
                        for issue in grade.issues:
                            if issue.kind in {"word_choice", "register"}:
                                source = "drill:" + " ".join(issue.original.casefold().split())
                                if source in seen_issues:
                                    continue
                                seen_issues.add(source)
                                recurring[source] = recurring.get(source, 0) + 1
                                if recurring[source] >= 2:
                                    store.save_state(
                                        "gym_weak",
                                        add_weak(
                                            store.load_state("gym_weak"),
                                            source,
                                            issue.original,
                                            issue.fix,
                                            _practice_today(),
                                        ),
                                    )
                        st.rerun()
                    except GradeError as error:
                        if str(error) == "near_copy":
                            st.warning(t("gym.near_copy"))
                        elif str(error) == "empty":
                            st.warning(t("gym.empty"))
                        else:
                            st.error(t("gym.bad_reply"))
                    except LLMError as error:
                        st.error(t(error.message_key, **error.params))
                        st.session_state.gym_item_started = datetime.now(UTC).timestamp()
        if new_clicked:
            st.session_state.pop("gym_current_sentence", None)
            st.rerun()
        grade = st.session_state.get("gym_grade")
        if next_clicked:
            if st.session_state.get("gym_daily_active"):
                st.session_state.setdefault("gym_daily_done", []).append("daily")
                st.session_state.pop("gym_daily_active", None)
            st.session_state.pop("gym_current_sentence", None)
            st.rerun()
        if example_clicked:
            st.session_state.gym_show_example = True
    if grade:
        _feedback(grade, st.session_state.get(f"gym-paraphrase-{sentence.id}", ""))
    if st.session_state.get("gym_show_example"):
        st.html(
            f'<div style="background:#E4F5EC;border-radius:10px;padding:12px;">'
            f"{html.escape(sentence.example).replace(chr(10), '<br>')}</div>"
        )
    elif not can_show:
        st.caption(t("gym.example_locked", count=cfg.gym.example_after_tries))
    st.caption(t("gym.tries", count=tries))
    with st.expander(t("gym.topic")):
        field, topic = project.details.field, project.details.topic
        if not (field or topic):
            st.info(t("gym.topic_empty"))
        if st.button(t("gym.topic"), disabled=not (field or topic) or not has_key, key="gym-more-topic"):
            try:
                result = generate_topic_sentences(
                    get_session_client(cfg),
                    field,
                    topic,
                    cfg,
                    st.session_state.setdefault("gym_topic_cache", OrderedDict()),
                )
                st.session_state.gym_topic_sentences = result
                st.session_state.pop("gym_current_sentence", None)
                st.rerun()
            except (GradeError, LLMError) as error:
                message = (
                    t("gym.bad_reply")
                    if isinstance(error, GradeError)
                    else t(error.message_key, **error.params)
                )
                st.error(message)


def _word_cards(banks: Banks, cfg, store) -> None:
    deck = st.selectbox(
        t("gym.deck"),
        ("upgrades", "nawl", "all"),
        format_func=lambda value: t(
            {"upgrades": "gym.upgrades", "nawl": "gym.nawl", "all": "gym.all_decks"}[value]
        ),
    )
    cards = [(item.id, item) for item in banks.upgrades] if deck != "nawl" else []
    if deck != "upgrades":
        cards += [(f"nawl:{item.word}", item) for item in banks.nawl]
    srs = store.load_state("srs_state")
    today = _practice_today()
    due = set(due_cards(srs, today))
    today_key = today.isoformat()
    if st.session_state.get("gym_new_cards_date") != today_key:
        st.session_state.gym_new_cards_date = today_key
        st.session_state.gym_new_cards_seen = []
    seen_today = st.session_state.setdefault("gym_new_cards_seen", [])
    new = [row for row in cards if row[0] not in srs and row[0] not in seen_today]
    new = new[: max(0, cfg.gym.new_cards_per_day - len(seen_today))]
    queue = [row for row in cards if row[0] in due] + new
    if not queue:
        with st.container(key="card-gym-word-empty"):
            render_heading("style", t("gym.cards"))
            st.markdown(
                f'<div class="mentor-empty">{html.escape(t("gym.nothing_due"))}</div>', unsafe_allow_html=True
            )
        return
    card_id, card = queue[0]
    if st.session_state.get("gym_card_started_id") != card_id:
        st.session_state.gym_card_started_id = card_id
        st.session_state.gym_card_started = datetime.now(UTC).timestamp()
    with st.container(key="card-gym-word"):
        deck_pill = t("gym.upgrades" if hasattr(card, "informal") else "gym.nawl")
        render_heading("style", t("gym.cards"), deck_pill)
        if hasattr(card, "informal"):
            st.markdown(f"### {html.escape(card.informal)}")
        else:
            st.markdown(f"### {html.escape(card.word)}")
            st.caption(card.pos)
        if st.button(t("gym.show_answer"), key="gym-card-answer"):
            st.session_state.gym_card_revealed = card_id
        if st.session_state.get("gym_card_revealed") == card_id:
            if hasattr(card, "academic"):
                st.markdown("**" + " · ".join(card.academic) + "**")
                st.markdown(f"**{card.collocation}**  \n{card.example}")
                if st.session_state.ui_language == "vi":
                    st.caption(card.vi)
            else:
                st.write(card.definition)
            with st.container(horizontal=True):
                for rating in ("again", "hard", "good", "easy"):
                    if st.button(t(f"gym.{rating}"), key=f"gym-rate-{rating}", width="content"):
                        store.save_state("srs_state", review(srs, card_id, rating, today))
                        if rating == "again":
                            store.save_state(
                                "gym_weak",
                                add_weak(
                                    store.load_state("gym_weak"),
                                    f"card:{card_id}",
                                    getattr(card, "informal", getattr(card, "word", "")),
                                    getattr(card, "academic", (getattr(card, "definition", ""),))[0],
                                    today,
                                ),
                            )
                        _attempt(
                            store,
                            "card",
                            card_id,
                            "vocab",
                            None,
                            rating != "again",
                            [],
                            st.session_state.gym_card_started,
                        )
                        if card_id not in srs and card_id not in seen_today:
                            seen_today.append(card_id)
                        st.session_state.pop("gym_card_revealed", None)
                        st.rerun()


def _gap_quiz(banks: Banks, store) -> None:
    index = st.session_state.get("gym_gap_index", 0)
    item = banks.gapfill[index % len(banks.gapfill)]
    if st.session_state.get("gym_gap_started_id") != item.id:
        st.session_state.gym_gap_started_id = item.id
        st.session_state.gym_gap_started = datetime.now(UTC).timestamp()
    options, answer = shuffled_options(item.id, item.options, item.answer)
    gap_card = st.container(key="card-gym-gapfill")
    with gap_card:
        render_heading(
            "quiz",
            t("gym.gapfill"),
            t("gym.daily_progress", done=index % len(banks.gapfill) + 1, total=len(banks.gapfill)),
        )
        st.write(item.sentence)
        choice = st.radio(t("gym.gapfill"), options, key=f"gap-{item.id}", label_visibility="collapsed")
    with gap_card:
        if st.button(
            t("gym.submit"),
            key=f"gap-submit-{item.id}",
            disabled=st.session_state.get("gym_gap_answered_id") == item.id,
        ):
            correct = options.index(choice) == answer
            st.session_state.gym_gap_answered_id = item.id
            st.session_state.gym_gap_result = correct
            (st.success if correct else st.error)(t("gym.correct") if correct else t("gym.incorrect"))
            st.info(item.why_vi if st.session_state.ui_language == "vi" else item.why)
            _attempt(
                store, "gapfill", item.id, item.focus, None, correct, [], st.session_state.gym_gap_started
            )
            if not correct:
                store.save_state(
                    "gym_weak",
                    add_weak(
                        store.load_state("gym_weak"),
                        f"gapfill:{item.id}",
                        item.sentence,
                        item.options[item.answer],
                        _practice_today(),
                    ),
                )
        elif st.session_state.get("gym_gap_answered_id") == item.id:
            correct = st.session_state.gym_gap_result
            (st.success if correct else st.error)(t("gym.correct") if correct else t("gym.incorrect"))
            st.info(item.why_vi if st.session_state.ui_language == "vi" else item.why)
        if st.session_state.get("gym_gap_answered_id") == item.id and st.button(
            t("gym.next"), key=f"gap-next-{item.id}"
        ):
            st.session_state.gym_gap_index = index + 1
            st.session_state.pop("gym_gap_answered_id", None)
            st.rerun()


def _phrase_mode(banks: Banks, store) -> None:
    sections = tuple(dict.fromkeys(item.section for item in banks.phrases))
    section = st.selectbox(t("gym.section"), sections, format_func=lambda value: t(f"gym.section.{value}"))
    chosen = [item for item in banks.phrases if item.section == section]
    browse, quiz = st.tabs([t("gym.browse"), t("gym.quiz")])
    with browse:
        for item in chosen:
            st.markdown(f"**{item.phrase}**")
            st.caption(item.use_vi if st.session_state.ui_language == "vi" else item.use)
    with quiz:
        if st.session_state.get("gym_phrase_section") != section:
            st.session_state.gym_phrase_section = section
            st.session_state.gym_phrase_index = 0
            st.session_state.pop("gym_phrase_answered_id", None)
        index = st.session_state.get("gym_phrase_index", 0)
        item = chosen[index % len(chosen)]
        if st.session_state.get("gym_phrase_started_id") != item.id:
            st.session_state.gym_phrase_started_id = item.id
            st.session_state.gym_phrase_started = datetime.now(UTC).timestamp()
        wrong = [row for row in banks.phrases if row.section != section]
        pool = [item, *random.Random(item.id).sample(wrong, 3)]
        answers = [row.phrase for row in pool]
        random.Random(item.id).shuffle(answers)
        phrase_card = st.container(key="card-gym-phrase")
        with phrase_card:
            render_heading("quiz", t("gym.quiz"), t("gym.daily_progress", done=index + 1, total=len(chosen)))
            choice = st.radio(
                item.use_vi if st.session_state.ui_language == "vi" else item.use,
                answers,
                key=f"phrase-{item.id}",
            )
        with phrase_card:
            if st.button(
                t("gym.submit"),
                key=f"phrase-submit-{item.id}",
                disabled=st.session_state.get("gym_phrase_answered_id") == item.id,
            ):
                correct = choice == item.phrase
                st.session_state.gym_phrase_answered_id = item.id
                st.session_state.gym_phrase_result = correct
                (st.success if correct else st.error)(t("gym.correct") if correct else t("gym.incorrect"))
                _attempt(
                    store, "phrase", item.id, section, None, correct, [], st.session_state.gym_phrase_started
                )
                if not correct:
                    store.save_state(
                        "gym_weak",
                        add_weak(
                            store.load_state("gym_weak"),
                            f"phrase:{item.id}",
                            item.use_vi if st.session_state.ui_language == "vi" else item.use,
                            item.phrase,
                            _practice_today(),
                        ),
                    )
            elif st.session_state.get("gym_phrase_answered_id") == item.id:
                correct = st.session_state.gym_phrase_result
                (st.success if correct else st.error)(t("gym.correct") if correct else t("gym.incorrect"))
            if st.session_state.get("gym_phrase_answered_id") == item.id and st.button(
                t("gym.next"), key=f"phrase-next-{item.id}"
            ):
                st.session_state.gym_phrase_index = index + 1
                st.session_state.pop("gym_phrase_answered_id", None)
                st.rerun()


def _weak_mode(store) -> None:
    weak = store.load_state("gym_weak")
    if not weak:
        with st.container(key="card-gym-weak-empty"):
            render_heading("lightbulb", t("gym.weak"))
            st.markdown(
                f'<div class="mentor-empty">{html.escape(t("gym.no_weak"))}</div>', unsafe_allow_html=True
            )
        return
    for source, item in list(weak.items()):
        with st.container(key=f"card-gym-weak-{source.replace(':', '-')}"):
            render_heading("lightbulb", t("gym.weak"))
            st.html(f"<strong>{html.escape(str(item['label']))}</strong> → {html.escape(str(item['fix']))}")
            left, middle, right = st.columns(3)
            if left.button(t("gym.know"), key=f"weak-know-{source}"):
                store.save_state("gym_weak", mark_weak(weak, source, True))
                st.rerun()
            if middle.button(t("gym.learning"), key=f"weak-learning-{source}"):
                store.save_state("gym_weak", mark_weak(weak, source, False))
                st.rerun()
            if right.button(t("gym.remove"), key=f"weak-remove-{source}"):
                updated = dict(weak)
                updated.pop(source, None)
                store.save_state("gym_weak", updated)
                st.rerun()


def _daily(banks: Banks, cfg, store) -> None:
    today = _practice_today()
    mix = st.session_state.get("gym_daily_mix")
    is_new_day = st.session_state.get("gym_daily_date") != today.isoformat()
    if is_new_day or not isinstance(mix, list):
        from mentor.config import has_api_key

        provider = st.session_state.get("llm_provider", cfg.llm.provider)
        mix = daily_mix(
            banks,
            store.load_state("srs_state"),
            store.load_state("gym_weak"),
            today,
            today.toordinal(),
            cfg.gym.daily_mix_size,
            has_api_key(cfg, provider),
        )
        st.session_state.gym_daily_mix = mix
        if is_new_day:
            st.session_state.gym_daily_done = []
            st.session_state.gym_daily_date = today.isoformat()
    done = st.session_state.setdefault("gym_daily_done", [])
    from mentor.gym.stats import streak_days

    streak = streak_days(store.attempts(), today, _practice_timezone())
    day_unit = t("progress.day" if streak == 1 else "progress.days", days=streak)
    st.caption(t("gym.streak", unit=day_unit))
    st.write(t("gym.daily_progress", done=len(done), total=len(mix)))
    if len(done) >= len(mix):
        st.success(t("gym.daily_done"))
        return
    while len(done) < len(mix):
        candidate = mix[len(done)]
        if candidate.mode != "weak" or candidate.item_id in store.load_state("gym_weak"):
            break
        done.append(candidate.item_id)
    if len(done) >= len(mix):
        st.success(t("gym.daily_done"))
        return
    item = mix[len(done)]
    started_key = f"{today.isoformat()}:{item.mode}:{item.item_id}"
    if st.session_state.get("gym_daily_item_started_id") != started_key:
        st.session_state.gym_daily_item_started_id = started_key
        st.session_state.gym_daily_item_started = datetime.now(UTC).timestamp()
    with st.container(key=f"card-gym-daily-{item.mode}"):
        render_heading("today", t("gym.daily"), t("gym.daily_item", item=len(done) + 1, total=len(mix)))
        mode_label = t(DAILY_MODE_KEYS.get(item.mode, "gym.weak"))
        st.caption(mode_label)

        def complete() -> None:
            st.session_state.pop("gym_daily_answer", None)
            st.session_state.pop("gym_daily_answer_id", None)
            done.append(item.item_id)
            st.rerun()

        if item.mode == "card":
            card = next((row for row in banks.upgrades if row.id == item.item_id), None)
            if card:
                st.markdown(f"### {card.informal}")
                if st.button(t("gym.show_answer"), key="daily-card-answer"):
                    st.session_state.gym_daily_reveal = item.item_id
                if st.session_state.get("gym_daily_reveal") == item.item_id:
                    st.write(" · ".join(card.academic))
                    st.write(card.collocation)
                    st.write(card.example)
                    if st.session_state.ui_language == "vi":
                        st.caption(card.vi)
                    with st.container(horizontal=True):
                        for rating in ("again", "hard", "good", "easy"):
                            if st.button(t(f"gym.{rating}"), key=f"daily-card-{rating}", width="content"):
                                store.save_state(
                                    "srs_state",
                                    review(store.load_state("srs_state"), item.item_id, rating, today),
                                )
                                if rating == "again":
                                    store.save_state(
                                        "gym_weak",
                                        add_weak(
                                            store.load_state("gym_weak"),
                                            f"card:{item.item_id}",
                                            card.informal,
                                            card.academic[0],
                                            today,
                                        ),
                                    )
                                _attempt(
                                    store,
                                    "card",
                                    item.item_id,
                                    "vocab",
                                    None,
                                    rating != "again",
                                    [],
                                    st.session_state.gym_daily_item_started,
                                )
                                complete()
            else:
                card = next((row for row in banks.nawl if f"nawl:{row.word}" == item.item_id), None)
                if card:
                    st.markdown(f"### {card.word} · {card.pos}")
                    if st.button(t("gym.show_answer"), key="daily-nawl-answer"):
                        st.session_state.gym_daily_reveal = item.item_id
                    if st.session_state.get("gym_daily_reveal") == item.item_id:
                        st.write(card.definition)
                        with st.container(horizontal=True):
                            for rating in ("again", "hard", "good", "easy"):
                                if st.button(t(f"gym.{rating}"), key=f"daily-nawl-{rating}", width="content"):
                                    store.save_state(
                                        "srs_state",
                                        review(store.load_state("srs_state"), item.item_id, rating, today),
                                    )
                                    if rating == "again":
                                        store.save_state(
                                            "gym_weak",
                                            add_weak(
                                                store.load_state("gym_weak"),
                                                f"card:{item.item_id}",
                                                card.word,
                                                card.definition,
                                                today,
                                            ),
                                        )
                                    _attempt(
                                        store,
                                        "card",
                                        item.item_id,
                                        "vocab",
                                        None,
                                        rating != "again",
                                        [],
                                        st.session_state.gym_daily_item_started,
                                    )
                                    complete()
        elif item.mode == "weak":
            weak = store.load_state("gym_weak")
            entry = weak.get(item.item_id)
            if entry:
                st.html(f"<strong>{html.escape(str(entry['label']))}</strong>")
                if st.button(t("gym.show_answer"), key="daily-weak-answer"):
                    st.html(f"<div>{html.escape(str(entry['fix']))}</div>")
                    st.session_state.gym_daily_reveal = item.item_id
                if st.session_state.get("gym_daily_reveal") == item.item_id:
                    if st.button(t("gym.know"), key="daily-weak-know"):
                        store.save_state("gym_weak", mark_weak(weak, item.item_id, True))
                        complete()
                    if st.button(t("gym.learning"), key="daily-weak-learning"):
                        store.save_state("gym_weak", mark_weak(weak, item.item_id, False))
                        complete()
        elif item.mode == "gapfill":
            question = next(row for row in banks.gapfill if row.id == item.item_id)
            options, answer = shuffled_options(question.id, question.options, question.answer)
            st.write(question.sentence)
            choice = st.radio(t("gym.gapfill"), options, key=f"daily-gap-{question.id}")
            answered = st.session_state.get("gym_daily_answer_id") == started_key
            if not answered and st.button(t("gym.submit"), key="daily-gap-submit"):
                correct = options.index(choice) == answer
                st.session_state.gym_daily_answer_id = started_key
                st.session_state.gym_daily_answer = correct
                _attempt(
                    store,
                    "gapfill",
                    question.id,
                    question.focus,
                    None,
                    correct,
                    [],
                    st.session_state.gym_daily_item_started,
                )
                if not correct:
                    store.save_state(
                        "gym_weak",
                        add_weak(
                            store.load_state("gym_weak"),
                            f"gapfill:{question.id}",
                            question.sentence,
                            question.options[question.answer],
                            today,
                        ),
                    )
            answered = st.session_state.get("gym_daily_answer_id") == started_key
            if answered:
                correct = st.session_state.gym_daily_answer
                (st.success if correct else st.error)(t("gym.correct") if correct else t("gym.incorrect"))
                st.info(question.why_vi if st.session_state.ui_language == "vi" else question.why)
            if answered and st.button(t("gym.next"), key="daily-gap-next"):
                complete()
        elif item.mode == "phrase":
            phrase = next(row for row in banks.phrases if row.id == item.item_id)
            distractors = [row for row in banks.phrases if row.section != phrase.section]
            choices = [phrase, *random.Random(phrase.id).sample(distractors, 3)]
            options = [row.phrase for row in choices]
            random.Random(phrase.id).shuffle(options)
            prompt = phrase.use_vi if st.session_state.ui_language == "vi" else phrase.use
            choice = st.radio(prompt, options, key=f"daily-phrase-{phrase.id}")
            answered = st.session_state.get("gym_daily_answer_id") == started_key
            if not answered and st.button(t("gym.submit"), key="daily-phrase-submit"):
                correct = choice == phrase.phrase
                st.session_state.gym_daily_answer_id = started_key
                st.session_state.gym_daily_answer = correct
                _attempt(
                    store,
                    "phrase",
                    phrase.id,
                    phrase.section,
                    None,
                    correct,
                    [],
                    st.session_state.gym_daily_item_started,
                )
                if not correct:
                    store.save_state(
                        "gym_weak",
                        add_weak(
                            store.load_state("gym_weak"),
                            f"phrase:{phrase.id}",
                            phrase.use_vi if st.session_state.ui_language == "vi" else phrase.use,
                            phrase.phrase,
                            today,
                        ),
                    )
            answered = st.session_state.get("gym_daily_answer_id") == started_key
            if answered:
                correct = st.session_state.gym_daily_answer
                (st.success if correct else st.error)(t("gym.correct") if correct else t("gym.incorrect"))
            if answered and st.button(t("gym.next"), key="daily-phrase-next"):
                complete()
        elif item.mode == "drill":
            if not st.session_state.get("gym_daily_active"):
                st.session_state.pop("gym_current_sentence", None)
                st.session_state.pop("gym_grade", None)
                st.session_state.pop("gym_show_example", None)
            st.session_state.gym_daily_active = True
            _drill(banks, cfg, st.session_state.project, store)


def render_gym_page(cfg) -> None:
    """Render all local practice modes and the explicitly triggered paraphrase grader."""
    project = st.session_state.project
    st.markdown(
        f'<div class="mentor-page-header"><h1>{html.escape(t("gym.title"))}</h1>'
        f'<div class="mentor-subline">{html.escape(t("gym.subtitle"))}</div></div>',
        unsafe_allow_html=True,
    )
    try:
        banks = _banks(cfg)
    except BankError:
        st.error(t("gym.bank_error"))
        return
    store = practice_store()
    mode = st.segmented_control(
        t("gym.mode"),
        MODES,
        format_func=lambda key: t(MODE_KEYS[key]),
        key="gym-mode",
        default=st.session_state.get("gym-mode", "drill"),
        selection_mode="single",
    )
    if mode != "daily":
        st.session_state.pop("gym_daily_active", None)
    if mode == "drill":
        _drill(banks, cfg, project, store)
    elif mode == "cards":
        _word_cards(banks, cfg, store)
    elif mode == "gapfill":
        _gap_quiz(banks, store)
    elif mode == "phrases":
        _phrase_mode(banks, store)
    elif mode == "weak":
        _weak_mode(store)
    elif mode == "daily":
        _daily(banks, cfg, store)
    st.markdown(
        t(
            "gym.credit",
            source="https://www.newgeneralservicelist.com/new-academic-word-list",
            license="https://creativecommons.org/licenses/by-sa/4.0/",
        )
    )

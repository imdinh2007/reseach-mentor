"""Local qualitative research helpers. Transcript content never leaves these pure functions."""

from __future__ import annotations

import csv
import io
import re
from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass

from mentor.files.extract import split_paragraphs
from mentor.textsafe import csv_safe as _esc
from mentor.textsafe import csv_unsafe as _unesc
from mentor.textsafe import markdown_escape


@dataclass(frozen=True)
class Flag:
    kind: str
    start: int
    end: int
    text: str


@dataclass(frozen=True)
class Segment:
    index: int
    speaker: str
    text: str


@dataclass(frozen=True)
class SegmentResult:
    segments: list[Segment]
    fell_back: bool = False


@dataclass(frozen=True)
class Agreement:
    po: float
    pe: float
    kappa: float | None
    n: int


_EMAIL = re.compile(r"(?<![\w.+-])[\w.+-]+@[\w-]+(?:\.[\w-]+)+", re.I)
_URL = re.compile(
    r"(?:https?://|www\.)[^\s<>\"']+|(?<![@\w])(?:[\w-]+\.)+[A-Za-z]{2,}(?:/[^\s<>\"']*)?", re.I
)
_PHONE = re.compile(r"(?<!\w)(?:\+\d{1,3}[ .-]?)?(?:\(\d{2,4}\)|\d{2,4})(?:[ .-]?\d){6,13}(?!\w)")
_ID = re.compile(r"(?<![\w])(?:[A-Za-z]{1,4}\d{6,}|\d{6,})(?![\w])")
_NAME_WORD = r"[^\W\d_][\w'’-]*"
_STOP = {
    "I",
    "The",
    "A",
    "An",
    "This",
    "That",
    "These",
    "Those",
    "We",
    "They",
    "He",
    "She",
    "It",
    "My",
    "Our",
    "Their",
    "In",
    "On",
    "At",
    "For",
    "But",
    "And",
    "However",
    "Then",
    "When",
    "What",
    "Why",
    "How",
    "Interviewer",
    "Participant",
    "Moderator",
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
    "Note",
    "Hello",
    "Hi",
    "Dear",
    "Thanks",
    "Thank",
    "Yes",
    "No",
    "Okay",
    "Well",
    "So",
    "Please",
    "See",
}


def _decode_csv(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


def unique_name(name: str, existing, max_length: int = 120) -> str:
    """Return a nonempty normalized display name unique under casefold comparison."""
    base = re.sub(r"\s+", " ", str(name).strip())[:max_length] or "Untitled"
    used = {re.sub(r"\s+", " ", str(item).strip()).casefold() for item in existing}
    if base.casefold() not in used:
        return base
    number = 2
    while (base[: max_length - len(f" ({number})")] + f" ({number})").casefold() in used:
        number += 1
    suffix = f" ({number})"
    return base[: max_length - len(suffix)] + suffix


def find_identifiers(text: str) -> list[Flag]:
    """Find likely identifiers; deterministic overlaps resolve by longest span first."""
    candidates: list[Flag] = []
    for kind, regex in (("email", _EMAIL), ("url", _URL), ("phone", _PHONE), ("id_number", _ID)):
        for match in regex.finditer(text):
            value = match.group().rstrip(".,;:)")
            if kind == "phone":
                digits = sum(char.isdigit() for char in value)
                if digits == len(value) and digits >= 12:
                    continue  # Unformatted 12-digit runs are more likely national IDs.
                if not 9 <= digits <= 15 or re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                    continue
            if kind == "id_number" and (
                re.fullmatch(r"\d{4}", value) or re.fullmatch(r"\d{4}-\d{2}-\d{2}", value)
            ):
                continue
            candidates.append(Flag(kind, match.start(), match.start() + len(value), value))
    # Sentence-initial names are usually ordinary prose. Keep names repeated mid-sentence,
    # plus speaker labels, because those are likely identifiable people.
    word_re = re.compile(r"[^\W\d_][\w'’-]*", re.UNICODE)
    words = list(word_re.finditer(text))
    spans = []
    name_stop = _STOP - {"An", "A", "The"}
    for i, word in enumerate(words):
        if (
            not word.group()[0].isupper()
            or word.group() in _STOP
            or re.fullmatch(r"P\d+", word.group(), re.I)
        ):
            continue
        run = [word]
        for following in words[i + 1 : i + 3]:
            if (
                following.start() <= run[-1].end() + 1
                and following.group()[0].isupper()
                and following.group() not in name_stop
            ):
                run.append(following)
            else:
                break
        value = " ".join(x.group() for x in run)
        spans.append((word.start(), run[-1].end(), value))
    placeholder_re = re.compile(r"\[[^\[\]\r\n]{1,40}\]")
    placeholders = [(match.start(), match.end()) for match in placeholder_re.finditer(text)]
    unprotected_spans = []
    placeholder_index = 0
    for start, end, phrase in spans:
        while placeholder_index < len(placeholders) and placeholders[placeholder_index][1] <= start:
            placeholder_index += 1
        overlaps_placeholder = (
            placeholder_index < len(placeholders)
            and placeholders[placeholder_index][0] < end
        )
        if not overlaps_placeholder:
            unprotected_spans.append((start, end, phrase))
    spans = unprotected_spans
    mid_sentence_values = set()
    sentence_starts = {}
    labels = set()
    line_starts = [0]
    line_starts.extend(match.end() for match in re.finditer(r"\n", text))
    sentence_offsets = {match.end() for match in re.finditer(r"[.!?][\"'’”)]*\s+", text)}
    for start, end, value in spans:
        line_start = line_starts[bisect_right(line_starts, start) - 1]
        at_sentence_start = start == 0 or start in sentence_offsets
        at_line_start = not text[line_start:start].strip()
        label = re.match(r"^[ \t]*(\[P\d+\]|[\wÀ-ỹ'-]+(?:\s+[\wÀ-ỹ'-]+){0,3}):", text[line_start:])
        is_label = bool(label and line_start + label.start(1) <= start < line_start + label.end(1))
        speaker_prefix = r"^[ \t]*(?:\[P\d+\]|[\wÀ-ỹ'-]+(?:\s+[\wÀ-ỹ'-]+){0,3}):[ \t]*$"
        after_speaker = bool(re.match(speaker_prefix, text[line_start:start]))
        sentence_starts[(start, end)] = at_sentence_start or at_line_start or after_speaker
        if is_label:
            labels.add((start, end))
        if not at_sentence_start and not at_line_start and not after_speaker and not is_label:
            mid_sentence_values.add(value.casefold())
    present_values = set()
    for _start, _end, phrase in spans:
        present_values.add(phrase.casefold())
    for start, end, phrase in spans:
        value = phrase.casefold()
        if value not in present_values:
            continue
        is_label = (start, end) in labels
        at_start = sentence_starts[(start, end)]
        if is_label or (not at_start or value in mid_sentence_values):
            candidates.append(Flag("name", start, end, phrase))
    priorities = {"email": 0, "url": 0, "phone": 0, "id_number": 0, "name": 1}
    ordered = sorted(candidates, key=lambda f: (priorities[f.kind], -(f.end - f.start), f.start))
    accepted: list[Flag] = []
    accepted_starts: list[int] = []
    for candidate in ordered:
        index = bisect_right(accepted_starts, candidate.start)
        overlaps_previous = index > 0 and accepted[index - 1].end > candidate.start
        overlaps_next = index < len(accepted) and accepted[index].start < candidate.end
        if not overlaps_previous and not overlaps_next:
            accepted_starts.insert(index, candidate.start)
            accepted.insert(index, candidate)
    return sorted(accepted, key=lambda flag: flag.start)


def apply_replacements(text: str, flags: list[Flag], choices: dict[str, str]) -> str:
    """Apply verified spans right-to-left so earlier offsets remain valid."""
    names: dict[str, str] = {}
    reserved = {int(x) for x in re.findall(r"\[?P(\d+)\]?", text, re.I)}
    reserved.update(int(x) for value in choices.values() for x in re.findall(r"\[?P(\d+)\]?", value, re.I))
    next_name = 1
    # Assign pseudonyms in reading order even though replacements are applied backwards.
    for flag in sorted(flags, key=lambda item: item.start):
        chosen = choices.get(flag.text.casefold(), choices.get(flag.text, ""))
        if flag.kind == "name" and not chosen and flag.text.casefold() not in names:
            while next_name in reserved:
                next_name += 1
            names[flag.text.casefold()] = f"[P{next_name}]"
            reserved.add(next_name)
            next_name += 1
    result = text
    for flag in reversed(flags):
        default = {"email": "[Email]", "phone": "[Phone]", "url": "[URL]", "id_number": "[ID]"}.get(flag.kind)
        key = flag.text.casefold()
        replacement = choices.get(key, choices.get(flag.text, ""))
        if replacement == "__KEEP__":
            replacement = flag.text
        elif flag.kind == "name" and not replacement:
            replacement = names[key]
        elif not replacement:
            replacement = default or "[P1]"
        result = result[: flag.start] + replacement + result[flag.end :]
    return result


def segment(text: str, mode: str) -> SegmentResult:
    if mode == "paragraph":
        parts = split_paragraphs(text)
        return SegmentResult([Segment(i, "", part) for i, part in enumerate(parts)])
    pattern = re.compile(
        r"^\s*(?:(?:\[?\d{2}:\d{2}(?::\d{2})?\]?|\(\d{2}:\d{2}\))\s*)?(\[P\d+\]|[\wÀ-ỹ'-]+(?:\s+[\wÀ-ỹ'-]+){0,3}):\s*(.*)$"
    )
    turns: list[tuple[str, list[str]]] = []
    preamble: list[str] = []
    for line in text.splitlines():
        match = pattern.match(line)
        if match:
            turns.append((match.group(1).strip("[]"), [match.group(2)] if match.group(2) else []))
        elif turns:
            turns[-1][1].append(line.strip())
        elif line.strip():
            preamble.append(line.strip())
    if not turns:
        return SegmentResult(segment(text, "paragraph").segments, True)
    parts = []
    if preamble:
        parts.append(("", "\n".join(preamble)))
    parts.extend((speaker, "\n".join(lines).strip()) for speaker, lines in turns)
    nonempty = [(speaker, body) for speaker, body in parts if body.strip()]
    return SegmentResult([Segment(i, speaker, body) for i, (speaker, body) in enumerate(nonempty)])


def code_frequency(transcripts, codings, codebook):
    names = {c["id"]: c["name"] for c in codebook}
    by_id = {t["id"]: t["name"] for t in transcripts}
    out = {
        c["id"]: {
            "name": c["name"],
            "by_transcript": {name: 0 for name in by_id.values()},
            "total": 0,
            "transcripts": 0,
        }
        for c in codebook
    }
    used = {code: set() for code in names}
    for row in codings:
        for code in row.get("code_ids", []):
            if code in out and row.get("transcript_id") in by_id:
                out[code]["by_transcript"][by_id[row["transcript_id"]]] += 1
                out[code]["total"] += 1
                used[code].add(row["transcript_id"])
    for code in names:
        out[code]["transcripts"] = len(used[code])
    return out


def co_occurrence(codings, codebook):
    ids = [c["id"] for c in codebook]
    matrix = {a: {b: 0 for b in ids} for a in ids}
    for row in codings:
        present = set(row.get("code_ids", [])) & set(ids)
        for a in present:
            for b in present:
                matrix[a][b] += 1
    return matrix


def saturation(transcripts_in_order, codings):
    known: set[str] = set()
    result = []
    for transcript in transcripts_in_order:
        tid = transcript["id"] if isinstance(transcript, dict) else transcript
        new = sorted(
            {code for row in codings if row.get("transcript_id") == tid for code in row.get("code_ids", [])}
            - known
        )
        known.update(new)
        result.append(
            {"transcript_id": tid, "new_codes": new, "new_count": len(new), "cumulative": len(known)}
        )
    return result


def _safe_heading(value: str) -> str:
    return markdown_escape(value)


def quotes_by_theme_markdown(themes, codebook, transcripts, codings, language="en") -> str:
    codes = {c["id"]: c["name"] for c in codebook}
    names = {t["id"]: t["name"] for t in transcripts}
    rows = {(r.get("transcript_id"), r.get("segment")): set(r.get("code_ids", [])) for r in codings}
    out = []
    for theme in themes:
        out.extend(
            [
                f"## {_safe_heading(theme['name'])}",
                "",
                markdown_escape(theme.get("definition", "")),
                "",
                ("Mã: " if language == "vi" else "Codes: ")
                + ", ".join(markdown_escape(codes[c]) for c in theme.get("code_ids", []) if c in codes),
                "",
            ]
        )
        for transcript in transcripts:
            data = segment(transcript.get("text", ""), transcript.get("segment_mode", "paragraph"))
            for seg in data.segments:
                if rows.get((transcript["id"], seg.index), set()) & set(theme.get("code_ids", [])):
                    out.append(f"> {markdown_escape(seg.text.replace(chr(10), ' '))}")
                    label = "đoạn" if language == "vi" else "segment"
                    out.append(
                        f"> ({markdown_escape(names[transcript['id']])}, {label} {seg.index + 1})\n"
                    )
    return "\n".join(out)


def codebook_to_csv(codebook) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["name", "definition", "include", "exclude", "example"])
    for code in codebook:
        writer.writerow(
            [_esc(str(code.get(k, ""))) for k in ("name", "definition", "include", "exclude", "example")]
        )
    return output.getvalue()


def codebook_from_csv(data: bytes, cfg, existing=()):
    if len(data) > getattr(cfg.methods, "max_codebook_bytes", 1_000_000):
        return [], {"error": "too_large", "duplicates": [], "skipped": 0}
    text = _decode_csv(data)
    try:
        delimiter = csv.Sniffer().sniff(text.splitlines()[0] if text else "", delimiters=",;\t").delimiter
    except (csv.Error, IndexError):
        delimiter = ","
    reader = csv.DictReader(
        io.StringIO(text, newline=""), delimiter=delimiter, quotechar='"', doublequote=True
    )
    required = ["name", "definition", "include", "exclude", "example"]
    try:
        fields = reader.fieldnames
    except csv.Error:
        return [], {"error": "parse", "duplicates": [], "skipped": 0}
    if not fields or not set(required).issubset({x.strip().lower() for x in fields}):
        return [], {"error": "header", "duplicates": [], "skipped": 0}
    def normalize_name(value):
        return re.sub(r"\s+", " ", str(value).strip())

    existing_names = {
        normalize_name(item.get("name", "") if isinstance(item, dict) else item).casefold()
        for item in existing
    }
    result = []
    duplicates = []
    duplicate_count = 0
    skipped = 0
    caps = {
        "name": 80,
        "definition": cfg.methods.note_chars,
        "include": cfg.methods.note_chars,
        "exclude": cfg.methods.note_chars,
        "example": cfg.methods.note_chars,
    }
    try:
        rows = list(reader)
    except csv.Error:
        return [], {"error": "parse", "duplicates": [], "skipped": 0}
    for row in rows:
        if len(result) >= cfg.methods.max_codes:
            skipped += 1
            continue
        item = {}
        for key in required:
            value = _unesc(str(next((v for k, v in row.items() if k and k.strip().lower() == key), "") or ""))
            item[key] = value[: caps[key]]
        name = item["name"]
        name = re.sub(r"\s+", " ", name.strip())
        item["name"] = name
        if not name:
            skipped += 1
            continue
        if name.casefold() in existing_names:
            duplicate_count += 1
            if len(duplicates) < 5:
                duplicates.append(name)
            continue
        existing_names.add(name.casefold())
        result.append(item)
    return result, {
        "error": "",
        "duplicates": duplicates,
        "duplicate_count": duplicate_count,
        "skipped": skipped,
    }


def codings_to_csv(transcripts, codings, codebook) -> str:
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(["transcript", "segment", "code"])
    names = {c["id"]: c["name"] for c in codebook}
    by_id = {t["id"]: t["name"] for t in transcripts}
    for row in codings:
        for code in row.get("code_ids", []):
            if code in names and row.get("transcript_id") in by_id:
                writer.writerow([_esc(by_id[row["transcript_id"]]), row["segment"] + 1, _esc(names[code])])
    return out.getvalue()


def segments_to_csv(transcripts) -> str:
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(["transcript", "segment", "speaker", "text"])
    for tr in transcripts:
        for seg in segment(tr.get("text", ""), tr.get("segment_mode", "paragraph")).segments:
            writer.writerow([_esc(tr.get("name", "")), seg.index + 1, _esc(seg.speaker), _esc(seg.text)])
    return out.getvalue()


def codings_from_csv(data: bytes, transcripts, codebook, cfg):
    report = {
        "unknown_transcripts": [],
        "unknown_segments": [],
        "unknown_codes": [],
        "transcript_ids": [],
        "rows": 0,
        "error": "",
    }
    if len(data) > getattr(cfg.methods, "max_codebook_bytes", 1_000_000):
        report["error"] = "too_large"
        return [], report
    text = _decode_csv(data)
    try:
        reader = csv.DictReader(io.StringIO(text, newline=""))
        valid_segments = {
            t["id"]: len(segment(t["text"], t.get("segment_mode", "paragraph")).segments) for t in transcripts
        }
    except (csv.Error, UnicodeError):
        report["error"] = "parse"
        return [], report
    try:
        fields = reader.fieldnames
    except csv.Error:
        report["error"] = "parse"
        return [], report
    if not fields or not {"transcript", "segment", "code"}.issubset(set(fields)):
        report["error"] = "header"
        return [], report
    by_name = {t["name"]: t for t in transcripts}
    code_ids = {c["name"].casefold(): c["id"] for c in codebook}
    grouped = {}
    try:
        rows = list(reader)
    except csv.Error:
        report["error"] = "parse"
        return [], report
    for row in rows:
        if report["rows"] >= cfg.methods.max_coding_rows:
            report["error"] = "row_limit"
            break
        report["rows"] += 1
        tr = by_name.get(_unesc(row.get("transcript", "") or ""))
        code = code_ids.get(_unesc(row.get("code") or "").casefold())
        if not tr:
            report["unknown_transcripts"].append(row.get("transcript", ""))
            continue
        if tr["id"] not in report["transcript_ids"]:
            report["transcript_ids"].append(tr["id"])
        try:
            index = int(row.get("segment") or "") - 1
        except (ValueError, TypeError):
            index = -1
        if index < 0 or index >= valid_segments[tr["id"]]:
            report["unknown_segments"].append(row.get("segment", ""))
            continue
        if not code:
            report["unknown_codes"].append(row.get("code", ""))
            continue
        grouped.setdefault((tr["id"], index), set()).add(code)
    summary = {
        key: {"count": len(report[key]), "examples": report[key][:5]}
        for key in ("unknown_transcripts", "unknown_segments", "unknown_codes")
    }
    summary.update({key: value for key, value in report.items() if key not in summary})
    return [
        {"transcript_id": t, "segment": s, "code_ids": sorted(c)} for (t, s), c in grouped.items()
    ], summary


def cohen_kappa(a: Sequence[bool], b: Sequence[bool]) -> Agreement:
    if len(a) != len(b) or not a:
        return Agreement(0, 0, None, 0)
    counts = [0, 0, 0, 0]
    for left, right in zip(a, b, strict=True):
        counts[0 if left and right else 1 if left else 2 if right else 3] += 1
    return kappa_from_counts(*counts)


def kappa_from_counts(a: int, b: int, c: int, d: int) -> Agreement:
    """Compute agreement from (yes/yes, yes/no, no/yes, no/no) counts."""
    n = a + b + c + d
    if n <= 0:
        return Agreement(0, 0, None, 0)
    pa = (a + b) / n
    pb = (a + c) / n
    po = (a + d) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    kappa = (po - pe) / (1 - pe) if pe != 1 else None
    if kappa is not None and abs(kappa) < 1e-12:
        kappa = 0.0
    return Agreement(po, pe, kappa, n)


def agreement(mine, theirs, transcripts, codebook):
    # A long-format coding file only has rows for positive decisions. Once a
    # transcript appears, every one of its segments belongs to the universe;
    # missing rows mean that coder marked a code absent.
    included_transcripts = {r["transcript_id"] for r in theirs}
    universe = {
        (transcript["id"], seg.index)
        for transcript in transcripts
        if transcript["id"] in included_transcripts
        for seg in segment(transcript.get("text", ""), transcript.get("segment_mode", "paragraph")).segments
    }
    mine_map = {(r["transcript_id"], r["segment"]): set(r["code_ids"]) for r in mine}
    their_map = {(r["transcript_id"], r["segment"]): set(r["code_ids"]) for r in theirs}
    per_code = {}
    disagreements = []
    disagreement_counts = {}
    overall_counts = [0, 0, 0, 0]
    for code in codebook:
        counts = [0, 0, 0, 0]
        code_refs = 0
        for key in sorted(universe):
            av = code["id"] in mine_map.get(key, set())
            bv = code["id"] in their_map.get(key, set())
            bucket = 0 if av and bv else 1 if av else 2 if bv else 3
            counts[bucket] += 1
            overall_counts[bucket] += 1
            if av != bv:
                disagreement_counts[code["id"]] = disagreement_counts.get(code["id"], 0) + 1
                if code_refs < 5:
                    disagreements.append({
                        "transcript_id": key[0], "segment": key[1], "code_id": code["id"],
                        "code": code["name"], "mine": av, "theirs": bv,
                    })
                    code_refs += 1
        per_code[code["id"]] = kappa_from_counts(*counts)
    return {
        "overall": kappa_from_counts(*overall_counts),
        "per_code": per_code,
        "disagreements": disagreements,
        "disagreement_counts": disagreement_counts,
        "universe_n": len(universe),
    }


def ranked_disagreement_groups(disagreements, references_per_code=5, counts=None):
    """Rank codes by disagreement count and retain representative segment references."""
    grouped = {}
    for row in disagreements:
        grouped.setdefault(row["code_id"], []).append(row)
    return [
        {
            "code_id": code_id,
            "count": (counts or {}).get(code_id, len(rows)),
            "references": rows[:references_per_code],
        }
        for code_id, rows in sorted(
            grouped.items(), key=lambda pair: (-(counts or {}).get(pair[0], len(pair[1])), pair[0])
        )
    ]


@dataclass(frozen=True)
class LintIssue:
    kind: str


def lint_question(text: str, section: str = "main") -> list[LintIssue]:
    issues = []
    low = text.casefold()
    start = low.strip()
    closed = re.match(
        r"^(do|does|did|is|are|was|were|have|has|had|can|could|would|will|should|shall|may)\b", start
    )
    anything_else = section == "closing" and re.match(r"^is there anything else\b", start)
    if closed and not anything_else:
        issues.append(LintIssue("closed"))
    if re.search(r"don't you think|wouldn't you agree|how much did you enjoy|how great|how bad", low):
        issues.append(LintIssue("leading"))
    if re.search(r"\b(and|or)\b", low) and low.count("?") <= 1 and len(low.split()) >= 7:
        issues.append(LintIssue("double_barrelled"))
    if start.startswith("why "):
        issues.append(LintIssue("why"))
    if re.search(r"\b[A-Z]{2,6}\b", text):
        issues.append(LintIssue("jargon"))
    if len(text.split()) > 30:
        issues.append(LintIssue("too_long"))
    return issues


def estimate_minutes(items, kind: str = "interview") -> tuple[int, int]:
    from mentor.methods.content import load_interview_bank

    bank = load_interview_bank()
    ranges = bank["section_minutes"]
    low = high = 0
    for item in items:
        section = item.get("section", "main")
        bounds = ranges.get(section, [1, 2])
        low += bounds[0]
        high += bounds[1]
    multiplier = bank.get("focus_group_multiplier", 1.5) if kind == "focus_group" else 1
    return round(low * multiplier), round(high * multiplier)


def guide_markdown(items, language="en") -> str:
    labels = (
        {"opening": "Mở đầu", "main": "Câu hỏi chính", "probe": "Câu hỏi gợi mở", "closing": "Kết thúc"}
        if language == "vi"
        else {"opening": "Opening", "main": "Main questions", "probe": "Probes", "closing": "Closing"}
    )
    out = ["# " + ("Hướng dẫn phỏng vấn" if language == "vi" else "Interview guide"), ""]
    for section in labels:
        rows = [x for x in items if x.get("section") == section]
        if rows:
            out += (
                [f"## {labels[section]}", ""]
                + [f"- {markdown_escape(x.get('text', ''))}" for x in rows]
                + [""]
            )
    return "\n".join(out)


def guide_text(items, language="en") -> str:
    labels = (
        {
            "opening": "Mở đầu",
            "main": "Câu hỏi chính",
            "probe": "Câu hỏi gợi mở",
            "closing": "Kết thúc",
        }
        if language == "vi"
        else {
            "opening": "Opening",
            "main": "Main questions",
            "probe": "Probes",
            "closing": "Closing",
        }
    )
    return "\n".join(
        f"[{labels.get(x.get('section', 'main'), 'Main questions')}] {x.get('text', '')}" for x in items
    )

import hashlib
import re
import unicodedata
from collections import Counter
from pathlib import Path

import pytest

from mentor.gym.bank import BankError, load_banks

ROOT = Path(__file__).parents[1]
PHRASE_SECTIONS = {"hedging", "signposting", "gap", "methods", "results", "limitations", "conclusions"}


def _latin_vietnamese_text(value: str) -> bool:
    for char in value:
        category = unicodedata.category(char)
        if (char.isalpha() and "LATIN" in unicodedata.name(char, "")) or char.isdigit():
            continue
        if char.isspace() or category.startswith("P"):
            continue
        return False
    return True


def test_banks_meet_content_and_nawl_contracts():
    banks = load_banks(ROOT / "data/gym")
    assert len(banks.sentences) == 154
    assert len(banks.upgrades) >= 180
    assert len({item.informal for item in banks.upgrades}) == len(banks.upgrades)
    assert len({item.example for item in banks.upgrades}) == len(banks.upgrades)
    assert len({item.academic[0].casefold() for item in banks.upgrades}) >= 120
    assert all("the study aimed to" not in item.example.casefold() for item in banks.upgrades)
    assert len(banks.gapfill) >= 150
    assert len({item.sentence for item in banks.gapfill}) == len(banks.gapfill)
    assert len({frozenset(option.casefold() for option in item.options) for item in banks.gapfill}) >= 100
    assert len(banks.phrases) >= 140
    assert {item.section for item in banks.phrases} == PHRASE_SECTIONS
    assert len(banks.nawl) == 958
    for skill in {item.skill for item in banks.sentences}:
        assert sum(item.skill == skill for item in banks.sentences) >= 20
    for section in {item.section for item in banks.phrases}:
        assert sum(item.section == section for item in banks.phrases) >= 20
    translated = [item.vi for item in banks.upgrades]
    translated.extend(item.why_vi for item in banks.gapfill)
    translated.extend(item.use_vi for item in banks.phrases)
    for value in translated:
        assert _latin_vietnamese_text(value)
    stripped_sentences = set()
    for item in banks.gapfill:
        before_blank = item.sentence.split("___", 1)[0]
        if "," in before_blank:
            remainder = item.sentence.split(",", 1)[1].strip()
        else:
            remainder = item.sentence
        normalized = " ".join(remainder.casefold().split())
        assert normalized not in stripped_sentences
        stripped_sentences.add(normalized)
    for rows, content in ((banks.upgrades, "example"), (banks.gapfill, "sentence")):
        openings = Counter(tuple(re.findall(r"[a-z0-9]+", getattr(item, content).casefold())[:5])
                           for item in rows)
        assert max(openings.values()) <= len(rows) * 0.05
    digest = hashlib.sha256((ROOT / "data/vocab/NAWL_12_with_en_definitions.csv").read_bytes()).hexdigest()
    source = (ROOT / "data/vocab/SOURCE.md").read_text()
    assert digest in source


def test_academic_examples_and_upgrade_pairs_preserve_meaning():
    banks = load_banks(ROOT / "data/gym")
    examples = {item.id: item.example for item in banks.sentences}
    assert examples["s072"] == "The device may detect leaks in the pipeline."
    assert examples["s080"] == "The intervention may lead to better test scores."
    assert examples["s091"] == "The team estimated the amount of water removed by the filter."
    assert examples["s104"] == "The small trial suggests that the drug may be safe."
    assert examples["s122"] == "The clinic changed its hours, and patient attendance increased."
    assert examples["s151"] == "The new filter may remove contaminants from drinking water."
    upgrades = {item.id: item.informal for item in banks.upgrades}
    assert upgrades["u090"] == "pay someone for work"
    assert upgrades["u115"] == "be similar to"
    assert upgrades["u116"] == "perform better than"
    assert upgrades["u117"] == "make worse"
    assert upgrades["u133"] == "become liable for costs"


def test_malformed_bank_raises_clear_error(tmp_path):
    (tmp_path / "sentences.json").write_text('{"version":2,"items":[]}', encoding="utf-8")
    with pytest.raises(BankError, match="version 1"):
        load_banks(tmp_path)


def test_gapfill_answers_are_named_and_distractors_are_english():
    banks = load_banks(ROOT / "data/gym")
    invented_particle_form = re.compile(
        r"\b(?:increased|mentioned|conducted|warned|helped|listed|removed|separated|"
        r"sorted|admitted|normalized|regularized|applied|changed|watched|made|did|"
        r"put|credited|matched)\s+(?:up|on|away|out)$",
        re.IGNORECASE,
    )
    real_phrasal_verbs = {"picked up", "split up", "left out"}

    for item in banks.gapfill:
        answer = item.options[item.answer]
        first_word = re.split(r"\s+", answer.strip(), maxsplit=1)[0].casefold()
        assert first_word in item.why.casefold()
        assert first_word in item.why_vi.casefold()
        for option in item.options:
            if option.casefold() not in real_phrasal_verbs:
                assert not invented_particle_form.search(option), (item.id, option)

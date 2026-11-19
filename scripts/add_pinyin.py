#!/usr/bin/env python3
"""One-off: pinyin for the entries that have none, from CC-CEDICT.

    PYTHONPATH=../NTUMC:../NTUMC/scripts ../NTUMC/.venv/bin/python scripts/add_pinyin.py \
        CEDICT.gz [--held HELD.tsv] [--apply]

An entry made by ``add_sense`` has no pinyin.  Each entry without one,
written only in Chinese characters, gets a ``set_pronunciation`` record
at the end of the change log:

* the reading of the word in CC-CEDICT, if it has just one (after
  NTU-MC's addpinyin.py has put aside readings that are only a surname,
  a cross-reference and so on);
* if CC-CEDICT has several, the one in CHOSEN: Claude read the senses of
  the entry and the definitions CC-CEDICT gives each reading, and chose
  among them (2026-11-19).  Nothing is chosen that CC-CEDICT does not have;
* if the word is not in CC-CEDICT, a reading put together from the
  longest words in it that are, and then from single characters (their
  most frequent reading), with ``notation`` ``composed``, as before.

Entries are left without pinyin, and listed in HELD.tsv, if a character
is not in CC-CEDICT, if the lemma has anything but Chinese characters
(Latin letters, digits, hyphens), or if the composed reading is in
WRONG.  Without --apply nothing is written; a second run adds nothing.
"""

import argparse
import csv
import logging
import re
from pathlib import Path

import addpinyin
from ntumc.wordnet import changes, lmf
from ntumc.wordnet.changes import Change
from ntumc.wordnet.model import Entry

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "build" / "base" / "cow-1.1.xml"
LOG = ROOT / "changes" / "cow-1.1.jsonl"
DATE = "2026-11-19"
CEDICT = "CC-CEDICT (cedict_1_0_ts_utf-8_mdbg)"
HAN = re.compile(r"[㐀-䶿一-鿿]+")

# (lemma, pos): the reading, and the sense it was chosen for
CHOSEN = {
    ("少", "a"): ("shao3", "few, not young"),
    ("横", "r"): ("heng2", "crosswise, not harsh"),
    ("看", "n"): ("kan4", "looking, not guarding"),
    ("臭", "a"): ("chou4", "repulsive, not the sense of smell"),
    ("差", "r"): ("cha4", "poorly, not a difference or an errand"),
    ("好吃", "n"): ("hao3 chi1", "tasty, not fond of eating"),
    ("削", "v"): ("xiao1", "to peel with a knife"),
    ("中意", "a"): ("zhong4 yi4", "to one's liking, not Sino-Italian"),
    ("量", "v"): ("liang2", "to measure, not an amount"),
    ("糊", "n"): ("hu4", "paste, not to smear"),
    ("裁缝", "n"): ("cai2 feng5", "a tailor, not to tailor"),
    ("闷", "a"): ("men1", "stuffy, not bored"),
    ("东西", "r"): ("dong1 xi1", "east and west (everywhere), not a thing"),
    ("重点", "r"): ("zhong4 dian3", "the main point, not to recount"),
    ("要", "r"): ("yao4", "not the bound form, to demand"),
    ("待", "r"): ("dai4", "about to, not to stay"),
    ("喷", "a"): ("pen4", "of a strong smell, not to spray"),
    ("地道", "a"): ("di4 dao5", "authentic, not a tunnel"),
}
# composed readings that are wrong, and why
WRONG = {
    "讲得": "得 after a verb is de5, not de2",
    "熏得": "得 after a verb is de5, not de2",
    "剌伤": "剌 may be a mistake for 刺 (刺伤 ci4 shang1)",
}

log = logging.getLogger("pinyin")


def one_reading(word: str, cedict: tuple) -> list[str]:
    """The readings CC-CEDICT has for the word, after the weak ones are put aside."""
    word2pinyins, word2standalone, _, _, word2tags, _ = cedict
    if word not in word2pinyins:
        return []
    return [p for p, _ in addpinyin.get_pinyin(word, word2pinyins, word2standalone, {}, word2tags)]


def compose(word: str, cedict: tuple) -> str | None:
    """A reading from the longest words CC-CEDICT has just one reading for, then characters."""
    char2pinyin = cedict[3]
    parts, i = [], 0
    while i < len(word):
        for j in range(len(word), i, -1):
            found = one_reading(word[i:j], cedict) if j - i > 1 else []
            if len(found) == 1:
                parts.append(found[0])
                i = j
                break
        else:
            if word[i] not in char2pinyin:
                return None
            parts.append(char2pinyin[word[i]][0][0])
            i += 1
    return " ".join(parts)


def reading(lemma: str, pos: str, cedict: tuple) -> tuple[str | None, str | None, str]:
    """The pinyin of an entry: (reading, notation, how it was found or why not)."""
    segments = lemma.split()
    if not all(HAN.fullmatch(s) for s in segments):
        return None, None, "not only Chinese characters"
    word = "".join(segments)
    found = one_reading(word, cedict)
    if len(found) == 1:
        return found[0], None, "entry for the word"
    if found:
        if (lemma, pos) not in CHOSEN:
            return None, None, "several readings: " + ", ".join(found)
        chosen, why = CHOSEN[(lemma, pos)]
        if chosen not in found:
            raise ValueError(f"{lemma}: {chosen} is not a reading of CC-CEDICT")
        return chosen, None, f"of its readings ({', '.join(found)}), the one for this sense: {why}"
    if word in WRONG:
        return None, None, "composed reading is wrong: " + WRONG[word]
    composed = [compose(s, cedict) for s in segments]
    if None in composed:
        return None, None, "a character is not in CC-CEDICT"
    return " ".join(composed), "composed", "readings of its words and characters"


def main() -> None:
    """Entry point."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("cedict", help="CC-CEDICT, gzipped")
    parser.add_argument("--held", type=Path, help="where to list the entries left without pinyin")
    parser.add_argument("--apply", action="store_true", help="add the records to the change log")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    cedict = addpinyin.load_cedict(args.cedict)
    records = list(changes.read(LOG))
    items, conflicts = changes.apply(list(lmf.read(BASE)), records)
    if conflicts:
        raise ValueError(f"{len(conflicts)} conflicts in the log: {conflicts[0]}")
    entries = [e for e in items if isinstance(e, Entry)]
    read = {(str(e.lemma), str(e.pos)) for e in entries if e.pronunciations}
    todo = sorted({(str(e.lemma), str(e.pos)) for e in entries if not e.pronunciations} - read)

    new, held = [], []
    for lemma, pos in todo:
        pinyin, notation, how = reading(lemma, pos, cedict)
        if pinyin is None:
            held.append((lemma, pos, how))
            continue
        chosen = how.startswith("of its readings")
        new.append(Change(
            id=f"{LOG.stem}-{len(records) + len(new) + 1}", action="set_pronunciation",
            lexicon="cow", lemma=lemma, pos=pos, new=pinyin, notation=notation,
            user="fcbond", date=DATE, base=LOG.stem,
            source=f"{CEDICT}: {how}" + (", chosen by Claude" if chosen else ""),
            reason="pinyin for an entry that had none"))
    _, conflicts = changes.apply(list(lmf.read(BASE)), records + new)
    if conflicts:
        raise ValueError(f"{len(conflicts)} conflicts: {conflicts[0]}")

    log.info("%d entries get pinyin (%d composed, %d chosen among readings); %d are left",
             len(new), sum(c.notation == "composed" for c in new),
             sum("chosen by Claude" in c.source for c in new), len(held))
    if args.held:
        with args.held.open("w", newline="", encoding="utf-8") as f:
            out = csv.writer(f, delimiter="\t", quoting=csv.QUOTE_NONE, quotechar=None,
                             escapechar="\\")
            out.writerow(["lemma", "pos", "why_no_pinyin"])
            out.writerows(held)
    if args.apply and new:
        with LOG.open("a", encoding="utf-8") as f:  # the log is only added to
            f.writelines(changes.dumps(c) + "\n" for c in new)
        log.info("Wrote %d records to %s", len(new), LOG)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Turn a correction issue into changes in the catalogue files.

Anyone on the internet can write an issue. So this script checks everything
first. If something is wrong, it changes no file and says why.

It understands two kinds of issue.

1. An issue sent by the "Correct" button of the site. It holds a JSON block:

       <!-- correction:begin -->
       ```json
       {"id": "V1091",
        "changes": [{"field": "relieur", "from": "old text", "to": "new text"}]}
       ```
       <!-- correction:end -->

2. An older issue, filled in by hand under headings such as "**Field:**" and
   "## Suggested correction".

The old text must appear exactly once in the field. This proves two things: the
reader saw the current text, and we change the right place.

The same text is stored in several files. All of them are corrected, so that a
new export does not bring the mistake back.

Settings come from the environment:
    ISSUE_FILE   file that holds the text of the issue
    ISSUE_NUM    number of the issue
    ISSUE_USER   GitHub name of its author
    PR_FILE      file to write the pull request description to
"""
from __future__ import annotations

import difflib
import json
import os
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

SITE = "https://catalogs.calfa.fr"

RECORDS = Path("records")
CATALOG = Path("catalog.json")
# Volumes 1-6 of Venice are exported from these two folders. The other
# collections do not have them.
SOURCE_JSON = Path("bibliographic_records_json")
SOURCE_TEXT = Path("bibliographic_records")

BLOCK = re.compile(r"<!--\s*correction:begin\s*-->(.*?)<!--\s*correction:end\s*-->", re.S)
# A JSON text never holds a real line break, so ``` at the start of a line can
# only be the end of the block.
FENCE = re.compile(r"^```(?:json)?[ \t]*\n(.*?)^```", re.M | re.S)

# Same rule as the site. No "/" and no ".", so an id cannot point to another file.
RECORD_ID = re.compile(r"[JWV][0-9A-Za-zԱ-Ֆա-և-]{1,40}")

MAX_CHANGES = 100

# The number is also the name of the file and the address of the page.
LOCKED_FIELDS = {"numero"}

# The title and the dates are stored again outside "fields":
# field -> (group in the record, name in the group, name in catalog.json)
COPIES = {
    "titre": (None, "title", "title"),
    "date_debut": ("date", "from", "date_from"),
    "date_fin": ("date", "to", "date_to"),
    "details_date": ("date", "display", "date_display"),
}

# Names shown on the site. Older issues use them in place of the field's key.
LABELS = {
    "titre": "Title",
    "date_debut": "Date from",
    "date_fin": "Date to",
    "reference": "Reference",
    "genre_id": "Genre",
    "nb_pages": "Pages",
    "dimensions": "Dimensions",
    "mise_en_page": "Layout",
    "details_ecriture": "Script",
    "types_cahiers": "Quires",
    "matiere_principale_id": "Primary material",
    "details_matiere": "Material details",
    "nb_lignes": "Lines",
    "reliure": "Binding",
    "etat_conservation": "Condition",
    "encre": "Ink",
    "page_garde_parchemin": "Parchment flyleaf",
    "pages_blanches": "Blank pages",
    "details_date": "Date details",
    "lieu_copie": "Place of copying",
    "copiste": "Scribe",
    "auteur": "Author",
    "traducteur": "Translator",
    "correcteur": "Corrector",
    "possesseur": "Owner",
    "commanditaire": "Commissioner",
    "relieur": "Binder",
    "enlumineur": "Illuminator",
    "lettrines": "Decorated initials",
    "initiales": "Initials",
    "enluminures_marginales": "Marginal illumination",
    "images": "Illustrations",
    "table_canons_1": "Canon tables I",
    "table_canons_2": "Canon tables II",
    "decorations": "Decoration",
    "contenu": "Contents",
    "titres_texte": "Text titles",
    "colophon": "Colophon",
    "informations_diverses": "Additional information",
    "champ_libre": "Additional notes",
}
KEYS = {label: key for key, label in LABELS.items()}

# Sample sentence that the older form puts under "Suggested correction".
PLACEHOLDER = "Please provide the corrected text or value."

# How much of a change the pull request description shows.
CONTEXT_WORDS = 6
MAX_EXCERPTS = 30
MAX_EXCERPT_LENGTH = 600


class Refused(Exception):
    """The correction cannot be applied. The text is shown to its author."""


@dataclass
class Change:
    field: str
    old: str
    new: str
    # True when "old" is the whole field, False when it is a passage of it.
    whole: bool = False


@dataclass
class Result:
    record: dict
    before: dict
    after: dict
    touched: list[str]
    files: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


# ---------------------------------------------------------------- read the issue

def read_issue(body: str) -> tuple[str, list[Change]]:
    body = body.replace("\r\n", "\n")
    return read_block(body) if BLOCK.search(body) else read_headings(body)


def read_block(body: str) -> tuple[str, list[Change]]:
    inner = BLOCK.search(body).group(1)
    fence = FENCE.search(inner)
    try:
        data = json.loads((fence.group(1) if fence else inner).strip())
    except (ValueError, RecursionError):
        raise Refused("The correction block cannot be read: it is not valid JSON. "
                      "Send the correction again from the site.")

    changes = data.get("changes") if isinstance(data, dict) else None
    if not isinstance(changes, list) or not 1 <= len(changes) <= MAX_CHANGES:
        raise Refused(f"The correction block holds no correction, or more than {MAX_CHANGES}. "
                      "Send the correction again from the site.")

    found = []
    for change in changes:
        values = [change.get(k) for k in ("field", "from", "to")] if isinstance(change, dict) else [None]
        if not all(isinstance(v, str) for v in values):
            raise Refused("Each correction needs three texts: `field`, `from` and `to`.")
        found.append(Change(*values))
    return check_id(data.get("id")), found


def read_headings(body: str) -> tuple[str, list[Change]]:
    record = re.search(r"^\*\*Record:\*\*[ \t]*(\S+)[ \t]*$", body, re.M)
    label = re.search(r"^\*\*Field:\*\*[ \t]*(.+?)[ \t]*$", body, re.M)
    old = re.search(r"^\*\*Current extracted value:\*\*[ \t]*\n(.*?)"
                    r"^## (?:Source catalogue image|Suggested correction)[ \t]*$", body, re.M | re.S)
    new = re.search(r"^## Suggested correction[ \t]*\n(.*?)"
                    r"(?=^## (?:Explanation|Record URL)[ \t]*$|\Z)", body, re.M | re.S)
    if not (record and label and old and new):
        raise Refused("The record, the field, the current text or the corrected text is missing.")

    record_id = check_id(record.group(1))
    old_text, new_text = old.group(1).strip(), new.group(1).strip()
    if "_Value truncated (" in old_text:
        raise Refused("This field is too long for this form. Use the **Correct** button "
                      f"next to the field: {page(record_id)}")
    if not new_text or PLACEHOLDER in new_text:
        raise Refused("The corrected text is missing. Edit this issue and put the corrected text, "
                      "and nothing else, under \"Suggested correction\".")
    return record_id, [Change(KEYS.get(label.group(1), label.group(1)), old_text, new_text, whole=True)]


def check_id(value: object) -> str:
    if not isinstance(value, str) or not RECORD_ID.fullmatch(value):
        raise Refused("This issue does not give a valid record number.")
    return value


# ------------------------------------------------------------- check and apply it

def corrected(fields: dict, change: Change) -> str:
    """The new text of the field. Refuses whenever there is a doubt."""
    if change.field in LOCKED_FIELDS:
        raise Refused("The catalogue number cannot be corrected this way, "
                      "because it is also the address of the record.")
    if change.field not in fields:
        raise Refused("This record has no such field.")

    name = LABELS.get(change.field, change.field)
    value = fields[change.field]
    if not isinstance(value, str) or not value:
        raise Refused(f"**{name}** holds no text in this record, so there is nothing to correct.")
    if not change.old:
        raise Refused(f"The old text of **{name}** is missing.")
    if change.old == change.new:
        raise Refused(f"The old text and the new text of **{name}** are the same.")

    hidden = sorted({f"U+{ord(c):04X}" for c in change.new if c not in change.old and c != "\n"
                     and unicodedata.category(c).startswith("C")})
    if hidden:
        raise Refused(f"The new text of **{name}** holds invisible characters ({', '.join(hidden[:5])}). "
                      "They often come from copy and paste. Remove them, then edit this issue.")

    already = Refused(f"**{name}** already holds the new text. "
                      "Someone else may have sent the same correction first.")
    if change.whole:
        if value.strip() == change.new.strip():
            raise already
        if value.strip() != change.old.strip():
            raise Refused(f"The text of **{name}** has changed since this report. "
                          "Open the record on the site and send the correction again.")
        return change.new

    first = value.find(change.old)
    # When the correction only adds text, the old text is still there after the
    # first time. Without this test, the same text would be added twice.
    if change.new and change.new in value and (first < 0 or change.old in change.new):
        raise already
    if first < 0:
        raise Refused(f"The old text is no longer in **{name}**. The record may have changed since "
                      "this report. Open the record on the site and send the correction again.")
    if value.find(change.old, first + 1) >= 0:
        raise Refused(f"The old text appears several times in **{name}**, so the place to correct "
                      "is not clear. Send the correction again from the site.")
    return value[:first] + change.new + value[first + len(change.old):]


def apply(record_id: str, changes: list[Change]) -> Result:
    path = RECORDS / f"{record_id}.json"
    record = read_json(path) if path.is_file() else {}
    if record.get("id") != record_id:
        raise Refused(f"There is no record `{record_id}` in this catalogue.")

    before, after = dict(record["fields"]), dict(record["fields"])
    for change in changes:
        after[change.field] = corrected(after, change)
    touched = [f for f in after if after[f] != before[f]]
    if not touched:
        raise Refused("The corrections cancel each other out, so nothing would change.")

    # Every check has passed. Files are written only from here on.
    result = Result(record, before, after, touched)
    record["fields"] = after
    write_catalog(result)
    write_json(path, record)
    result.files.insert(0, str(path))
    write_sources(result)
    return result


def write_catalog(result: Result) -> None:
    """Update the copies of the title and of the dates."""
    record, catalog = result.record, read_json(CATALOG)
    entry = next((e for e in catalog["records"] if e["id"] == record["id"]), {})
    listed = False
    for name, (group, key, column) in COPIES.items():
        if name not in result.touched:
            continue
        old, new = result.before[name], result.after[name]
        holder = record[group] if group else record
        if holder.get(key) == old:
            holder[key] = new
        if entry.get(column) == old:
            entry[column] = new
            listed = True
    if listed:
        write_json(CATALOG, catalog)
        result.files.append(str(CATALOG))


def write_sources(result: Result) -> None:
    """Correct the files that the record was exported from, if they are here."""
    name = Path(str((result.record.get("provenance") or {}).get("source_file") or "none")).name
    source, text = SOURCE_JSON / name, SOURCE_TEXT / f"{Path(name).stem}.txt"

    if source.is_file():
        data = read_json(source)
        same = [f for f in result.touched if data.get(f) == result.before[f]]
        if same:
            data.update({f: result.after[f] for f in same})
            write_json(source, data)
            result.files.append(str(source))
        if len(same) < len(result.touched):
            result.notes.append(f"`{source}` holds a different text, so it was left as it is, "
                                "fully or in part. Correct it by hand.")
    else:
        result.notes.append("The file that this record was made from is not in this repository. "
                            "A new export from it would bring the mistake back.")

    if text.is_file():
        with open(text, encoding="utf-8", newline="") as fh:
            raw = original = fh.read()
        missed = []
        for f in result.touched:
            if raw.count(result.before[f]) == 1:
                raw = raw.replace(result.before[f], result.after[f])
            else:
                missed.append(LABELS.get(f, f))
        if raw != original:
            with open(text, "w", encoding="utf-8", newline="") as fh:
                fh.write(raw)
            result.files.append(str(text))
        if missed:
            result.notes.append(f"In `{text}`, the old text of {', '.join(missed)} does not appear "
                                "exactly once, so it was left as it is. Correct it by hand.")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    # Keep the file's own ending, so that the diff shows only the correction.
    ending = "\n" if path.read_text(encoding="utf-8").endswith("\n") else ""
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + ending, encoding="utf-8")


# ------------------------------------------------------ describe the pull request

def page(record_id: str) -> str:
    return f"{SITE}/#/manuscript/{record_id}"


def excerpts(old: str, new: str) -> list[tuple[str, str]]:
    """The places that differ, with a few words around each."""
    a, b = re.findall(r"\S+\s*|\s+", old), re.findall(r"\S+\s*|\s+", new)

    # Skip what is identical at both ends: some fields hold 30,000 words.
    head = tail = 0
    shortest = min(len(a), len(b))
    while head < shortest and a[head] == b[head]:
        head += 1
    while tail < shortest - head and a[-1 - tail] == b[-1 - tail]:
        tail += 1
    start, stop = max(0, head - CONTEXT_WORDS), max(0, tail - CONTEXT_WORDS)
    a_part, b_part = a[start:len(a) - stop], b[start:len(b) - stop]

    def show(words: list[str], first: int, last: int) -> str:
        text = "".join(words[first:last]).strip("\n").replace("\n", " ⏎ ")
        if len(text) > MAX_EXCERPT_LENGTH:
            text = text[:MAX_EXCERPT_LENGTH] + " […]"
        return ("… " if start or first else "") + text + (" …" if stop or last < len(words) else "")

    matcher = difflib.SequenceMatcher(None, a_part, b_part, autojunk=False)
    return [(show(a_part, group[0][1], group[-1][2]), show(b_part, group[0][3], group[-1][4]))
            for group in matcher.get_grouped_opcodes(CONTEXT_WORDS)]


def describe(result: Result, issue: str, user: str) -> str:
    record = result.record
    lines = [
        f"**Record:** [{record['id']}]({page(record['id'])}), {record['source']}, "
        f"catalogue number {record['number']}",
        f"**Sent by:** @{user} in #{issue}",
        "",
    ]
    shown = total = 0
    for name in result.touched:
        old, new = result.before[name], result.after[name]
        lines += [f"### {LABELS.get(name, name)} (`{name}`)", ""]
        if len(new) < len(old) / 2:
            lines += ["> [!WARNING]",
                      "> The new text is less than half as long as the old one. Check that nothing was lost.",
                      ""]
        places = excerpts(old, new)
        total += len(places)
        places = places[:MAX_EXCERPTS - shown]
        shown += len(places)
        # Each line starts with - or +, so the text cannot close the code block.
        for was, now in places:
            lines += ["```diff", f"- {was}", f"+ {now}", "```", ""]
    if total > shown:
        lines += [f"{total - shown} more places are in the \"Files changed\" tab.", ""]

    lines += ["### Files corrected", "", *(f"- `{f}`" for f in result.files), ""]
    lines += [f"> {note}\n" for note in result.notes]
    lines += [
        "### What to do",
        "",
        "Compare with the printed catalogue.",
        "- **Correct?** Merge. The site shows the new text about five minutes later.",
        "- **Wrong?** Close without merging. Nothing changes.",
        "",
        f"Closes #{issue}",
    ]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------- run

def out(**values: str) -> None:
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as fh:
        for key, value in values.items():
            fh.write(f"{key}={' '.join(str(value).split())}\n")


def main() -> int:
    body = Path(os.environ["ISSUE_FILE"]).read_text(encoding="utf-8")
    issue, user = os.environ["ISSUE_NUM"], os.environ["ISSUE_USER"]
    try:
        result = apply(*read_issue(body))
    except Refused as reason:
        # A refusal is a normal outcome, not a broken workflow.
        out(changed="false", message=f":x: **Not applied.** {reason}")
        return 0
    Path(os.environ["PR_FILE"]).write_text(describe(result, issue, user), encoding="utf-8")
    out(changed="true", title=f"correction: {result.record['id']} ({', '.join(result.touched)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

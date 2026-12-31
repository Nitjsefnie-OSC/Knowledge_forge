"""Read an Anki ``.apkg`` deck into plain study text, so a deck can be a source like any other file.

An .apkg is a zip holding a SQLite collection. We read only the notes table, strip HTML, and write
each card as ``Q: ... / A: ...``. Nothing is executed and the zip is size-checked before it is read.
Decks saved in Anki's newest compressed format (``collection.anki21b``) are rejected with a hint to
export again with "Support older Anki versions" ticked.
"""
from __future__ import annotations

import html
import io
import os
import re
import sqlite3
import tempfile
import zipfile

from knowledge_forge.errors import ValidationError

MAX_UNCOMPRESSED = 100 * 1024 * 1024
MAX_NOTES = 5000
_TAG = re.compile(r"<[^>]+>")
_BREAK = re.compile(r"<\s*(br|/div|/p)\s*/?>", re.I)
_SOUND = re.compile(r"\[sound:[^\]]*\]")


def clean_field(value: str) -> str:
    text = _SOUND.sub("", _BREAK.sub("\n", value or ""))
    text = html.unescape(_TAG.sub("", text))
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", text)).strip()


def apkg_to_text(data: bytes) -> str:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile:
        raise ValidationError("That file is not a valid Anki deck (.apkg).") from None
    with zf:
        if sum(i.file_size for i in zf.infolist()) > MAX_UNCOMPRESSED:
            raise ValidationError("That deck is too large to import.")
        names = set(zf.namelist())
        member = next((n for n in ("collection.anki21", "collection.anki2") if n in names), None)
        if not member:
            if "collection.anki21b" in names:
                raise ValidationError("This deck uses Anki's newest format. Export it again with "
                                      "'Support older Anki versions' ticked.")
            raise ValidationError("No collection found inside that .apkg.")
        raw = zf.read(member)
    fd, tmp = tempfile.mkstemp(suffix=".anki2")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
        con = sqlite3.connect(f"file:{tmp}?mode=ro", uri=True)
        try:
            rows = con.execute("SELECT flds FROM notes ORDER BY id LIMIT ?", (MAX_NOTES,)).fetchall()
        except sqlite3.DatabaseError:
            raise ValidationError("Could not read the notes in that deck.") from None
        finally:
            con.close()
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    cards = []
    for (flds,) in rows:
        parts = [clean_field(p) for p in (flds or "").split("\x1f")]
        parts = [p for p in parts if p]
        if len(parts) >= 2:
            cards.append(f"Q: {parts[0]}\nA: {' / '.join(parts[1:])}")
        elif parts:
            cards.append(parts[0])
    return "\n\n".join(cards)

import io
import os
import sqlite3
import tempfile
import zipfile

import pytest

from knowledge_forge import anki_import
from knowledge_forge.errors import ValidationError
from knowledge_forge.ingestion import sniff_file_type


def make_apkg(notes, member="collection.anki2"):
    fd, tmp = tempfile.mkstemp()
    os.close(fd)
    con = sqlite3.connect(tmp)
    con.execute("CREATE TABLE notes (id integer primary key, flds text)")
    for i, f in enumerate(notes):
        con.execute("INSERT INTO notes VALUES (?, ?)", (i, f))
    con.commit()
    con.close()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.write(tmp, member)
    os.remove(tmp)
    return buf.getvalue()


def test_apkg_becomes_question_answer_text():
    data = make_apkg(["What is <b>ATP</b>?\x1fEnergy&nbsp;currency<br>of the cell [sound:a.mp3]", "lone\x1f"])
    text = anki_import.apkg_to_text(data)
    assert "Q: What is ATP?" in text and "A: Energy" in text and "[sound" not in text and "<" not in text
    assert "lone" in text


def test_new_format_and_garbage_are_rejected_kindly():
    with pytest.raises(ValidationError, match="older Anki"):
        anki_import.apkg_to_text(make_apkg(["a\x1fb"], member="collection.anki21b"))
    with pytest.raises(ValidationError):
        anki_import.apkg_to_text(b"not a zip")


def test_apkg_is_detected_by_name_and_magic():
    data = make_apkg(["a\x1fb"])
    assert sniff_file_type("deck.apkg", "", data[:64])[0] == "anki"
    assert sniff_file_type("deck.apkg", "", b"MZ\x90\x00") is None

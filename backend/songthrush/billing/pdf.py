"""A one-column PDF in the standard Helvetica font, with Czech letters.

No font file is embedded: every reader has Helvetica. The letters beyond ASCII get their
own codes through the font's encoding, and a ToUnicode table keeps the text searchable.
"""

import unicodedata

# Letter: the name of its glyph.
EXTRA = {
    "á": "aacute", "č": "ccaron", "ď": "dcaron", "é": "eacute", "ě": "ecaron",
    "í": "iacute", "ň": "ncaron", "ó": "oacute", "ř": "rcaron", "š": "scaron",
    "ť": "tcaron", "ú": "uacute", "ů": "uring", "ý": "yacute", "ž": "zcaron",
    "Á": "Aacute", "Č": "Ccaron", "Ď": "Dcaron", "É": "Eacute", "Ě": "Ecaron",
    "Í": "Iacute", "Ň": "Ncaron", "Ó": "Oacute", "Ř": "Rcaron", "Š": "Scaron",
    "Ť": "Tcaron", "Ú": "Uacute", "Ů": "Uring", "Ý": "Yacute", "Ž": "Zcaron",
    "ä": "adieresis", "ö": "odieresis", "ü": "udieresis", "Ä": "Adieresis",
    "Ö": "Odieresis", "Ü": "Udieresis", "ô": "ocircumflex", "ľ": "lcaron",
    "Ľ": "Lcaron", "ĺ": "lacute", "ŕ": "racute", "ł": "lslash", "Ł": "Lslash",
    "ą": "aogonek", "ę": "eogonek", "ć": "cacute", "ń": "nacute", "ś": "sacute",
    "ź": "zacute", "ż": "zdotaccent", "ß": "germandbls", "–": "endash", "·": "periodcentered",
}  # fmt: skip

CODES = {chr(n): n for n in range(32, 127)} | {c: 128 + i for i, c in enumerate(EXTRA)}
WIDE = 80  # characters in a line
LINES = 48  # on a page


def _plain(text: str) -> str:
    """Letters that the font has; others lose their accents or become "?"."""
    out = []
    for char in unicodedata.normalize("NFC", text):
        if char not in CODES:
            base = unicodedata.normalize("NFKD", char)[0]
            char = base if base in CODES else "?"
        out.append(char)
    return "".join(out)


def _hex(text: str) -> str:
    return bytes(CODES[c] for c in _plain(text)).hex().upper()


def _wrap(text: str) -> list[str]:
    lines = [""]
    for word in text.split():
        joined = f"{lines[-1]} {word}".strip()
        if len(joined) <= WIDE:
            lines[-1] = joined
        else:
            lines.append(word[:WIDE])
    return lines


def _to_unicode() -> str:
    rows = [f"<{code:02X}> <{ord(char):04X}>" for char, code in CODES.items()]
    blocks = "".join(
        f"{len(rows[i : i + 100])} beginbfchar\n" + "\n".join(rows[i : i + 100]) + "\nendbfchar\n"
        for i in range(0, len(rows), 100)
    )
    return (
        "/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n"
        "/CMapName /Songthrush def /CMapType 2 def\n"
        "1 begincodespacerange <00> <FF> endcodespacerange\n"
        f"{blocks}endcmap CMapName currentdict /CMap defineresource pop end end"
    )


def _stream(content: str) -> str:
    return f"<< /Length {len(content)} >>\nstream\n{content}\nendstream"


def document(title: str, rows: list[tuple[str, str]]) -> bytes:
    """A title, then rows of (text, amount); an empty row leaves a space."""
    lines = []
    for text, amount in rows:
        wrapped = _wrap(text)
        lines += [(part, "") for part in wrapped[:-1]] + [(wrapped[-1], amount)]
    pages = [lines[i : i + LINES] for i in range(0, len(lines), LINES)] or [[]]

    names = " ".join(f"/{name}" for name in EXTRA.values())
    objects = [
        "<< /Type /Catalog /Pages 2 0 R >>",
        "",  # the page tree, once the pages are known
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /ToUnicode 4 0 R "
        f"/Encoding << /Type /Encoding /BaseEncoding /WinAnsiEncoding "
        f"/Differences [128 {names}] >> >>",
        _stream(_to_unicode()),
    ]
    kids = []
    for number, page in enumerate(pages):
        parts = []
        if number == 0:
            parts.append(f"BT /F 18 Tf 50 790 Td <{_hex(title)}> Tj ET")
        for index, (text, amount) in enumerate(page):
            y = 750 - index * 15
            for x, value in ((50, text), (480, amount)):
                if value:
                    parts.append(f"BT /F 10 Tf {x} {y} Td <{_hex(value)}> Tj ET")
        page_id = len(objects) + 1
        kids.append(f"{page_id} 0 R")
        objects.append(
            "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            f"/Resources << /Font << /F 3 0 R >> >> /Contents {page_id + 1} 0 R >>"
        )
        objects.append(_stream("\n".join(parts)))
    objects[1] = f"<< /Type /Pages /Kids [{' '.join(kids)}] /Count {len(kids)} >>"

    out = bytearray(b"%PDF-1.7\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n{body}\nendobj\n".encode("ascii")
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    out += "".join(f"{offset:010d} 00000 n \n" for offset in offsets).encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n"
    ).encode()
    return bytes(out)

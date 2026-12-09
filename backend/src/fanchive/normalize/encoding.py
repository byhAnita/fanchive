"""Decoding page bytes with the charset the page declares (DESIGN 6)."""

from __future__ import annotations

import re

_HEADER_CHARSET = re.compile(r"charset\s*=\s*[\"']?([\w-]+)", re.I)
_META_CHARSET = re.compile(rb"<meta[^>]+charset\s*=\s*[\"']?([\w-]+)", re.I)
_META_WINDOW = 4096  # the charset meta must sit near the top of the page

# Pages that declare gb2312 or gbk often contain characters only gb18030 has;
# gb18030 is a superset of both, so decoding with it never loses text.
_SUPERSET = {"gb2312": "gb18030", "gbk": "gb18030"}


def declared_charset(body: bytes, content_type: str | None) -> str:
    """The charset from the Content-Type header, else from <meta>. Raises if neither."""
    if content_type and (m := _HEADER_CHARSET.search(content_type)):
        found = m.group(1)
    elif m_meta := _META_CHARSET.search(body[:_META_WINDOW]):
        found = m_meta.group(1).decode("ascii")
    else:
        raise ValueError("no charset in the Content-Type header or a <meta> tag")
    found = found.lower()
    return _SUPERSET.get(found, found)


def decode_html(body: bytes, content_type: str | None) -> str:
    """Decode strictly: a byte the declared charset cannot read is an error, not a '?'."""
    return body.decode(declared_charset(body, content_type))

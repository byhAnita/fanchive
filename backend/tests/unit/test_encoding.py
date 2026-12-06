from __future__ import annotations

import pytest

from fanchive.normalize.encoding import decode_html

LI_NA = "\u5389\u5a1c"  # Li Na
ZHU_RONGJI = "\u6731\u9555\u57fa"  # the middle character is in GBK but not in GB2312
UTF8_META = f'<html><head><meta charset="utf-8"><title>{LI_NA}</title>'.encode()


def test_header_without_charset_falls_back_to_meta():
    # Sina blog post pages: "text/html" header, charset only in <meta> (probed 2026-12-06).
    assert LI_NA in decode_html(UTF8_META, "text/html")


def test_header_charset_wins_over_meta():
    body = f'<meta charset="utf-8"><p>{LI_NA}</p>'.encode("gb18030")
    assert LI_NA in decode_html(body, "text/html; charset=GB18030")


def test_no_declared_charset_is_an_error():
    with pytest.raises(ValueError, match="no charset"):
        decode_html(f"<p>{LI_NA}</p>".encode(), "text/html")


def test_gb2312_page_with_a_gbk_only_character_decodes():
    # Pages labelled gb2312 contain GBK-only characters; decode them as gb18030.
    meta = '<meta http-equiv="Content-Type" content="text/html; charset=gb2312">'
    body = f"{meta}<p>{ZHU_RONGJI}</p>"
    assert ZHU_RONGJI in decode_html(body.encode("gbk"), None)

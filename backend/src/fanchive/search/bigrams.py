"""Keyword ranking for a whole sentence (DESIGN 10.1, "3-3 live smoke run").

Chinese has no spaces, so a claim split on whitespace is one term that matches
nothing. Instead the normalized claim is cut into pieces: overlapping two-character
pieces of each CJK run (a one-character run is its own piece) and each run of Latin
letters or digits whole. A post scores the sum of ln(N / df) over the pieces it
contains, where df is how many posts contain the piece: a piece in every post
("the idol's name") adds nothing, a rare one adds a lot.
"""

from __future__ import annotations

import re

from sqlalchemy import Connection, bindparam, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.types import Text

from fanchive.db.tables import DocumentRow
from fanchive.normalize.text import normalize
from fanchive.search.hybrid import LIST_SIZE, Ranked

_RUNS = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff]+|[a-z0-9]+")
_LATIN = re.compile(r"[a-z0-9]")

# One statement: the pieces each post contains, df per piece, then the IDF sum.
# A piece no post contains never reaches `hits`, so ln(N / df) never sees df = 0.
_SCORE = f"""
WITH q AS (SELECT DISTINCT unnest(:pieces) AS piece),
hits AS (
    SELECT d.id, d.published_at, q.piece
    FROM {DocumentRow.__tablename__} AS d JOIN q
      ON strpos(d.text_norm, q.piece) > 0 OR strpos(coalesce(d.title_norm, ''), q.piece) > 0
),
df AS (SELECT piece, count(*) AS n FROM hits GROUP BY piece),
total AS (SELECT count(*)::float8 AS n FROM {DocumentRow.__tablename__})
SELECT h.id, h.published_at, sum(ln(total.n / df.n)) AS score
FROM hits AS h JOIN df USING (piece) CROSS JOIN total
GROUP BY h.id, h.published_at
HAVING sum(ln(total.n / df.n)) > 0
ORDER BY score DESC, h.published_at, h.id
LIMIT :limit
"""


def pieces(sentence: str) -> list[str]:
    """The normalized sentence's pieces, deduplicated, in first-seen order."""
    out: dict[str, None] = {}
    for run in _RUNS.findall(normalize(sentence)):
        if _LATIN.match(run) or len(run) == 1:
            out[run] = None
        else:
            for i in range(len(run) - 1):
                out[run[i : i + 2]] = None
    return list(out)


def bigram_list(conn: Connection, sentence: str, limit: int = LIST_SIZE) -> Ranked:
    """Posts by IDF-weighted piece overlap, best first, ties oldest. No filters."""
    found = pieces(sentence)
    if not found:
        return []
    stmt = text(_SCORE).bindparams(bindparam("pieces", type_=ARRAY(Text)))
    rows = conn.execute(stmt, {"pieces": found, "limit": limit})
    return [(row.id, row.published_at) for row in rows]

"""Match text whatever its accents: "konate" finds Konaté, "odeg" Ødegaard."""
import unicodedata

from sqlalchemy import Text
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.sql.functions import GenericFunction

_SPECIAL = {"ø": "o", "đ": "d", "ı": "i", "ł": "l"}


def fold(text: str) -> str:
    """Lower case, without accents."""
    text = "".join(_SPECIAL.get(c, c) for c in text.lower())
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


# For Postgres's translate(): each accented letter and its plain one, same length.
_ACCENTED = "áàâäãåāăąçćčďéèêëēėęěíìîïīįñńňóòôöõōőřśšşșťțúùûüūůűųýÿžźżøđıł"
_PLAIN = "".join(fold(c) for c in _ACCENTED)
assert len(_ACCENTED) == len(_PLAIN)


class folded(GenericFunction):
    """A column folded in the database. SQLite, in tests, only lower-cases."""
    type = Text()
    inherit_cache = True
    name = "folded"


@compiles(folded)
def _lower(element, compiler, **kw):
    return f"lower({compiler.process(element.clauses, **kw)})"


@compiles(folded, "postgresql")
def _translate(element, compiler, **kw):
    return f"translate(lower({compiler.process(element.clauses, **kw)}), '{_ACCENTED}', '{_PLAIN}')"

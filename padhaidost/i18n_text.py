"""All interface text: key -> (English, Hindi, Urdu). Split into four files only to keep each readable."""

from ._t1 import T1
from ._t2 import T2
from ._t3 import T3
from ._t4 import T4

T: dict[str, tuple[str, str, str]] = {}
for _part in (T1, T2, T3, T4):
    T.update(_part)

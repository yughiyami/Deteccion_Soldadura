"""Test package marker — NOT optional, and not cosmetic.

`ultralytics` (a first-line runtime dependency) ships its OWN top-level
``tests`` package inside site-packages. Without these ``__init__.py`` files our
``tests`` tree is only an implicit NAMESPACE package, and Python resolves a
regular package anywhere on ``sys.path`` ahead of a namespace portion — so
``from tests.unit.fixtures import contaminant`` resolves into Ultralytics' test
suite and fails with ``No module named 'tests.unit'``.

Added in Slice 3b, which is the slice that first installs `ultralytics` in the
inference environment. The same shadowing applies inside the Linux `api`
container, where `requirements.txt` installs `ultralytics` unconditionally.
"""

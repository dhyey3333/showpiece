"""The README is also the PyPI page, where relative links break: every image and link to a file of this repository
uses its GitHub address, and that file exists here."""
import re

from conftest import ROOT

REPO = "dhyey3333/showpiece"
RAW = f"https://raw.githubusercontent.com/{REPO}/main/"
BLOB = f"https://github.com/{REPO}/blob/main/"


def links():
    return re.findall(r"\]\(([^)\s]+)\)", (ROOT / "README.md").read_text(encoding="utf-8"))


def test_the_readme_has_no_relative_links():
    relative = [u for u in links() if not u.startswith(("https://", "#"))]
    assert not relative, relative


def test_every_repository_link_names_a_file_that_exists():
    files = [u.removeprefix(RAW).removeprefix(BLOB) for u in links() if u.startswith((RAW, BLOB))]
    assert len(files) >= 5
    missing = [f for f in files if not (ROOT / f).is_file()]
    assert not missing, missing

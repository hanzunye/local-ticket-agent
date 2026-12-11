"""M5: Datenschutz-Dokument vorhanden, im README verlinkt, STACKIT-Aussagen mit offiziellen Quellen."""
import re

from agent import config

DOC = config.ROOT / "docs" / "DATENSCHUTZ.md"


def test_doc_exists_and_is_linked_in_readme():
    assert DOC.exists()
    assert "(docs/DATENSCHUTZ.md)" in (config.ROOT / "README.md").read_text(encoding="utf-8")


def test_every_cited_source_is_listed_with_link():
    text = DOC.read_text(encoding="utf-8")
    body, _, quellen = text.partition("## Quellen")
    zitiert = set(re.findall(r"\b([SOG]\d?)\b(?=[,\]])", body))
    gelistet = dict(re.findall(r"\*\*\[([SOG]\d?)\]\*\*[^<]*<(https://[^>]+)>", quellen))
    assert zitiert and zitiert <= set(gelistet), zitiert - set(gelistet)
    # STACKIT-Quellen nur von STACKIT selbst
    assert all(re.match(r"https://(stackit\.com|docs\.stackit\.cloud)/", u) for k, u in gelistet.items() if k.startswith("S"))


def test_doc_names_test_files_that_exist():
    for name in set(re.findall(r"`(test_\w+\.py)`", DOC.read_text(encoding="utf-8"))):
        assert (config.ROOT / "tests" / name).exists(), name

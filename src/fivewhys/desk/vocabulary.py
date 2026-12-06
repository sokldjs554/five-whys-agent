"""Build a bilingual search vocabulary uniformly from the bundled past reports."""

from collections import Counter
from functools import lru_cache
from importlib.resources import files
import re


# Preserve technical phrases such as “SSL handshake”, a camel-case class or a path.
TECH_PHRASE = re.compile(r"[A-Za-z][A-Za-z0-9_/-]*(?: [A-Za-z][A-Za-z0-9_/-]*)*")


@lru_cache(maxsize=1)
def _reports() -> dict[str, str]:
    folder = files("fivewhys").joinpath("data", "postmortems")
    reports = {}
    for path in sorted(folder.iterdir(), key=lambda p: p.name):
        if path.name.endswith(".md"):
            body = path.read_text(encoding="utf-8")
            title = body.splitlines()[0].removeprefix("# 장애 보고서: ")
            reports[re.sub(r"\s*\(\d{4}-\d{2}-\d{2}\)\s*$", "", title)] = body
    return reports


@lru_cache(maxsize=1)
def report_vocabulary() -> dict[str, list[str]]:
    by_title = {}
    for title, text in _reports().items():
        summary = re.search(r"^## 요약\s*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
        if summary:
            by_title[title] = list(dict.fromkeys(TECH_PHRASE.findall(summary[1])))
    counts = Counter(term for terms in by_title.values() for term in terms)
    # Purely shared abbreviations are poor selectors. Each remaining entry has
    # identical extraction rules, independent of the current incident or question.
    return {
        title: [term for term in terms if counts[term] == 1]
        for title, terms in by_title.items()
    }


def _features(text: str) -> set[str]:
    words = set(re.findall(r"[a-z0-9]+|[가-힣]+", text.lower()))
    # Hangul particles often attach to a noun; English technical identifiers can
    # be compared as full tokens without matching unrelated service suffixes.
    return {w for w in words if len(w) >= 2} | {
        word[i : i + 2]
        for word in words
        if re.fullmatch(r"[가-힣]+", word)
        for i in range(len(word) - 1)
    }


@lru_cache(maxsize=1)
def _document_frequencies() -> Counter:
    folder = files("fivewhys").joinpath("data", "postmortems")
    counts = Counter()
    for path in folder.iterdir():
        if path.name.endswith(".md"):
            counts.update(_features(path.read_text(encoding="utf-8")))
    return counts


def relevant_vocabulary(question: str) -> dict[str, list[str]]:
    """Rank title/summary terms by overlap, discounting corpus-wide common words."""
    glossary = report_vocabulary()
    query = _features(question)
    counts = _document_frequencies()
    scores = {}
    for title, terms in glossary.items():
        overlap = query & _features(title + " " + " ".join(terms))
        scores[title] = sum(1 / counts[term] for term in sorted(overlap))
    peak = max(scores.values(), default=0)
    if not peak:
        return {}
    ranked = sorted(scores, key=scores.get, reverse=True)
    return {
        title: glossary[title] for title in ranked[:2] if scores[title] >= peak * 0.65
    }

# Keep identifiers intact. A common suffix like "service" is a poor substitute
# for an exact component, HTTP code, SQL column or path.
_IDENTIFIER = re.compile(r"(?<![a-z0-9])[a-z0-9]+(?:[-_/][a-z0-9]+)+|\b[45]\d{2}\b", re.I)


@lru_cache(maxsize=1)
def _body_index():
    return {
        title: _features(body) | set(_IDENTIFIER.findall(body.lower()))
        for title, body in _reports().items()
    }


def grounded_vocabulary(question: str) -> dict[str, list[str]]:
    """Use full report text to disambiguate the terms offered to Qwen."""
    glossary = report_vocabulary()
    bodies = _body_index()
    identifiers = set(_IDENTIFIER.findall(question.lower()))
    if not any(identifiers & tokens for tokens in bodies.values()):
        return relevant_vocabulary(question)
    query = _features(question) | identifiers
    scores = Counter()
    for token in sorted(query):
        matches = [title for title, terms in bodies.items() if token in terms]
        for title in matches:
            weight = 4 if token in identifiers else 1
            scores[title] += weight / len(matches)
    if not scores:
        return relevant_vocabulary(question)
    best = max(scores.values())
    return {title: glossary[title] for title, value in scores.most_common(2)
            if value >= best * 0.85}

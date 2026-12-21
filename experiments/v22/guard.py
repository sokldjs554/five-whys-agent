"""Accept a candidate only if the input resembles its indexed event family."""
import re
from collections import defaultdict


def key(text):
    return " ".join(text.casefold().split())


def numeric(text):
    return re.sub(r"\d+", "#", key(text))


def codes(text):
    # Keep explicit HTTP status evidence even if it varies in the training set.
    return tuple(re.findall(r"\b(?:http(?:/\d(?:\.\d)?)?|status(?:_code)?)[:= ]+([1-5]\d\d)\b", key(text)))


def tokens(text):
    text = re.sub(r"\b(?:0x[0-9a-f]+|[a-f0-9]{12,})\b", "<id>", key(text))
    return numeric(text).split()


class FamilyGuard:
    def __init__(self, indexed):
        self.rows = []
        groups = defaultdict(list)
        for family, text in indexed:
            parts = tokens(text)
            group = (family, len(parts), codes(text))
            groups[group].append(parts)
            self.rows.append((group, parts))
        self.rules = {}
        for group, rows in groups.items():
            if len(rows) < 3:
                continue
            fixed = {i: col[0] for i, col in enumerate(zip(*rows)) if len(set(col)) == 1}
            if len(fixed) * 2 >= group[1] and sum(bool(re.search("[a-z]", x)) for x in fixed.values()) >= 2:
                self.rules[group] = fixed

    def choose(self, text, hits):
        query, protected = tokens(text), codes(text)
        if not query or not any(re.search("[a-z]", x) for x in query):
            return None
        for i in hits:
            group, parts = self.rows[i]
            if group[1:] != (len(query), protected):
                continue
            fixed = self.rules.get(group)
            if parts == query or (fixed and all(query[j] == literal for j, literal in fixed.items())):
                return i
        return None

"""Match named replications in context, independently of a model's quote."""

import re

ACTION = re.compile(
    r"\b(?:reproduc(?:e[ds]?|ing|tion)|replicat(?:e[ds]?|ing|ion))\b", re.IGNORECASE
)
POSITIVE = re.compile(
    r"\b(?:we\s+(?:(?:independently|successfully|also)\s+)*(?:replicate|reproduce)d?|(?:was|were)\s+(?:successfully\s+|independently\s+)?(?:replicated|reproduced))\b",
    re.IGNORECASE,
)
NEGATIVE = re.compile(
    r"\b(?:not|never|no|cannot|unable|fail(?:ure|s|ed)?|unsuccessful(?:ly)?|contradict\w*|inconsistent|neither|without|only partially|except|couldn['’]t|didn['’]t|can['’]t)\b",
    re.IGNORECASE,
)
UNCERTAIN = re.compile(
    r"\b(?:plan|aim|intend|attempt|whether|may|might|hypothesize|if|partially|but|however)\b",
    re.IGNORECASE,
)


def labels(title):
    terms = re.findall(r"\b[A-Za-z][\w-]{2,40}\b", title)
    names = [
        x
        for x in terms
        if any(c.isupper() for c in x[1:])
        and x.upper()
        not in {
            "LLM",
            "LLMS",
            "GPU",
            "CPU",
            "API",
            "NLP",
            "CNN",
            "RNN",
            "DNA",
            "RNA",
            "THE",
        }
    ]
    full = " ".join(re.findall(r"[A-Za-z0-9-]+", title))[:160]
    if len(full) >= 10:
        names.append(full)
    return list(dict.fromkeys(names))[:3]


def normalize(text):
    return " ".join(text.casefold().split())


def direct_claim(sentence, names):
    # Require a grammatical link between the replication and the named subject.
    # A paper may mention several systems while replicating only one of them.
    for name in names:
        term = r"(?<![\w-])" + re.escape(name) + r"(?![\w-])"
        if re.search(
            r"\b(?:replicate|reproduce)d?\s+(?:the\s+)?(?:(?:results|findings|performance)\s+(?:of|for|from)\s+)?"
            + term,
            sentence,
            re.IGNORECASE,
        ):
            return True
        if re.search(
            term
            + r"(?:'s)?(?:\s+(?:findings|results|performance))?\s+(?:was|were)\s+(?:successfully\s+|independently\s+)?(?:replicated|reproduced)\b",
            sentence,
            re.IGNORECASE,
        ):
            return True
    return False


def matches(title, body):
    """Return conflicts before positive results, including later corrections."""
    names = labels(title)
    good = []
    for sentence in re.split(r"(?<=[.!?])\s+", body):
        if not ACTION.search(sentence):
            continue
        if not any(
            re.search(
                r"(?<![\w-])" + re.escape(name) + r"(?![\w-])", sentence, re.IGNORECASE
            )
            for name in names
        ):
            continue
        if NEGATIVE.search(sentence):
            return "conflict", []
        if (
            POSITIVE.search(sentence)
            and direct_claim(sentence, names)
            and not UNCERTAIN.search(sentence)
            and "?" not in sentence
        ):
            good.append(normalize(sentence))
    return ("study" if good else "unconfirmed"), good

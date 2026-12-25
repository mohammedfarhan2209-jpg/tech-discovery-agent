"""Match named replications in context, independently of a model's quote."""

import re

ACTION = re.compile(
    r"\b(?:reproduc(?:e[ds]?|ing|tion)|replicat(?:e[ds]?|ing|ion))\b", re.IGNORECASE
)
NEGATIVE = re.compile(
    r"\b(?:not|never|no|cannot|unable|fail(?:ure|s|ed)?|unsuccessful(?:ly)?|contradict\w*|incorrect (?:claims?|assumptions?|results?|findings?)|inconsistent|neither|without|only partially|except|couldn['’]t|didn['’]t|can['’]t)\b",
    re.IGNORECASE,
)
UNCERTAIN = re.compile(
    r"\b(?:plan|aim|intend|attempt|whether|may|might|would|could|will|should|future|hypothesize|if|partially|but|however)\b",
    re.IGNORECASE,
)


def labels(title):
    # A plus suffix may designate a distinct follow-up model.
    plus = re.match(r"([A-Za-z][\w-]{1,40}\+{1,2})(?=$|[\s:,])", title)
    if plus:
        return [plus[1]]
    # A release number identifies the subject. Dropping it can turn a result
    # for an older model into apparent confirmation of a newer one.
    versioned = re.match(
        r"([A-Za-z][\w-]{1,40}?(?:\s+(?:v(?:ersion\s+)?)?|-v?)[0-9]+(?:\.[0-9]+)*)"
        r"(?=$|[\s:,])",
        title,
        re.IGNORECASE,
    )
    if versioned and (
        any(c.isupper() for c in versioned[1][1:])
        or re.search(r"(?:^|[ -])v(?:ersion )?\d|\.\d", versioned[1], re.IGNORECASE)
    ):
        return [" ".join(versioned[1].split())]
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
    # A long, single-word name may have only an initial capital.
    prefix = title.partition(":")[0].strip()
    if re.fullmatch(r"[A-Z][a-z]{7,39}", prefix) and prefix not in {
        "Abstract",
        "Analysis",
        "Approach",
        "Background",
        "Conclusion",
        "Discussion",
        "Evaluation",
        "Experiment",
        "Introduction",
        "Overview",
        "Research",
        "Replication",
        "Reproduction",
        "Supplement",
    }:
        names.insert(0, prefix)
    full = " ".join(re.findall(r"[A-Za-z0-9-]+", title))[:160]
    if len(full) >= 10:
        names.append(full)
    return list(dict.fromkeys(names))[:3]


def normalize(text):
    return " ".join(text.casefold().split())


def subject(name):
    return (
        r"(?<![\w-])" + re.escape(name) + r"(?![\w+-]|\.\d|\s+(?:v(?:ersion\s+)?)?\d)"
    )


def direct_claim(sentence, names):
    # Keep the actor, action and subject together, even in multi-clause text.
    modifiers = r"(?:(?:independently|successfully|also)\s+)*"
    # Rebuilding code, weights or a dataset does not confirm an outcome.
    outcome = r"(?:(?:reported|central|main|original|published|key)\s+)?(?:results?|findings?|performance|claims?)\b"
    for name in names:
        term = subject(name)
        target = (
            rf"(?:the\s+)?(?:{outcome}\s+(?:of|for|from)\s+{term}"
            rf"|{term}(?:['’]s)?\s+{outcome})"
            r"(?!\s+(?:logs?|tables?|files?|charts?|plots?|code|scripts?|datasets?|implementation|pipeline|figures?)\b)"
        )
        if re.search(
            rf"\bwe\s+{modifiers}(?:replicate|reproduce)d?\s+{target}",
            sentence,
            re.IGNORECASE,
        ):
            return True
        if re.search(
            rf"{target}\s+(?:was|were)\s+{modifiers}(?:replicated|reproduced)\b",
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
        if not any(re.search(subject(name), sentence, re.IGNORECASE) for name in names):
            continue
        if NEGATIVE.search(sentence):
            return "conflict", []
        if (
            direct_claim(sentence, names)
            and not UNCERTAIN.search(sentence)
            and "?" not in sentence
        ):
            good.append(normalize(sentence))
    return ("study" if good else "unconfirmed"), good

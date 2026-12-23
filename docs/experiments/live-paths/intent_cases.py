"""Small counterfactuals for single-answer selection. Criteria are separate from routing."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Case:
    family: str
    question: str
    root: str
    edges: list
    expected: str | None


def cases(seed):
    a, b, c, d, e, f, g, h, alt = [
        f"{name}{seed}"
        for name in [
            "Dana",
            "Leo",
            "Rene",
            "Zen",
            "Pat",
            "Uma",
            "Maja",
            "West",
            "Westland",
        ]
    ]
    edges = [
        (a, "child", b),
        (b, "child", c),
        (c, "child", d),
        (d, "child", e),
        (e, "child", f),
        (a, "employer", h),
        (h, "founder", g),
        (b, "employer", alt),
        (a, "spouse", f),
        (f, "occupation", "pilot"),
    ]
    normal = [
        ("direct", f"Who is {a}'s child?", b),
        ("direct-of", f"What is the occupation of the spouse of {a}?", "pilot"),
        ("chain", f"Who is {a}'s employer's founder?", g),
        ("chain-of", f"Who is the founder of the employer of {a}?", g),
        ("alias", f"What is {a}'s partner's profession?", "pilot"),
        ("chain-short", f"What is the employer of {a}'s child?", alt),
        ("repeat", f"Who is {a}'s child's child?", c),
        ("repeat-of", f"Who is the child of the child of {a}?", c),
        ("repeat-3", f"Who is {a}'s child's child's child?", d),
        (
            "repeat-4",
            f"Who is the child of the child of the child of the child of {a}?",
            e,
        ),
        ("limit", f"Who is {a}'s child's child's child's child's child?", None),
        ("reverse", f"Who is the employer of the founder of {a}?", None),
        ("reverse-genitive", f"Who is {a}'s founder's employer?", None),
        ("parallel", f"Who are {a}'s child and employer?", None),
        ("two-values", f"Name the employer and founder of {a}.", None),
        ("negation", f"Who is not {a}'s child?", None),
        ("condition", f"Who is {a}'s spouse if the marriage is still valid?", None),
        ("boolean", f"Does {a} have a child?", None),
        ("boolean2", f"Is {a} a founder?", None),
        ("bool-predicate", f"Is {a} married?", None),
        ("direction", f"Whose child is {a}?", None),
        ("past", f"Who was {a}'s employer?", None),
        ("current", f"Who is the current employer of {a}?", h),
        ("hypothetical", f"Who might be {a}'s spouse?", None),
        ("quantity", f"How many children does {a} have?", None),
        ("two-subjects", f"Who is the child of {a} and {f}?", None),
        ("under-specified", f"Who is {a}?", None),
    ]
    for name, question, target in normal:
        yield Case(name, question, a, edges, target)
    yield Case("ambiguous", f"Who is {a}'s child?", a, edges + [(a, "child", g)], None)
    yield Case("same-prefix", f"Who is the founder of {h}land?", h, edges, None)
    yield Case("nested-prefix", f"Who is the founder of New {h}?", h, edges, None)
    yield Case(
        "polysemy",
        f"What is {a}'s language?",
        a,
        edges + [(a, "language", "A"), (a, "speaks", "B")],
        None,
    )
    yield Case(
        "missing-hop",
        f"Who is the founder of {a}'s employer?",
        a,
        [x for x in edges if x[0] != h],
        None,
    )

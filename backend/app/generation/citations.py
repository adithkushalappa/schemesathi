"""Post-generation citation check.

The model may cite [7] when only 5 excerpts exist, or write "[1, 2]". We normalise every
citation group, drop numbers that don't map to a retrieved chunk, and report them.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

CITE_RE = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")
# gpt-oss models cite as 【1】 or 【5†L3-L8】; rewrite those to [1] / [5] first
ALT_CITE_RE = re.compile(r"【\s*(\d+(?:\s*,\s*\d+)*)[^】]*】")


@dataclass
class CitationCheck:
    answer: str
    used: list[int] = field(default_factory=list)  # valid, in first-use order (1-based)
    invalid: list[int] = field(default_factory=list)


def check_citations(answer: str, n_sources: int) -> CitationCheck:
    used: list[int] = []
    invalid: list[int] = []

    def fix(m: re.Match[str]) -> str:
        nums = [int(x) for x in re.split(r"\s*,\s*", m.group(1))]
        keep = []
        for n in nums:
            if 1 <= n <= n_sources:
                keep.append(n)
                if n not in used:
                    used.append(n)
            elif n not in invalid:
                invalid.append(n)
        return "".join(f"[{n}]" for n in keep)

    answer = ALT_CITE_RE.sub(lambda m: "[" + m.group(1) + "]", answer)
    cleaned = CITE_RE.sub(fix, answer)
    cleaned = re.sub(r"[ \t]+([.,;:])", r"\1", cleaned)  # tidy " ." left by removed cites
    return CitationCheck(cleaned, used, invalid)

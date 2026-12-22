"""Arabic read off a PDF, put back the way it was written.

A profile report PDF stores Arabic as it is drawn: the words of a line run backwards, and the letters of a joined
pair (لا، ير، تر، ين) come out swapped: "الإعلانات" arrives as "اإلعالنات", "أكثر" as "أكرث" (Bido 2026-12-22).
Word order is undone by rule. Swapped letters are undone only when the result is a word we know well and what the
PDF gave is not (arabic_words.txt: word and count, from correctly stored text), so a name we do not know is left alone.
"""
import functools
import itertools
import re
from pathlib import Path

AR = re.compile(r"[\u0600-\u06ff]")
WORD = re.compile(r"[\u0621-\u063a\u0641-\u064a]+")
MARKS = re.compile(r"[\u064b-\u0652\u0670]")
GLUED = re.compile(r"((?:[\U0001F000-\U0001FAFF\u2190-\u21ff\u2600-\u27bf\u2b00-\u2bff\ufe0f\u200d\U000E0020-\U000E007F]+))")
MIRROR = str.maketrans("()[]{}«»", ")(][}{»«")


@functools.lru_cache(maxsize=1)
def known():
    out = {}
    f = Path(__file__).resolve().parent / "arabic_words.txt"
    if f.is_file():
        for l in f.read_text(encoding="utf-8").splitlines():
            w, _, n = l.partition(" ")
            out[w] = int(n or 1)
    return out


def _joined(a, b):
    """True when letter a followed by letter b is drawn as one joined shape (the only pairs a PDF swaps)."""
    return (a == "ل" and b in "اأإآ") or (a in "بتثني" and b in "رزنم") or (a in "بتثنيئسشصض" and b in "يى")


def _swaps(w):
    """The word with one to three neighbouring pairs swapped, and with the alef the PDF drops in "الا"."""
    spots = [i for i in range(len(w) - 1) if _joined(w[i + 1], w[i])]
    for n in (1, 2, 3):
        for pick in itertools.combinations(spots, n):
            if any(b - a < 2 for a, b in zip(pick, pick[1:])):
                continue
            l = list(w)
            for i in pick:
                l[i], l[i + 1] = l[i + 1], l[i]
            yield "".join(l), n


def word(w):
    """One word with its joined pairs the right way round."""
    k = known()
    if not k or len(w) < 3 or len(w) > 16:
        return w
    # A hamza alef never stands before the lam it is joined to: "اإل", "األ", "لأل" are always a swapped pair.
    fixed = re.sub(r"([أإآ])ل", r"ل\1", w) if re.search(r"(?:^|[اولبفك])[أإآ]ل", w) and not k.get(w) else w
    fixed = re.sub(r"^اال", "الا", fixed)
    if not k.get(fixed):
        fixed = re.sub(r"^([وف]?)لال", r"\1للا", fixed)          # "لالستشارات" is "للاستشارات"
    base = k.get(fixed, 0)
    best, top = fixed, max(base * 20, 4)
    for cand, n in _swaps(fixed):
        score = k.get(cand, 0) / (4 ** (n - 1))
        if score > top:
            best, top = cand, score
    return best


def words(t):
    return WORD.sub(lambda m: word(m.group(0)), t)


def line(t):
    """One line of a PDF bio in reading order."""
    if not AR.search(t):
        return t
    t = GLUED.sub(r" \1 ", t)                     # an emoji stuck to a word moves on its own
    toks = t.split()
    at = [i for i, x in enumerate(toks) if AR.search(x)]
    a, b = at[0], at[-1]
    # a number or sign drawn left of the Arabic belongs after it: "796988 : موثوق رخصة"
    while a and re.fullmatch(r"[\d+.:()\-–|/،]+", toks[a - 1]):
        a -= 1
    run = []
    for x in reversed(toks[a:b + 1]):
        m = re.fullmatch(r"([:.،؛]+)(.*[\u0600-\u06ff].*)", x)      # ":موثوق" was drawn with its mark on the left
        run.append(m.group(2) + m.group(1) if m else x.translate(MIRROR))
    out = " ".join(toks[:a] + run + toks[b + 1:])
    out = re.sub(r"[ــ]?(?:\s?[\u064b-\u0652])+\s?", lambda m: "", out) if re.search(r"\s[\u064b-\u0652]", out) else out
    return words(out)


def text(t):
    return "\n".join(line(l) for l in str(t or "").split("\n"))


def tag(t):
    """A hashtag whose words are already in order (the reader reverses them)."""
    return words(t) if AR.search(t or "") else t

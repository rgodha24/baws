"""How groff 1.23 fills and justifies the paragraphs of a man page on a terminal, in 78 columns.

A page is kept as its lines before they are filled. `cli/help.blood` does what `page` does here;
`gen/help.py` checks each page made by it against what groff itself makes.
"""
import functools, os, re

WIDTH = 78
BOLD, UNDER = 1, 2


class Hyphens:
    """TeX's patterns, as groff applies them with `.hy 4`: no less than two letters before, three after."""
    def __init__(self, tmac):
        self.patterns, self.words = {}, {}
        for name in ('hyphen.en', 'hyphenex.en'):
            text = re.sub(r'%.*', '', open(f'{tmac}/{name}', encoding='latin1').read())
            for kind, body in re.findall(r'\\(patterns|hyphenation)\s*\{([^}]*)\}', text):
                for w in body.split():
                    if kind == 'hyphenation':
                        self.words[w.replace('-', '')] = {len(w[:i].replace('-', '')) for i, c in enumerate(w) if c == '-'}
                    else:
                        letters, digits = re.sub(r'\d', '', w), [0]
                        for c in w:
                            if c.isdigit(): digits[-1] = int(c)
                            else: digits.append(0)
                        self.patterns[letters] = digits
        self.longest = max(map(len, self.patterns))

    @functools.lru_cache(None)
    def of(self, word):
        """Where the letters `word` may be cut."""
        n = len(word)
        if word in self.words: return tuple(k for k in sorted(self.words[word]) if 2 <= k <= n - 3)
        text, best = f'.{word}.', [0] * (n + 3)
        for i in range(n + 1):
            for j in range(i + 1, min(n + 2, i + self.longest) + 1):
                p = self.patterns.get(text[i:j])
                if p:
                    for k, d in enumerate(p):
                        if d > best[i + k]: best[i + k] = d
        return tuple(k for k in range(2, n - 2) if best[k + 1] & 1)


def cuts(word, hyphens):
    """Where the characters `word` may be cut, and whether a hyphen is added there."""
    out = {}
    low = word.lower()
    isl = [('a' <= c <= 'z') for c in low]
    for i in range(1, len(word) - 1):
        if word[i] == HYPHEN and isl[i - 1] and isl[i + 1]: out[i + 1] = False
    if len(word) >= 5:
        i = 0
        while i < len(word):
            if not isl[i]: i += 1; continue
            j = i
            while j < len(word) and isl[j]: j += 1
            for k in hyphens.of(low[i:j]): out[i + k] = True
            i = j
    return sorted(out.items())


# In the text of a page: what turns bold and underlining on and off.
BOLD, PLAIN, UNDER, LEVEL = '\x01', '\x02', '\x03', '\x04'
CODES = {'1': BOLD, '22': PLAIN, '4': UNDER, '24': LEVEL}
MARKS = BOLD + PLAIN + UNDER + LEVEL
HYPHEN = '\x05'  # a hyphen a line may end with, unlike a minus sign, which looks the same


def marked(line):
    """A line of groff's output with marks for its styles, which end with the line."""
    return re.sub(r'\x1b\[(\d+)m', lambda m: CODES.get(m[1], ''), line)


class Styles:
    """Writes text with marks as grotty does: a style begins with the first letter that has it. Spaces
    are never underlined, and bold goes on through them."""
    def __init__(self): self.bold = self.under = False

    def line(self, text):
        out, bold, under = [], False, False
        for c in text:
            if c in MARKS:
                if c == BOLD: self.bold = True
                elif c == PLAIN: self.bold = False
                elif c == UNDER: self.under = True
                else: self.under = False
                continue
            if c == ' ':
                if under: out.append('\x1b[24m'); under = False
            else:
                if self.under != under: out.append('\x1b[4m' if self.under else '\x1b[24m'); under = self.under
                if self.bold != bold: out.append('\x1b[1m' if self.bold else '\x1b[22m'); bold = self.bold
            out.append('-' if c == HYPHEN else c)
        if bold or under: out.append('\x1b[0m')
        return ''.join(out)


def width(text): return sum(1 for c in text if c not in MARKS) - 2 * text.count('\b')


class Filler:
    """Fills paragraphs one after the other: which end of a line gets the wider spaces alternates."""
    def __init__(self, hyphens): self.hyphens, self.right = hyphens, True

    def fill(self, first, hang, text):
        """The lines of `text`, the first of which begins with `first` and the others with `hang` spaces."""
        styles, out = Styles(), []
        # Words and the spaces before them.
        words = [(len(m[1]), m[2]) for m in re.finditer(r'( *)([^ ]+)', text)]
        head, line, used, room, i = first, [], 0, WIDTH - width(first), 0
        while i < len(words):
            gap, word = words[i]
            if not line: gap = 0
            w = width(word)
            if used + gap + w <= room: line.append((gap, word)); used += gap + w; i += 1; continue
            # The last cut that leaves a beginning that fits; if none does, the first there is.
            best = None
            for at, added in self.cuts(word):
                if used + gap + at + added <= room or best is None and not line: best = (at, added)
                else: break
            if best is None and not line:
                if i + 1 == len(words): break
                line.append((gap, word)); used += gap + w; i += 1
            elif best is not None:
                at, added = best
                k = seen = 0
                while seen < at:
                    if word[k] not in MARKS: seen += 1
                    k += 1
                line.append((gap, word[:k] + '-' * added)); used += gap + at + added
                words[i] = (0, word[k:])
            out.append(styles.line(head + self.spread(line, room - used)))
            head, line, used, room = ' ' * hang, [], 0, WIDTH - hang
        if i < len(words): line.append((0, words[i][1]))
        if line: out.append(styles.line(head + ''.join(' ' * g + w for g, w in line)))
        return out

    def cuts(self, word):
        return cuts(''.join(c for c in word if c not in MARKS), self.hyphens)

    def spread(self, line, extra):
        n = len(line) - 1
        if extra and n > 0:
            more = [0] * n
            for j in range(n): more[j] = extra // (n - j); extra -= more[j]
            if self.right: more.reverse()
            self.right = not self.right
            line = [line[0]] + [(g + m, w) for (g, w), m in zip(line[1:], more)]
        return ''.join(' ' * g + w for g, w in line)


def with_hyphens(wide, other):
    """The page without a width, its hyphens marked: `other` has `~` for each minus sign."""
    return ''.join(HYPHEN if a == b == '-' else a for a, b in zip(wide, other))


# What a row says of its text: a blank line comes before it, it begins with a tag that the lines below
# are set in from, those are one to the left, it is not filled, the sides change places first.
BLANK, TAG, BACK, AS_IS, FLIP = 1, 2, 4, 8, 16


def split_tag(text):
    """The tag a text begins with, with the spaces after it, and the rest."""
    k = text.index(' ')
    while text[k] == ' ': k += 1
    return text[:k], text[k:]


def show(filler, row):
    """The lines of a row."""
    flags, indent, text = row
    lines = [''] if flags & BLANK else []
    if flags & FLIP: filler.right = not filler.right
    if flags & AS_IS or indent + width(text) <= WIDTH: return lines + [Styles().line(' ' * indent + text)]
    tag, hang = '', indent - bool(flags & BACK)
    if flags & TAG: tag, text = split_tag(text); hang = indent + width(tag)
    return lines + filler.fill(' ' * indent + tag, hang, text)


def rows(wide, real, hyphens):
    """The page `real` as rows (flags, indent, text), found from the same page without a width."""
    filler, out, at, k, blank = Filler(hyphens), [], 0, 0, 0
    def add(flags, line, exact):
        nonlocal at, blank
        text = line.lstrip(' ')
        row = (flags | blank, len(line) - len(text), text)
        right = filler.right
        got = show(filler, row)[1 if blank else 0:]
        if exact and got != real[at:at + len(got)]: filler.right = right; return False
        out.append(row); at += len(got); blank = 0
        return True
    while k < len(wide):
        line = marked(wide[k])
        k += 1
        if not line:
            assert not real[at], (at, real[at])
            if blank: out.append((AS_IS, 0, ''))
            blank = BLANK; at += 1; continue
        tag = re.match(r' *(\+\x08o|\d+\.) +[^ ]', line)
        ways = ([TAG] if tag else []) + [0, BACK, AS_IS]
        if width(line) <= WIDTH: ways = [0]
        if any(add(w, line, True) for w in ways) or any(add(w | FLIP, line, True) for w in ways): continue
        # Lines groff filled in a way of its own are kept as they came out.
        while at < len(real) and real[at]: add(AS_IS, marked(real[at]), True) or add(AS_IS, marked(real[at]), False)
        while k < len(wide) and wide[k]: k += 1
    if blank: out.append((AS_IS, 0, ''))
    return out


def heading(title):
    """The first line of a page, and its last."""
    name = ' '.join(f'\x1b[4m{w}\x1b[24m' for w in title.split(' ')) + '()'
    n = len(title) + 2
    return name + ' ' * (WIDTH - 2 * n) + name, ' ' * (WIDTH - n) + name


def page(title, all_rows, hyphens):
    """The page as groff writes it, from its rows."""
    filler, (top, end) = Filler(hyphens), heading(title)
    return '\n'.join([top] + [x for r in all_rows for x in show(filler, r)] + [end, ''])

"""Structure-aware parsing of Vietnamese legal documents.

Hierarchy: Văn bản > Phần/Chương > Mục > Điều > Khoản > Điểm.

* An article (Điều) is the parent unit; chunks (small-to-big) are whole short articles
  or groups of consecutive clauses, each carrying its full position as a header.
* Text quoted by an amending document ("Điều 66a. ...") stays inside the amending
  article instead of becoming an article of that document.
* Amendment directives ("Sửa đổi, bổ sung khoản 2 Điều 5 ...") become article-level
  relations to the amended document.
"""
import re
import unicodedata
from dataclasses import dataclass, field

MAX_CHUNK_CHARS = 1500

PART_RE = re.compile(r"^(?:PHẦN|Phần)\s+(?:thứ\s+\S+|[IVXLC]+|\d+)\b", re.IGNORECASE)
CHAPTER_RE = re.compile(r"^(?:CHƯƠNG|Chương)\s+([IVXLC]+|\d+)\b\.?:?\s*(.*)$")
SECTION_RE = re.compile(r"^(?:MỤC|Mục)\s+(\d+)\b\.?:?\s*(.*)$")
ARTICLE_RE = re.compile(r"^Điều\s+(\d+[a-zđ]?)(?:\s*[.:]\s*|\s*$)(.*)$")
CLAUSE_RE = re.compile(r"^(\d+[a-zđ]?)\.\s*(?=[^\d\s.])")
POINT_RE = re.compile(r"^([a-zđ]\d?)\)\s+\S")
SIGNATURE_RE = re.compile(
    r"^(?:Nơi nhận\b|(?:TM\.|KT\.|TL\.|TUQ\.|Q\.)\s*[A-ZĐ]|CHỦ TỊCH QUỐC HỘI$|BỘ TRƯỞNG$|THỦ TƯỚNG$)"
)

DOC_NUMBER_RE = re.compile(r"\b\d+[a-z]?/(?:\d{4}/)?[A-ZĐ]{1,}[A-ZĐa-z0-9]*(?:-[A-ZĐ0-9][A-ZĐa-z0-9]*)*")
DIRECTIVE_RE = re.compile(
    r"^(?:\d+[a-zđ]?\.\s+|[a-zđ]\d?\)\s+)?(Sửa đổi, bổ sung|Sửa đổi|Bổ sung|Thay thế|Bãi bỏ)\b(.*)$",
    re.IGNORECASE,
)
ARTICLE_REF_RE = re.compile(
    r"(?:(?:điểm|các điểm)\s+(?P<points>[a-zđ]\d?(?:\s*(?:,|và)\s*[a-zđ]\d?)*)\s+)?"
    r"(?:(?:khoản|các khoản)\s+(?P<clauses>\d+[a-zđ]?(?:\s*(?:,|và)\s*\d+[a-zđ]?)*)\s+)?"
    r"(?:của\s+)?Điều\s+(?P<article>\d+[a-zđ]?)",
    re.IGNORECASE,
)

# Legal normative rank (lower = higher authority), per the Law on Promulgation of Legal Documents.
DOC_RANK = {
    "Hiến pháp": 1, "Bộ luật": 2, "Luật": 2, "Pháp lệnh": 3, "Nghị quyết": 3,
    "Nghị định": 4, "Quyết định": 5, "Thông tư": 6, "Thông tư liên tịch": 6,
}


@dataclass
class Clause:
    number: str
    lines: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n".join(self.lines)

    @property
    def points(self) -> list[str]:
        return [m.group(1) for line in self.lines if (m := POINT_RE.match(line))]


@dataclass
class Article:
    number: str
    title: str
    part: str = ""
    chapter: str = ""
    section: str = ""
    intro: list[str] = field(default_factory=list)
    clauses: list[Clause] = field(default_factory=list)

    @property
    def heading(self) -> str:
        return f"Điều {self.number}. {self.title}".strip()

    @property
    def text(self) -> str:
        return "\n".join([self.heading, *self.intro, *(c.text for c in self.clauses)])


def normalize_lines(content_md: str) -> list[str]:
    lines = []
    for raw in unicodedata.normalize("NFC", content_md).replace("\xa0", " ").splitlines():
        line = re.sub(r"^\s*#+\s*", "", raw).replace("**", "").replace("\\", "").strip()
        line = re.sub(r"\s{2,}", " ", line)
        if line and not re.fullmatch(r"[-_*|=\s]+", line):
            lines.append(line)
    return lines


def _quote_delta(line: str) -> int:
    return line.count("“") - line.count("”")


def parse_articles(content_md: str) -> list[Article]:
    lines = normalize_lines(content_md)
    articles: list[Article] = []
    part = chapter = section = ""
    current: Article | None = None
    pending_heading = ""  # "chapter"/"section"/"part"/"article" waiting for its title line
    quoted = 0
    for line in lines:
        outside = quoted <= 0 and not line.startswith(("“", '"'))
        quoted = max(quoted + _quote_delta(line), 0)
        if outside:
            if pending_heading:
                kind, pending_heading = pending_heading, ""
                if kind == "article":
                    if current and len(line) < 250 and not line.endswith((".", ":", ";")) and not any(
                            pattern.match(line) for pattern in (ARTICLE_RE, CLAUSE_RE, POINT_RE)):
                        current.title = line
                        continue
                elif not ARTICLE_RE.match(line) and not SECTION_RE.match(line):
                    if kind == "chapter":
                        chapter = f"{chapter}. {line}"
                    elif kind == "section":
                        section = f"{section}. {line}"
                    else:
                        part = f"{part}. {line}"
                    continue
            if PART_RE.match(line):
                part, chapter, section, current, pending_heading = line, "", "", None, "part"
                continue
            if m := CHAPTER_RE.match(line):
                chapter, section, current = f"Chương {m[1]}", "", None
                if m[2]:
                    chapter += f". {m[2]}"
                else:
                    pending_heading = "chapter"
                continue
            if m := SECTION_RE.match(line):
                section, current = f"Mục {m[1]}", None
                if m[2]:
                    section += f". {m[2]}"
                else:
                    pending_heading = "section"
                continue
            if m := ARTICLE_RE.match(line):
                current = Article(m[1], m[2], part, chapter, section)
                articles.append(current)
                pending_heading = "" if m[2] else "article"
                continue
            if current and SIGNATURE_RE.match(line):
                current = None
                continue
        if current is None:
            continue
        if outside and (m := CLAUSE_RE.match(line)):
            current.clauses.append(Clause(m[1], [line]))
        elif current.clauses:
            current.clauses[-1].lines.append(line)
        else:
            current.intro.append(line)
    return articles


def _split_text(text: str, size: int) -> list[str]:
    """Split on line boundaries, then sentences/words for a single oversized line."""
    pieces: list[str] = []
    for line in text.split("\n"):
        while len(line) > size:
            cut = max(line.rfind(". ", 0, size), line.rfind("; ", 0, size))
            if cut < size // 2:
                cut = line.rfind(" ", 0, size)
            cut = cut + 1 if cut > 0 else size
            pieces.append(line[:cut].strip())
            line = line[cut:].strip()
        pieces.append(line)
    out: list[str] = []
    for piece in pieces:
        if out and len(out[-1]) + len(piece) < size:
            out[-1] += "\n" + piece
        else:
            out.append(piece)
    return out


def _clause_label(numbers: list[str]) -> str:
    if not numbers:
        return ""
    return f"Khoản {numbers[0]}" if len(numbers) == 1 else f"Khoản {numbers[0]}-{numbers[-1]}"


def chunk_article(article: Article, doc_label: str, max_chars: int = MAX_CHUNK_CHARS) -> list[dict]:
    """Return chunks as {content, breadcrumb, clauses, level}."""
    path = [doc_label, article.part, article.chapter, article.section, article.heading]
    base = " > ".join(p for p in path if p)

    def make(body: str, numbers: list[str], level: str) -> dict:
        crumb = " > ".join(p for p in (base, _clause_label(numbers)) if p)
        return {"content": f"{crumb}\n{body}".strip(), "breadcrumb": crumb, "clauses": numbers, "level": level}

    body = "\n".join([*article.intro, *(c.text for c in article.clauses)])
    if len(body) <= max_chars:
        return [make(body, [c.number for c in article.clauses], "article")]

    intro = "\n".join(article.intro)
    if not article.clauses:
        return [make(part, [], "article_part") for part in _split_text(intro, max_chars)]

    chunks: list[dict] = []
    if len(intro) > max_chars // 3:  # too long to repeat above every clause group
        chunks = [make(part, [], "article_part") for part in _split_text(intro, max_chars)]
        article = Article(article.number, article.title, clauses=article.clauses)
        intro = ""
    group: list[Clause] = []

    def flush() -> None:
        if group:
            chunks.append(make("\n".join([*article.intro, *(c.text for c in group)]),
                               [c.number for c in group], "clause"))
            group.clear()

    budget = max(max_chars - len(intro), max_chars // 2)
    for clause in article.clauses:
        if len(clause.text) > budget:
            flush()
            lead = clause.lines[0] if len(clause.lines) > 1 and len(clause.lines[0]) < 400 else ""
            rest = "\n".join(clause.lines[1:]) if lead else clause.text
            for piece in _split_text(rest, budget):
                chunks.append(make(f"{lead}\n{piece}".strip(), [clause.number], "point"))
            continue
        if sum(len(c.text) for c in group) + len(clause.text) > budget:
            flush()
        group.append(clause)
    flush()
    return chunks


def find_amendments(article: Article, doc_title: str, own_number: str) -> list[dict]:
    """Article-level amendment directives found outside quoted text.

    The amended document is the number named on the directive line, else the one named
    in the article heading, else the one named in the document title.
    """
    def other_number(text: str) -> str:
        return next((n for n in DOC_NUMBER_RE.findall(text) if n != own_number), "")

    fallback = other_number(article.heading) or other_number(doc_title)
    found, seen, quoted = [], set(), 0
    lines = [("", article.heading), *(("", l) for l in article.intro),
             *((c.number, l) for c in article.clauses for l in c.lines)]
    for source_clause, line in lines:
        outside = quoted <= 0 and not line.startswith(("“", '"'))
        quoted = max(quoted + _quote_delta(line), 0)
        if not outside:
            continue
        directive = DIRECTIVE_RE.match(ARTICLE_RE.sub(r"\2", line))
        if not directive:
            continue
        action, rest = directive[1].capitalize(), directive[2].split("“")[0]
        target = other_number(rest) or fallback
        if not target:
            continue
        for ref in ARTICLE_REF_RE.finditer(rest):
            item = {
                "action": action, "target_number": target, "target_article": ref["article"],
                "clauses": ref["clauses"] or "", "points": ref["points"] or "",
                "source_article": article.number, "source_clause": source_clause,
            }
            key = tuple(item.values())
            if key not in seen:
                seen.add(key)
                found.append(item)
    return found


EFFECTIVE_RE = re.compile(
    r"(?<!của )(?:Luật|Nghị định|Thông tư|Nghị quyết|Quyết định) này (?:có )?hiệu lực(?: thi hành)?(?: kể)? từ ngày\s+"
    r"(\d{1,2})(?:\s+tháng\s+|/)(\d{1,2})(?:\s+năm\s+|/)(\d{4})"
)


def effective_date_from_text(content_md: str) -> str:
    """'dd/mm/yyyy' taken from the implementation clause, when the metadata lacks it."""
    matches = EFFECTIVE_RE.findall(" ".join(normalize_lines(content_md)))
    if not matches:
        return ""
    day, month, year = matches[0]
    return f"{int(day):02d}/{int(month):02d}/{year}"


def date_int(value: str) -> int | None:
    """'dd/mm/yyyy' -> yyyymmdd, for range filters."""
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", (value or "").strip())
    return int(m[3] + m[2] + m[1]) if m else None

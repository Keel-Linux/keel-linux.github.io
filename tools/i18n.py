# Copyright (c) 2026 KeelLinux maintainers
"""The translated pages of the site, made from the English pages and PO files

The English pages at the root of the tree are the source. This tool reads
the text of each page into a gettext template, po/keellinux.pot, and writes
one page for each language under its own directory, /pt-br/, /es/ and so on,
from the translations in po/LANG.po. The server pulls the repository and
does not build anything, so the made pages are committed, and the check
fails when a page on disk is not the page that this tool makes.

    python3 tools/i18n.py extract   # write the template, add new messages to each PO
    python3 tools/i18n.py build     # write the pages of every language
    python3 tools/i18n.py check     # exit 1 when something is out of date

What is a message: a run of text and inline elements inside a block, such
as the text of a paragraph, a list item or a table cell, with its inline
markup (a, code, strong and the like) kept as HTML; and the copy in an
attribute (alt, title, aria-label, data-label-*) or in a description meta.
Not a message: the content of pre, code, kbd, script, style and svg, and an
element with translate="no". So commands, file paths and diagrams stay as
they are in every language.

What the tool adds to every page, the English ones included, between marker
comments it owns: the hreflang alternates in the head, the language menu in
the header, and on a translated page whose language is not reviewed, the
notice that the English page is the reference. A language is reviewed when
po/REVIEWED names it.

Pure but for the functions at the end that read and write the tree.
"""

from __future__ import annotations

import html
import os
import re
import sys
from dataclasses import dataclass, field
from html.parser import HTMLParser

SITE_ORIGIN = "https://keellinux.org"
PO_DIR = "po"
TEMPLATE = "keellinux.pot"
REVIEWED = "REVIEWED"
# A reference in a page or a PO header names this file
TOOL = "tools/i18n.py"


@dataclass(frozen=True)
class Language:
    """One language of the site: where it lives and how it is named"""

    path: str  # the directory under the site root; "" for English
    po: str  # the PO file name without .po, as gettext names the language
    tag: str  # the BCP 47 tag of the lang and hreflang attributes
    name: str  # its own name for itself, as the language menu shows it
    rtl: bool = False


ENGLISH = Language("", "en", "en", "English")
LANGUAGES = (
    Language("pt-br", "pt_BR", "pt-BR", "Português (Brasil)"),
    Language("es", "es", "es", "Español"),
    Language("zh-cn", "zh_CN", "zh-CN", "简体中文"),
    Language("fr", "fr", "fr", "Français"),
    Language("ru", "ru", "ru", "Русский"),
    Language("ar", "ar", "ar", "العربية", rtl=True),
)
ALL_LANGUAGES = (ENGLISH,) + LANGUAGES

# Copy that the tool itself adds to a page, translated through the PO files
# like the copy of the pages
UI_LANGUAGE = "Language"
UI_NOTICE = (
    "This translation is not yet reviewed by a native speaker. "
    '<a href="{english}" hreflang="en">The English page</a> is the reference.'
)
UI_MESSAGES = (UI_LANGUAGE, UI_NOTICE)

# Elements whose content is never a message
SKIP_TAGS = frozenset(("script", "style", "pre", "svg", "template", "textarea"))
# Inline elements that a message keeps as markup
INLINE_TAGS = frozenset((
    "a", "abbr", "b", "bdi", "bdo", "br", "cite", "code", "data", "dfn", "em",
    "i", "img", "kbd", "mark", "q", "s", "samp", "small", "span", "strong",
    "sub", "sup", "time", "u", "var", "wbr",
))
# Inline elements whose content is code, never prose
OPAQUE_TAGS = frozenset(("code", "kbd", "samp", "var"))
VOID_TAGS = frozenset((
    "area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta",
    "source", "track", "wbr",
))
# Attributes that are copy
COPY_ATTRS = ("alt", "title", "aria-label", "placeholder")
COPY_ATTR_PREFIX = "data-label"
# meta tags whose content is copy
COPY_META = (
    "description", "og:title", "og:description", "og:image:alt",
    "twitter:title", "twitter:description", "twitter:image:alt",
)
# Attributes that hold a reference, rewritten for a page one directory down
REFERENCE_ATTRS = ("href", "src", "data-src", "poster")
# The references that name the page itself and so name the translated page
SELF_REFERENCES = (("link", "rel", "canonical"), ("meta", "property", "og:url"))

MARKER = re.compile(
    r"\n?[ \t]*<!-- i18n:(\w+) -->.*?<!-- /i18n:\1 -->", re.DOTALL
)
LETTER = re.compile(r"[^\W\d_]")
OPAQUE_CONTENT = re.compile(
    r"<(code|kbd|samp|var)\b[^>]*>.*?</\1>", re.DOTALL | re.IGNORECASE
)
TAG = re.compile(r"<[^>]+>")
SPACE = re.compile(r"\s+")


class I18nError(ValueError):
    """A page that the tool cannot read, or a tree it cannot build"""


# ---------------------------------------------------------------- the tree


@dataclass
class Node:
    """An element, a text run or other markup, with its place in the source"""

    tag: str  # "#text" for text, "#other" for a comment or a declaration
    start: int
    end: int = -1
    inner_start: int = -1
    inner_end: int = -1
    attrs: dict[str, str] = field(default_factory=dict)
    children: list["Node"] = field(default_factory=list)


class TreeBuilder(HTMLParser):
    """A page as a tree of nodes that know their offsets in the source"""

    def __init__(self, source: str) -> None:
        super().__init__(convert_charrefs=False)
        self.source = source
        self.root = Node("#root", 0, len(source), 0, len(source))
        self.stack = [self.root]
        self._lines = [0]
        for match in re.finditer("\n", source):
            self._lines.append(match.end())
        self._text: Node | None = None

    def _offset(self) -> int:
        line, column = self.getpos()
        return self._lines[line - 1] + column

    def _close_text(self, at: int) -> None:
        if self._text is not None:
            self._text.end = self._text.inner_end = at
            self._text = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        start = self._offset()
        self._close_text(start)
        raw = self.get_starttag_text() or ""
        node = Node(tag, start, inner_start=start + len(raw))
        node.attrs = {name: value or "" for name, value in attrs}
        self.stack[-1].children.append(node)
        if tag in VOID_TAGS:
            node.end = node.inner_end = node.inner_start
        else:
            self.stack.append(node)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        start = self._offset()
        self._close_text(start)
        raw = self.get_starttag_text() or ""
        node = Node(tag, start, start + len(raw), start + len(raw), start + len(raw))
        node.attrs = {name: value or "" for name, value in attrs}
        self.stack[-1].children.append(node)

    def handle_endtag(self, tag: str) -> None:
        start = self._offset()
        self._close_text(start)
        if tag in VOID_TAGS:
            return
        open_tags = [node.tag for node in self.stack[1:]]
        if tag not in open_tags:
            line = self.getpos()[0]
            raise I18nError(f"line {line}: </{tag}> closes no open element")
        while True:
            node = self.stack.pop()
            if node.tag != tag:
                line = self.getpos()[0]
                raise I18nError(f"line {line}: <{node.tag}> is not closed")
            node.inner_end = start
            node.end = self.source.index(">", start) + 1
            return

    def _text_at(self) -> None:
        if self._text is None:
            self._text = Node("#text", self._offset())
            self.stack[-1].children.append(self._text)

    def handle_data(self, data: str) -> None:
        self._text_at()

    def handle_entityref(self, name: str) -> None:
        self._text_at()

    def handle_charref(self, name: str) -> None:
        self._text_at()

    def _other(self) -> None:
        start = self._offset()
        self._close_text(start)
        self.stack[-1].children.append(Node("#other", start))

    def handle_comment(self, data: str) -> None:
        self._other()

    def handle_decl(self, decl: str) -> None:
        self._other()

    def close(self) -> None:
        super().close()
        self._close_text(len(self.source))
        if len(self.stack) > 1:
            raise I18nError(f"<{self.stack[-1].tag}> is not closed")


def tree(source: str) -> Node:
    builder = TreeBuilder(source)
    builder.feed(source)
    builder.close()
    return builder.root


# ---------------------------------------------------------------- messages


@dataclass(frozen=True)
class Unit:
    """One message in a page: the span of source it replaces, and its text"""

    start: int
    end: int
    msgid: str


def normalize(raw: str) -> str:
    return SPACE.sub(" ", raw).strip()


def is_prose(raw: str) -> bool:
    """Whether a message has words in it, outside code"""
    text = html.unescape(TAG.sub(" ", OPAQUE_CONTENT.sub(" ", raw)))
    return bool(LETTER.search(text))


def strip_markers(source: str) -> str:
    """The page without the parts this tool adds, as an author keeps it"""
    return MARKER.sub("", source)


def units(source: str) -> list[Unit]:
    """The messages of a page, in source order"""
    found: list[Unit] = []
    _container(tree(source), source, found)
    return sorted(found, key=lambda unit: unit.start)


def _is_inline(node: Node) -> bool:
    return node.tag == "#text" or (
        node.tag in INLINE_TAGS and node.attrs.get("translate") != "no"
    )


def _container(node: Node, source: str, found: list[Unit]) -> None:
    run: list[Node] = []
    for child in node.children + [Node("#end", -1)]:
        if child.tag != "#end" and _is_inline(child):
            run.append(child)
            continue
        if run:
            _run(run, source, found)
            run = []
        if child.tag in ("#end", "#other"):
            continue
        _element(child, source, found)


def _element(node: Node, source: str, found: list[Unit]) -> None:
    found.extend(_attribute_units(node, source))
    if node.tag in SKIP_TAGS or node.attrs.get("translate") == "no":
        return
    if node.tag in OPAQUE_TAGS:
        return
    _container(node, source, found)


def _run(run: list[Node], source: str, found: list[Unit]) -> None:
    has_text = any(
        child.tag == "#text" and source[child.start:child.end].strip()
        for child in run
    )
    if not has_text:
        for child in run:
            if child.tag != "#text":
                _element(child, source, found)
        return
    start, end = run[0].start, run[-1].end
    raw = source[start:end]
    start += len(raw) - len(raw.lstrip())
    end -= len(raw) - len(raw.rstrip())
    raw = source[start:end]
    if is_prose(raw):
        found.append(Unit(start, end, normalize(raw)))


def _attribute_units(node: Node, source: str) -> list[Unit]:
    names = [
        name for name in node.attrs
        if name in COPY_ATTRS or name.startswith(COPY_ATTR_PREFIX)
    ]
    if node.tag == "meta":
        key = (node.attrs.get("name") or node.attrs.get("property") or "").lower()
        if key in COPY_META:
            names.append("content")
    found = []
    for name in names:
        span = attribute_span(source, node, name)
        raw = source[span[0]:span[1]]
        if is_prose(raw):
            found.append(Unit(span[0], span[1], normalize(raw)))
    return found


def attribute_span(source: str, node: Node, name: str) -> tuple[int, int]:
    """Where the value of an attribute of `node` is in the source"""
    start_tag = source[node.start:node.inner_start]
    match = re.search(
        r"\s" + re.escape(name) + r"""\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>"']+))""",
        start_tag, re.IGNORECASE,
    )
    if match is None:
        raise I18nError(f"<{node.tag}> has no value for {name}")
    group = next(index for index in (1, 2, 3) if match.group(index) is not None)
    return node.start + match.start(group), node.start + match.end(group)


# ---------------------------------------------------------------- PO files


@dataclass
class Entry:
    msgid: str
    msgstr: str = ""
    references: list[str] = field(default_factory=list)
    fuzzy: bool = False


@dataclass
class Catalog:
    header: str
    entries: dict[str, Entry]

    def translation(self, msgid: str) -> str | None:
        entry = self.entries.get(msgid)
        if entry is None or entry.fuzzy or not entry.msgstr:
            return None
        return entry.msgstr

    def untranslated(self) -> int:
        return sum(1 for entry in self.entries.values() if not entry.msgstr)

    def fuzzy(self) -> int:
        return sum(1 for entry in self.entries.values() if entry.fuzzy)


ESCAPES = {"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}


def unquote(text: str) -> str:
    body = text.strip()
    if len(body) < 2 or body[0] != '"' or body[-1] != '"':
        raise I18nError(f"not a quoted PO string: {text!r}")
    return re.sub(r"\\(.)", lambda m: ESCAPES.get(m.group(1), m.group(1)), body[1:-1])


def quote(text: str) -> str:
    escaped = (
        text.replace("\\", "\\\\").replace('"', '\\"')
        .replace("\n", "\\n").replace("\t", "\\t")
    )
    return f'"{escaped}"'


def parse_po(text: str) -> Catalog:
    """A PO file: its header and its entries; obsolete entries are left out"""
    header = ""
    entries: dict[str, Entry] = {}
    for block in re.split(r"\n\s*\n", text.strip()):
        entry = _parse_block(block)
        if entry is None:
            continue
        if entry.msgid == "":
            header = entry.msgstr
        else:
            entries[entry.msgid] = entry
    return Catalog(header, entries)


def _parse_block(block: str) -> Entry | None:
    fields: dict[str, str] = {}
    references: list[str] = []
    fuzzy = False
    current = ""
    for line in block.splitlines():
        line = line.strip()
        if line.startswith("#,"):
            fuzzy = fuzzy or "fuzzy" in line[2:].replace(",", " ").split()
        elif line.startswith("#:"):
            references.extend(line[2:].split())
        elif line.startswith("#") or not line:
            continue
        elif line.startswith('"'):
            fields[current] += unquote(line)
        else:
            current, _, rest = line.partition(" ")
            fields[current] = unquote(rest)
    if "msgid" not in fields:
        return None
    return Entry(fields["msgid"], fields.get("msgstr", ""), references, fuzzy)


def po_header(language: Language | None) -> str:
    lines = [
        "Project-Id-Version: keellinux.org",
        "Report-Msgid-Bugs-To: https://git.pop.coop/Keel-Linux/keel-linux.github.io/issues",
        "Last-Translator: Keel Linux translators",
        "Language-Team: Keel Linux translators",
    ]
    if language is not None:
        lines.append(f"Language: {language.po}")
    lines += [
        "MIME-Version: 1.0",
        "Content-Type: text/plain; charset=UTF-8",
        "Content-Transfer-Encoding: 8bit",
    ]
    return "".join(line + "\n" for line in lines)


def format_po(header: str, entries: list[Entry], comment: str) -> str:
    out = [comment, 'msgid ""', 'msgstr ""']
    out += [quote(line + "\n") for line in header.splitlines()]
    for entry in entries:
        out.append("")
        if entry.references:
            out.append("#: " + " ".join(entry.references))
        if entry.fuzzy:
            out.append("#, fuzzy")
        out.append("msgid " + quote(entry.msgid))
        out.append("msgstr " + quote(entry.msgstr))
    return "\n".join(out) + "\n"


TEMPLATE_COMMENT = (
    "# The copy of keellinux.org, from the English pages.\n"
    f"# Made by {TOOL} extract; do not edit. Translate in po/LANG.po."
)


def po_comment(language: Language) -> str:
    return (
        f"# {language.name} translation of keellinux.org.\n"
        "# Copy the inline markup, the code and the links of each message as\n"
        "# they are, and translate the text around them."
    )


def template(pages: dict[str, str]) -> list[Entry]:
    """The messages of all English pages, the tool's own messages first"""
    entries: dict[str, Entry] = {
        msgid: Entry(msgid, references=[TOOL]) for msgid in UI_MESSAGES
    }
    for path in sorted(pages):
        source = strip_markers(pages[path])
        try:
            found = units(source)
        except I18nError as error:
            raise I18nError(f"{path}: {error}") from error
        for unit in found:
            line = source.count("\n", 0, unit.start) + 1
            entry = entries.setdefault(unit.msgid, Entry(unit.msgid))
            entry.references.append(f"{path}:{line}")
    return list(entries.values())


def merge(catalog: Catalog | None, entries: list[Entry]) -> list[Entry]:
    """The template's entries with the translations a catalog already has"""
    merged = []
    for entry in entries:
        old = catalog.entries.get(entry.msgid) if catalog else None
        merged.append(Entry(
            entry.msgid,
            old.msgstr if old else "",
            list(entry.references),
            old.fuzzy if old else False,
        ))
    return merged


# ---------------------------------------------------------------- markup


def markup(text: str) -> list[str]:
    """The tags, the code and the escaped angle brackets of a message

    A translation keeps them all. An escaped ampersand is not kept: a
    translation may say "and" in its own words.
    """
    kept = [match.group(0) for match in OPAQUE_CONTENT.finditer(text)]
    rest = OPAQUE_CONTENT.sub(" ", text)
    kept += TAG.findall(rest)
    kept += [
        entity for entity in re.findall(r"&#?\w+;", TAG.sub(" ", rest))
        if html.unescape(entity) in "<>"
    ]
    return sorted(kept)


def check_catalog(name: str, catalog: Catalog) -> list[str]:
    findings = []
    for entry in catalog.entries.values():
        if entry.msgstr and markup(entry.msgstr) != markup(entry.msgid):
            findings.append(
                f"{name}: the translation of {entry.msgid[:60]!r} changes its markup"
            )
    return findings


# ---------------------------------------------------------------- pages


def page_url(language: Language, path: str) -> str:
    """The absolute URL of a page in a language"""
    prefix = f"/{language.path}" if language.path else ""
    name = "" if path == "index.html" else path
    return f"{SITE_ORIGIN}{prefix}/{name}"


def relative(source: Language, target: Language, path: str) -> str:
    """The link from a page in one language to the same page in another"""
    up = "../" if source.path else ""
    down = f"{target.path}/" if target.path else ""
    return f"{up}{down}{path}"


def alternates(path: str) -> str:
    links = [
        f'<link rel="alternate" hreflang="{language.tag}" href="{page_url(language, path)}">'
        for language in ALL_LANGUAGES
    ]
    links.append(
        f'<link rel="alternate" hreflang="x-default" href="{page_url(ENGLISH, path)}">'
    )
    body = "\n  ".join(links)
    return f"\n  <!-- i18n:alternates -->\n  {body}\n  <!-- /i18n:alternates -->"


GLOBE = (
    '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false">'
    '<circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="2"/>'
    '<path d="M3 12h18M12 3c2.5 2.6 3.8 5.6 3.8 9s-1.3 6.4-3.8 9c-2.5-2.6-3.8-5.6-3.8-9'
    's1.3-6.4 3.8-9z" fill="none" stroke="currentColor" stroke-width="2"/></svg>'
)


def language_menu(language: Language, path: str, label: str, indent: str) -> str:
    items = []
    for other in ALL_LANGUAGES:
        current = ' aria-current="page"' if other == language else ""
        items.append(
            f'<li><a href="{relative(language, other, path)}" hreflang="{other.tag}"'
            f' lang="{other.tag}"{current}>{other.name}</a></li>'
        )
    short = language.tag.split("-")[0].upper() if language.path != "zh-cn" else "中文"
    lines = [
        "<!-- i18n:menu -->",
        f'<details class="lang-menu">',
        f'  <summary class="icon-btn" aria-label="{label}: {language.name}" title="{label}">'
        f"{GLOBE}<span>{short}</span></summary>",
        f'  <ul aria-label="{label}">',
        *[f"    {item}" for item in items],
        "  </ul>",
        "</details>",
        "<!-- /i18n:menu -->",
    ]
    return "\n" + "\n".join(indent + line for line in lines)


def notice(language: Language, path: str, text: str) -> str:
    english = relative(language, ENGLISH, path)
    body = text.replace("{english}", english)
    return (
        "\n    <!-- i18n:notice -->\n"
        f'    <aside class="i18n-notice" id="translation-notice" role="note">'
        f'<div class="wrap"><p>{body}</p></div></aside>\n'
        "    <!-- /i18n:notice -->"
    )


def translate(source: str, catalog: Catalog | None) -> str:
    """The page with each message replaced by its translation, if it has one"""
    out = source
    for unit in reversed(units(source)):
        text = catalog.translation(unit.msgid) if catalog else None
        if text is not None:
            out = out[:unit.start] + text + out[unit.end:]
    return out


def relocate(source: str, language: Language, path: str) -> str:
    """The references of a page moved one directory down, under its language"""
    edits: list[tuple[int, int, str]] = []
    _relocate(tree(source), source, language, path, edits)
    out = source
    for start, end, value in sorted(edits, reverse=True):
        out = out[:start] + value + out[end:]
    return out


def _relocate(
    node: Node, source: str, language: Language, path: str,
    edits: list[tuple[int, int, str]],
) -> None:
    for child in node.children:
        if child.tag.startswith("#"):
            continue
        for tag, key, value in SELF_REFERENCES:
            if child.tag == tag and child.attrs.get(key) == value:
                name = "href" if tag == "link" else "content"
                start, end = attribute_span(source, child, name)
                edits.append((start, end, page_url(language, path)))
        for name in REFERENCE_ATTRS:
            if name in child.attrs and _moves(child.attrs[name]):
                start, end = attribute_span(source, child, name)
                edits.append((start, end, "../" + source[start:end]))
        _relocate(child, source, language, path, edits)


def _moves(reference: str) -> bool:
    """Whether a reference names a file of the site root, not a sibling page"""
    if not reference or reference.startswith(("#", "/", "mailto:", "data:")):
        return False
    if "//" in reference.split("?")[0]:
        return False
    target = reference.split("#")[0].split("?")[0]
    return not target.endswith(".html")


def _insert_after(source: str, pattern: str, block: str, what: str) -> str:
    match = re.search(pattern, source)
    if match is None:
        raise I18nError(f"the page has no {what}")
    return source[:match.end()] + block + source[match.end():]


def set_language(source: str, language: Language) -> str:
    direction = ' dir="rtl"' if language.rtl else ""
    return re.sub(
        r"<html\b[^>]*>", f'<html lang="{language.tag}"{direction}>', source, count=1
    )


def localize(
    source: str, path: str, language: Language, catalog: Catalog | None,
    reviewed: bool,
) -> str:
    """One page in one language, from its English source"""
    source = strip_markers(source)
    ui = {
        msgid: (catalog.translation(msgid) if catalog else None) or msgid
        for msgid in UI_MESSAGES
    }
    if language.path:
        source = relocate(translate(source, catalog), language, path)
    source = set_language(source, language)
    source = _insert_after(
        source, r'<link rel="canonical"[^>]*>', alternates(path), "canonical link"
    )
    match = re.search(r'\n([ \t]*)<button class="icon-btn" id="theme-toggle"', source)
    if match is None:
        raise I18nError(f"{path}: the page has no theme button")
    menu = language_menu(language, path, ui[UI_LANGUAGE], match.group(1))
    source = source[:match.start()] + menu + source[match.start():]
    if language.path and not reviewed:
        source = _insert_after(
            source, r"<main\b[^>]*>", notice(language, path, ui[UI_NOTICE]), "main"
        )
    return source


def build(
    pages: dict[str, str], catalogs: dict[str, Catalog], reviewed: set[str]
) -> dict[str, str]:
    """Every page of every language, from the English pages, as {path: text}"""
    out: dict[str, str] = {}
    for path, source in sorted(pages.items()):
        try:
            out[path] = localize(source, path, ENGLISH, None, True)
            for language in LANGUAGES:
                out[f"{language.path}/{path}"] = localize(
                    source, path, language, catalogs.get(language.po),
                    language.po in reviewed,
                )
        except I18nError as error:
            raise I18nError(f"{path}: {error}") from error
    return out


def parse_reviewed(text: str) -> set[str]:
    """The languages signed off by a reviewer: the first word of each line"""
    return {
        line.split()[0] for line in text.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }


# ---------------------------------------------------------------- the tree on disk


def _read(path: str) -> str:
    with open(path, encoding="utf-8") as fob:
        return fob.read()


def _write(path: str, text: str) -> None:
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as fob:
        fob.write(text)


def english_pages(root: str) -> dict[str, str]:
    return {
        name: _read(os.path.join(root, name))
        for name in sorted(os.listdir(root)) if name.endswith(".html")
    }


def read_catalogs(root: str) -> dict[str, Catalog]:
    catalogs = {}
    for language in LANGUAGES:
        path = os.path.join(root, PO_DIR, f"{language.po}.po")
        if os.path.exists(path):
            catalogs[language.po] = parse_po(_read(path))
    return catalogs


def read_reviewed(root: str) -> set[str]:
    path = os.path.join(root, PO_DIR, REVIEWED)
    return parse_reviewed(_read(path)) if os.path.exists(path) else set()


def extracted(root: str) -> dict[str, str]:
    """The template and every PO file as the extract command writes them"""
    entries = template(english_pages(root))
    catalogs = read_catalogs(root)
    files = {
        os.path.join(PO_DIR, TEMPLATE): format_po(po_header(None), entries, TEMPLATE_COMMENT)
    }
    for language in LANGUAGES:
        catalog = catalogs.get(language.po)
        header = catalog.header if catalog and catalog.header else po_header(language)
        files[os.path.join(PO_DIR, f"{language.po}.po")] = format_po(
            header, merge(catalog, entries), po_comment(language)
        )
    return files


def built(root: str) -> dict[str, str]:
    return build(english_pages(root), read_catalogs(root), read_reviewed(root))


def check_tree(root: str) -> list[str]:
    """Findings for the translation files and the made pages of a tree"""
    try:
        want = extracted(root)
        pages = built(root)
    except I18nError as error:
        return [str(error)]
    findings = []
    template_path = os.path.join(PO_DIR, TEMPLATE)
    full = os.path.join(root, template_path)
    if not os.path.exists(full) or _read(full) != want[template_path]:
        findings.append(f"{template_path}: not up to date; run {TOOL} extract")
    template_ids = set(parse_po(want[template_path]).entries)
    catalogs = read_catalogs(root)
    for language in LANGUAGES:
        name = os.path.join(PO_DIR, f"{language.po}.po")
        catalog = catalogs.get(language.po)
        if catalog is None:
            findings.append(f"{name}: missing; run {TOOL} extract")
            continue
        if set(catalog.entries) != template_ids:
            findings.append(
                f"{name}: its messages are not the template's; run {TOOL} extract"
            )
        findings.extend(check_catalog(name, catalog))
    for path, text in sorted(pages.items()):
        full = os.path.join(root, path)
        if not os.path.exists(full) or _read(full) != text:
            findings.append(f"{path}: not up to date; run {TOOL} build")
    return findings


def main(argv: list[str]) -> int:
    command = argv[1] if len(argv) > 1 else ""
    root = argv[2] if len(argv) > 2 else "."
    if command in ("extract", "build"):
        try:
            files = extracted(root) if command == "extract" else built(root)
        except I18nError as error:
            print(error, file=sys.stderr)
            return 1
    elif command == "check":
        findings = check_tree(root)
        for finding in findings:
            print(finding)
        return 1 if findings else 0
    else:
        print(f"usage: {TOOL} extract|build|check [ROOT]", file=sys.stderr)
        return 2
    for path, text in files.items():
        _write(os.path.join(root, path), text)
    print(f"{len(files)} files written", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

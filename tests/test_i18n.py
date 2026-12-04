# Copyright (c) 2026 KeelLinux maintainers
"""The translated pages: what is a message, the PO files, and the made pages

Each rule is stated on the smallest page that shows it. The last tests run
the tool over the repository it lives in, which is what the gate does: the
committed pages must be the pages the tool makes.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from os.path import abspath, dirname, join

ROOT = dirname(dirname(abspath(__file__)))
sys.path.insert(0, join(ROOT, "tools"))

import i18n  # noqa: E402
import sitecheck  # noqa: E402

PT = next(language for language in i18n.LANGUAGES if language.po == "pt_BR")
AR = next(language for language in i18n.LANGUAGES if language.po == "ar")

SOURCE = (
    '<!DOCTYPE html>\n<html lang="en">\n<head>\n  <title>Keel</title>\n'
    '  <link rel="canonical" href="https://keellinux.org/x.html">\n'
    '  <meta name="description" content="A page">\n'
    '  <meta property="og:url" content="https://keellinux.org/x.html">\n'
    '  <link rel="stylesheet" href="style.css?v=1">\n'
    "</head>\n<body>\n<header>\n"
    '  <nav><ul><li><a href="x.html">Home</a></li></ul></nav>\n'
    '  <button class="icon-btn" id="theme-toggle" aria-label="Switch theme"></button>\n'
    '</header>\n<main id="main">\n'
    "  <h1>Hello <code>keel diff</code> world</h1>\n"
    '  <p>Text with <a href="https://example.org/">a link</a> &amp; more.</p>\n'
    "  <pre>keel diff</pre>\n"
    '  <img src="a.png" alt="A picture">\n'
    '  <p><a href="#top">Top</a> <a href="/apps/core/">Core</a>'
    ' <a href="apps/web/">Web</a> <a href="mailto:x@example.org">Mail</a></p>\n'
    "</main>\n</body>\n</html>\n"
)


def msgids(source: str) -> list[str]:
    return [unit.msgid for unit in i18n.units(source)]


def catalog(translations: dict[str, str]) -> i18n.Catalog:
    return i18n.Catalog(
        "", {key: i18n.Entry(key, value) for key, value in translations.items()}
    )


class TestMessages(unittest.TestCase):
    def test_the_messages_of_a_page(self):
        self.assertEqual(
            msgids(SOURCE),
            [
                "Keel", "A page", "Home", "Switch theme",
                "Hello <code>keel diff</code> world",
                'Text with <a href="https://example.org/">a link</a> &amp; more.',
                "A picture", "Top", "Core", "Web", "Mail",
            ],
        )

    def test_a_run_wraps_across_lines_as_one_message(self):
        self.assertEqual(msgids("<p>one\n   two</p>"), ["one two"])

    def test_code_alone_is_not_a_message(self):
        self.assertEqual(msgids("<li><code>keel diff</code></li>"), [])
        self.assertEqual(msgids("<li><code>a</code>, <code>b</code></li>"), [])

    def test_numbers_alone_are_not_a_message(self):
        self.assertEqual(msgids("<td>19.0-16</td>"), [])

    def test_skipped_elements_keep_their_text(self):
        source = (
            '<div><pre aria-label="Some commands">ls</pre><script>var a = "b";</script>'
            '<svg><text>label</text></svg><p translate="no">Keel</p>'
            '<span translate="no">x</span><style>p{}</style></div>'
        )
        self.assertEqual(msgids(source), ["Some commands"])

    def test_a_block_child_splits_the_runs(self):
        self.assertEqual(
            msgids("<li>one <!-- c --><ul><li>two</li></ul> three</li>"),
            ["one", "two", "three"],
        )

    def test_copy_attributes_and_meta(self):
        source = (
            '<meta property="og:title" content="Title">'
            '<meta property="og:site_name" content="Keel Linux">'
            "<button title='Hover' data-label-open=Open></button><img alt=\"\">"
        )
        self.assertEqual(msgids(source), ["Title", "Hover", "Open"])

    def test_markers_are_not_part_of_the_source(self):
        source = "<p>a</p>\n  <!-- i18n:menu -->\n<p>b</p>\n<!-- /i18n:menu --><p>c</p>"
        self.assertEqual(i18n.strip_markers(source), "<p>a</p><p>c</p>")


class TestTree(unittest.TestCase):
    def test_an_unclosed_element_is_an_error(self):
        with self.assertRaisesRegex(i18n.I18nError, "<div> is not closed"):
            i18n.tree("<div><p>x</p>")

    def test_an_end_tag_that_closes_nothing_is_an_error(self):
        with self.assertRaisesRegex(i18n.I18nError, "closes no open element"):
            i18n.tree("<p>x</p></div>")

    def test_an_end_tag_that_skips_an_element_is_an_error(self):
        with self.assertRaisesRegex(i18n.I18nError, "<span> is not closed"):
            i18n.tree("<p><span>x</p>")

    def test_a_void_end_tag_is_ignored(self):
        root = i18n.tree("<p>a<br></br>b</p>")
        self.assertEqual(root.children[0].tag, "p")

    def test_an_attribute_without_a_value_is_an_error(self):
        node = i18n.Node("p", 0, inner_start=3)
        with self.assertRaises(i18n.I18nError):
            i18n.attribute_span("<p>", node, "title")


class TestPo(unittest.TestCase):
    def test_a_catalog_reads_back_what_it_writes(self):
        entries = [
            i18n.Entry('say "hi"\\\t', "oi", ["x.html:1"]),
            i18n.Entry("two", "", [], fuzzy=True),
        ]
        text = i18n.format_po(i18n.po_header(PT), entries, "# c")
        read = i18n.parse_po(text)
        self.assertIn("Language: pt_BR\n", read.header)
        self.assertEqual(read.entries['say "hi"\\\t'].msgstr, "oi")
        self.assertEqual(read.entries['say "hi"\\\t'].references, ["x.html:1"])
        self.assertTrue(read.entries["two"].fuzzy)
        self.assertEqual((read.untranslated(), read.fuzzy()), (1, 1))

    def test_wrapped_strings_and_obsolete_entries(self):
        text = (
            'msgid ""\nmsgstr ""\n"Language: fr\\n"\n\n'
            "#, fuzzy, c-format\n#| msgid \"old\"\n"
            'msgid ""\n"long "\n"text"\nmsgstr "longue"\n\n'
            '#~ msgid "gone"\n#~ msgstr "parti"\n'
        )
        read = i18n.parse_po(text)
        self.assertEqual(list(read.entries), ["long text"])
        self.assertTrue(read.entries["long text"].fuzzy)
        self.assertIsNone(read.translation("long text"))
        self.assertIsNone(read.translation("absent"))

    def test_a_bad_string_is_an_error(self):
        with self.assertRaises(i18n.I18nError):
            i18n.parse_po("msgid x\n")

    def test_merge_keeps_the_translations_of_messages_still_there(self):
        old = catalog({"a": "A", "gone": "G"})
        merged = i18n.merge(old, [i18n.Entry("a", references=["p:1"]), i18n.Entry("b")])
        self.assertEqual([(e.msgid, e.msgstr) for e in merged], [("a", "A"), ("b", "")])
        self.assertEqual([e.msgstr for e in i18n.merge(None, merged)], ["", ""])

    def test_the_template_lists_each_message_once_with_its_places(self):
        entries = i18n.template({"a.html": "<p>x</p>\n<p>x</p>", "b.html": "<p>x</p>"})
        self.assertEqual(entries[0].msgid, i18n.UI_LANGUAGE)
        self.assertEqual(entries[-1].references, ["a.html:1", "a.html:2", "b.html:1"])

    def test_a_translation_keeps_the_markup(self):
        msgid = '<a href="x">a</a> <code>ls</code> &lt;name&gt; &amp;'
        good = catalog({msgid: 'x e &lt;name&gt; <code>ls</code> <a href="x">b</a>'})
        self.assertEqual(i18n.check_catalog("pt", good), [])
        for bad in (
            '<a href="y">b</a> <code>ls</code> &lt;name&gt;',
            '<a href="x">b</a> <code>dir</code> &lt;name&gt;',
            '<a href="x">b</a> <code>ls</code> nome',
        ):
            broken = catalog({msgid: bad})
            self.assertEqual(len(i18n.check_catalog("pt", broken)), 1, bad)

    def test_the_reviewed_languages(self):
        self.assertEqual(i18n.parse_reviewed("# c\n\npt_BR https://x/1\n  es\n"), {"pt_BR", "es"})


class TestPages(unittest.TestCase):
    def test_the_english_page_gets_alternates_and_the_menu(self):
        out = i18n.localize(SOURCE, "x.html", i18n.ENGLISH, None, True)
        self.assertIn('hreflang="ar" href="https://keellinux.org/ar/x.html"', out)
        self.assertIn('hreflang="x-default" href="https://keellinux.org/x.html"', out)
        self.assertIn('<a href="pt-br/x.html" hreflang="pt-BR" lang="pt-BR">', out)
        self.assertNotIn("translation-notice", out)
        self.assertEqual(i18n.localize(out, "x.html", i18n.ENGLISH, None, True), out)

    def test_a_translated_page(self):
        texts = {"Home": "Início", i18n.UI_LANGUAGE: "Idioma",
                 i18n.UI_NOTICE: 'Aviso. <a href="{english}" hreflang="en">Inglês</a>.'}
        out = i18n.localize(SOURCE, "x.html", PT, catalog(texts), False)
        self.assertIn('<html lang="pt-BR">', out)
        self.assertIn('<a href="x.html">Início</a>', out)
        self.assertIn('href="../style.css?v=1"', out)
        self.assertIn('src="../a.png"', out)
        self.assertIn('href="https://keellinux.org/pt-br/x.html">', out)
        self.assertIn('content="https://keellinux.org/pt-br/x.html"', out)
        for kept in ('href="#top"', 'href="/apps/core/"', 'href="../apps/web/"',
                     'href="mailto:x@example.org"', 'href="https://example.org/"'):
            self.assertIn(kept, out)
        self.assertIn('Aviso. <a href="../x.html" hreflang="en">Inglês</a>.', out)
        self.assertIn('aria-label="Idioma: Português (Brasil)"', out)

    def test_a_reviewed_language_has_no_notice_and_arabic_is_right_to_left(self):
        out = i18n.localize(SOURCE, "index.html", AR, None, True)
        self.assertIn('<html lang="ar" dir="rtl">', out)
        self.assertIn('href="https://keellinux.org/ar/"', out)
        self.assertNotIn("translation-notice", out)

    def test_the_chinese_menu_shows_its_own_name(self):
        zh = next(language for language in i18n.LANGUAGES if language.path == "zh-cn")
        self.assertIn("<span>中文</span>", i18n.localize(SOURCE, "x.html", zh, None, True))

    def test_a_page_without_its_anchors_is_an_error(self):
        for anchor in ('<link rel="canonical"', 'id="theme-toggle"', "<main"):
            broken = SOURCE.replace(anchor, "<!-- -->" if anchor == "<main" else "<x")
            if anchor == "<main":
                broken = SOURCE.replace('<main id="main">', "<div>").replace("</main>", "</div>")
            with self.assertRaises(i18n.I18nError, msg=anchor):
                i18n.build({"x.html": broken}, {}, set())

    def test_build_makes_every_language(self):
        out = i18n.build({"x.html": SOURCE}, {}, {"pt_BR"})
        self.assertEqual(len(out), 1 + len(i18n.LANGUAGES))
        self.assertNotIn("translation-notice", out["pt-br/x.html"])
        self.assertIn("translation-notice", out["es/x.html"])


class TestTreeOnDisk(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        with open(join(self.root, "x.html"), "w", encoding="utf-8") as fob:
            fob.write(SOURCE)

    def tearDown(self):
        self.tmp.cleanup()

    def run_tool(self, command):
        return i18n.main(["i18n", command, self.root])

    def test_extract_build_check(self):
        self.assertEqual(self.run_tool("check"), 1)
        self.assertEqual(self.run_tool("extract"), 0)
        self.assertEqual(self.run_tool("build"), 0)
        self.assertEqual(self.run_tool("check"), 0)
        self.assertEqual(sitecheck.main(["sitecheck", self.root]), 1)  # a.png is missing

    def test_a_changed_page_is_reported(self):
        self.run_tool("extract")
        self.run_tool("build")
        with open(join(self.root, "fr", "x.html"), "a", encoding="utf-8") as fob:
            fob.write("\n")
        self.assertEqual(i18n.check_tree(self.root), [f"fr/x.html: not up to date; run {i18n.TOOL} build"])

    def test_a_po_file_out_of_step_is_reported(self):
        self.run_tool("extract")
        self.run_tool("build")
        os.remove(join(self.root, "po", "ru.po"))
        with open(join(self.root, "po", "es.po"), "a", encoding="utf-8") as fob:
            fob.write('\nmsgid "extra"\nmsgstr "<b>x</b>"\n')
        findings = i18n.check_tree(self.root)
        self.assertIn(f"po/ru.po: missing; run {i18n.TOOL} extract", findings)
        self.assertIn(f"po/es.po: its messages are not the template's; run {i18n.TOOL} extract", findings)
        self.assertEqual(len([f for f in findings if "changes its markup" in f]), 1)

    def test_extract_keeps_a_header_and_translations(self):
        self.run_tool("extract")
        path = join(self.root, "po", "fr.po")
        with open(path, encoding="utf-8") as fob:
            text = fob.read()
        text = text.replace('msgid "Home"\nmsgstr ""', 'msgid "Home"\nmsgstr "Accueil"')
        text = text.replace("Language: fr\\n", "Language: fr\\n\"\n\"PO-Revision-Date: 2026-12-04\\n")
        with open(path, "w", encoding="utf-8") as fob:
            fob.write(text)
        self.run_tool("extract")
        read = i18n.read_catalogs(self.root)["fr"]
        self.assertEqual(read.translation("Home"), "Accueil")
        self.assertIn("PO-Revision-Date", read.header)

    def test_a_page_the_tool_cannot_read_is_a_finding(self):
        self.run_tool("extract")
        with open(join(self.root, "x.html"), "w", encoding="utf-8") as fob:
            fob.write("<div>")
        self.assertEqual(i18n.check_tree(self.root), ["x.html: <div> is not closed"])
        self.assertEqual(self.run_tool("build"), 1)

    def test_a_usage_error(self):
        self.assertEqual(i18n.main(["i18n"]), 2)

    def test_the_reviewed_file_is_read(self):
        os.makedirs(join(self.root, "po"))
        with open(join(self.root, "po", "REVIEWED"), "w", encoding="utf-8") as fob:
            fob.write("es https://example.org/1\n")
        self.assertEqual(i18n.read_reviewed(self.root), {"es"})
        self.assertEqual(sitecheck.read_languages(self.root), ({}, {"es"}))


class TestRepository(unittest.TestCase):
    def test_the_committed_pages_are_the_pages_the_tool_makes(self):
        self.assertEqual(i18n.check_tree(ROOT), [])

    def test_the_script_runs_as_a_program(self):
        out = subprocess.run(
            [sys.executable, join(ROOT, "tools", "i18n.py"), "check", ROOT],
            capture_output=True, text=True,
        )
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)

    def test_the_po_files_pass_msgfmt(self):
        import shutil

        if shutil.which("msgfmt") is None:
            self.skipTest("msgfmt is not installed")
        for language in i18n.LANGUAGES:
            path = join(ROOT, "po", f"{language.po}.po")
            out = subprocess.run(
                ["msgfmt", "--check", "-o", os.devnull, path],
                capture_output=True, text=True,
            )
            self.assertEqual(out.returncode, 0, out.stderr)


if __name__ == "__main__":
    unittest.main()

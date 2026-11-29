import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import quarterdeck  # noqa: E402

render = quarterdeck.message_text_html


class MessageFormatTests(unittest.TestCase):
    def test_paragraphs_split_on_blank_lines(self):
        self.assertEqual(render("One.\n\nTwo."), '<div class="record rich"><p>One.</p><p>Two.</p></div>')

    def test_bullets_and_numbers(self):
        out = render("- a\n* b\n\n1. c\n2. d")
        self.assertIn("<ul><li>a</li><li>b</li></ul>", out)
        self.assertIn("<ol><li>c</li><li>d</li></ol>", out)

    def test_list_directly_after_a_line_of_text(self):
        self.assertIn("<p>Intro:</p><ul><li>a</li></ul>", render("Intro:\n- a"))

    def test_bold_lead_word(self):
        self.assertIn("<li><strong>Yes</strong> do it</li>", render("- **Yes** do it"))

    def test_bare_urls_link(self):
        out = render("See https://example.com/a.\n\nDone")
        self.assertIn('<a href="https://example.com/a" target="_blank" rel="noopener noreferrer">', out)

    def test_html_is_escaped(self):
        out = render("<script>x</script> **<b>y</b>**\n\n- <img src=x onerror=y>\n\n# not a heading")
        self.assertNotIn("<script", out)
        self.assertNotIn("<img", out)
        self.assertNotIn("<h1", out)
        self.assertIn("&lt;script&gt;", out)
        self.assertIn("# not a heading", out)

    def test_plain_message_renders_as_before(self):
        self.assertEqual(render("Line one\nLine two"), '<p class="record">Line one\nLine two</p>')
        self.assertEqual(render("Merge"), '<p class="record">Merge</p>')

    def test_unmatched_markers_stay_plain(self):
        self.assertEqual(render("2 ** 3 and **open"), '<p class="record">2 ** 3 and **open</p>')
        self.assertEqual(render("-not a bullet"), '<p class="record">-not a bullet</p>')

    def test_item_continuation_line(self):
        self.assertIn("<li>a\nmore</li>", render("- a\n  more\n- b"))

    def test_numbered_list_continues_across_blank_lines(self):
        out = render("Questions:\n\n1. a\n\n2. b\n\n3. c")
        self.assertEqual(out, '<div class="record rich"><p>Questions:</p><ol><li>a</li><li>b</li><li>c</li></ol></div>')

    def test_numbered_list_resumes_at_its_written_number(self):
        out = render("1. a\n2. b\nmid\n3. c")
        self.assertEqual(out, '<div class="record rich"><ol><li>a</li><li>b</li></ol><p>mid</p><ol start="3"><li>c</li></ol></div>')

    def test_paragraph_after_blank_line_ends_the_list(self):
        self.assertEqual(render("- a\n\n  later"), '<div class="record rich"><ul><li>a</li></ul><p>  later</p></div>')
    def test_numbered_list_restarting_at_one_is_a_new_list(self):
        out = render("1. a\n2. b\n\n1. x\n2. y")
        self.assertEqual(out, '<div class="record rich"><ol><li>a</li><li>b</li></ol><ol><li>x</li><li>y</li></ol></div>')
        self.assertEqual(render("1. a\n\n1. b"), '<div class="record rich"><ol><li>a</li></ol><ol><li>b</li></ol></div>')


class MarkdownTests(unittest.TestCase):
    def test_italic_inline_code_links_and_bold_nest_safely(self) -> None:
        self.assertIn("<em>soft</em>", render("a *soft* word"))
        self.assertIn("<em>soft</em>", render("a _soft_ word"))
        self.assertIn("<code>a &lt;b&gt; **c**</code>", render("run `a <b> **c**` now"))
        self.assertIn("<strong>very <em>bold</em></strong>", render("**very _bold_**"))
        out = render("see [the tides](https://example.com/t?a=1&b=2) now")
        self.assertIn('<a href="https://example.com/t?a=1&amp;b=2" target="_blank" rel="noopener noreferrer">the tides</a>', out)

    def test_words_with_marks_inside_them_are_left_alone(self) -> None:
        self.assertEqual(render("snake_case_name and 2*3*4"), '<p class="record">snake_case_name and 2*3*4</p>')
        self.assertEqual(render("a * b * c"), '<p class="record">a * b * c</p>')

    def test_a_link_to_anything_but_a_web_address_stays_as_typed(self) -> None:
        for address in ("javascript:alert(1)", "data:text/html;base64,AAAA", "//evil.example/x", "/relative", "file:///etc/passwd",
                        "HTTPS://", "http://[bad"):
            out = render(f"[click]({address})")
            self.assertNotIn("<a ", out, address)
            self.assertNotIn("href", out, address)

    def test_markup_in_every_position_is_escaped(self) -> None:
        text = ('<script>a</script> [<img src=x onerror=1>](https://example.com/"onmouseover="x) '
                '`<b>` *<i>* _<u>_ **<s>**\n\n```\n<script>b</script>\n```\n\n- <iframe>')
        out = render(text)
        for tag in ("<script", "<img", "<iframe", "<b>", "<i>", "<u>", "<s>", 'onmouseover="'):
            self.assertNotIn(tag, out, tag)

    def test_a_code_block_keeps_its_lines_and_marks_literally(self) -> None:
        out = render("Run:\n\n```sh\nls -la\n\n- not a list\n**not bold** <b>\n```\n\nDone")
        self.assertIn('<pre tabindex="0"><code>ls -la\n\n- not a list\n**not bold** &lt;b&gt;</code></pre>', out)
        self.assertIn("<p>Run:</p>", out)
        self.assertIn("<p>Done</p>", out)

    def test_an_unclosed_code_block_runs_to_the_end_and_is_escaped(self) -> None:
        out = render("```\n<b>open")
        self.assertEqual(out, '<div class="record rich"><pre tabindex="0"><code>&lt;b&gt;open</code></pre></div>')

    def test_deep_nesting_cannot_exhaust_the_stack(self) -> None:
        out = render("**" * 5000 + "x" + "**" * 5000)
        self.assertIn("x", out)
        self.assertNotIn("<script", render("*" * 20000))


if __name__ == "__main__":
    unittest.main()

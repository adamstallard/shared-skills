"""Tests for qtext: a question's text and hash, inline markup, sentences,
terms, the regions of an agent's post and the questions in a person's
message."""

import hashlib
import random
import time
import unittest

from qtext import (UNTAGGED_LINE, FoundQuestion, Mention, Question, Stray, Tag, find_questions,
                   holds_question_mark, line_kind, mentions, question_hash, question_text, read_regions,
                   read_tag, reduce_markup, sentences, terms)


class QuestionText(unittest.TestCase):
    def test_picker_parts_join_with_line_feeds(self) -> None:
        # @scenario inquisitor: A picker question's text joins its parts with line feeds
        q = Question("picker", "Should retries  back\noff?", ("Yes", "No"))
        text = question_text(q)
        self.assertEqual(text, "Should retries back off?\nYes\nNo")
        self.assertEqual(question_hash(text), hashlib.sha256(text.encode("utf-8")).hexdigest())
        self.assertRegex(question_hash(text), r"^[0-9a-f]{64}$")
        # A lone surrogate, which JSON can carry, still hashes.
        lone = question_text(Question("picker", "Ship the \ud83d fix?", ("Yes", "No")))
        self.assertRegex(question_hash(lone), r"^[0-9a-f]{64}$")

    def test_trimmed_related_line_is_left_out(self) -> None:
        # @scenario inquisitor: A trimmed related-decision line is left out of a picker question
        q = Question("picker", "Should retries back off?\n  Related: https://github.com/o/r/pull/3 ",
                     ("Yes", "No"))
        self.assertEqual(question_text(q), "Should retries back off?\nYes\nNo")
        item = Question("post", "Should retries back off?\n  Related: https://github.com/o/r/pull/3 ")
        self.assertEqual(question_text(item), "Should retries back off?")
        first = Question("post", "Related: https://github.com/o/r/pull/3")
        self.assertEqual(question_text(first), "Related: https://github.com/o/r/pull/3")

    def test_post_question_drops_markup(self) -> None:
        # @scenario inquisitor: A post question's text drops its list marker and markup
        q = Question("post", "Should we **retry** [on 503](https://example.com)?")
        self.assertEqual(question_text(q), "Should we retry on 503?")

    def test_whole_message_is_one_part(self) -> None:
        # @scenario inquisitor: A whole message is one part
        q = Question("text", "**Back off**,\n\ncapped at a minute.")
        self.assertEqual(question_text(q), "Back off, capped at a minute.")

    def test_tag_line_keeps_the_hash(self) -> None:
        # @scenario inquisitor: Adding the tag line keeps the vetted hash
        bare = Question("post", "Should retries back off?\nRelated: https://github.com/o/r/pull/3")
        tagged = Question("post", bare.question + "\n@alice")
        untagged = Question("post", bare.question + "\n" + UNTAGGED_LINE)
        h = question_hash(question_text(bare))
        self.assertEqual(question_hash(question_text(tagged)), h)
        self.assertEqual(question_hash(question_text(untagged)), h)

    def test_concerns_and_tag_lines_leave_the_hash(self) -> None:
        # @scenario inquisitor: A question about another repository names it
        bare = Question("post", "Does o/api retry on 503?")
        full = Question("post", bare.question + "\nConcerns: o/api\n@alice")
        self.assertEqual(question_text(full), question_text(bare))

    def test_concerns_line_with_more_is_part_of_the_question(self) -> None:
        # @scenario inquisitor: A `Concerns:` line holding more than a repository is part of the question
        self.assertIsNone(line_kind("Concerns: o/api and o/web"))
        self.assertIsNone(line_kind("Concerns: o/../../user"))
        # @scenario inquisitor: A team or role tag line tags its members
        self.assertEqual(line_kind(" @o/devs "), "tag")
        self.assertEqual(line_kind("@o/a"), "tag")
        self.assertEqual(line_kind("<@&789>"), "tag")
        self.assertIsNone(line_kind("@o/devs @alice"))
        self.assertEqual(question_text(Question("post", "Should we cache?\n@o/devs")),
                         question_text(Question("post", "Should we cache?\n@alice")))
        self.assertEqual(line_kind(" Concerns: o/api "), "concerns")
        self.assertEqual(line_kind("Concerns: lore o/lore"), "concerns")
        q = Question("post", "Should retries back off?\nConcerns: o/api and o/web")
        self.assertEqual(question_text(q), "Should retries back off? Concerns: o/api and o/web")

    def test_a_discord_or_linear_tag_line_leaves_the_hash(self) -> None:
        # @scenario inquisitor: A question in a Discord or Linear message tags with a mention there
        bare = Question("post", "Should we cache?")
        for line, tag in (("<@222>", Tag("discord", "222")), ("<@!222>", Tag("discord", "222")),
                          ("<@&789>", Tag("role", "&789")), ("@alice", Tag("github", "alice")),
                          ("@o/devs", Tag("github", "o/devs")),
                          ("https://linear.app/acme/profiles/alice.l", Tag("linear", "alice.l")),
                          ("http://Linear.app/acme/profiles/alice", Tag("linear", "alice")),
                          ("@alice.l", Tag("linear", "alice.l")), ("@alice_l", Tag("linear", "alice_l"))):
            with self.subTest(line=line):
                self.assertEqual(read_tag(f"  {line} "), tag)
                self.assertEqual(line_kind(line), "tag")
                full = Question("post", bare.question + "\n" + line)
                self.assertEqual(question_hash(question_text(full)), question_hash(question_text(bare)))
        for line in ("<@222> <@333>", "<@x>", "https://linear.app/acme/profiles/", "see <@222>",
                     "https://linear.app/acme/issue/ENG-1", "https://example.com/acme/profiles/alice",
                     UNTAGGED_LINE):
            with self.subTest(line=line):
                self.assertIsNone(read_tag(line))

    def test_related_line_with_more_is_part_of_the_question(self) -> None:
        # @scenario inquisitor: A `Related:` line holding more than a URL is part of the question
        line = "Related: [the retry decision](https://github.com/o/r/pull/3)"
        self.assertIsNone(line_kind(line))
        q = Question("post", "Should retries back off?\n" + line)
        self.assertEqual(question_text(q), "Should retries back off? Related: the retry decision")

    def test_other_left_out_lines(self) -> None:
        # @scenario inquisitor: The picker shows where the answer will be recorded
        q = Question("picker", "Should retries back off?\nRecorded: o/api questions branch (private)",
                     ("Yes", "No"))
        self.assertEqual(question_text(q), "Should retries back off?\nYes\nNo")
        self.assertEqual(line_kind("Not recorded: it has a category"), "record")
        self.assertIsNone(line_kind("@alice and @bob"))

    def test_person_required_line_leaves_the_hash(self) -> None:
        # @scenario inquisitor: A question spec-trace requires is posted with its line
        bare = Question("post", "Should this repository adopt spec-trace?")
        line = "Inquisitor: a person must decide this (required by spec-trace)."
        self.assertEqual(line_kind(line), "person-required")
        full = Question("post", bare.question + "\n" + line)
        self.assertEqual(question_hash(question_text(full)), question_hash(question_text(bare)))


class Markup(unittest.TestCase):
    def test_each_kind_reduces(self) -> None:
        # @scenario inquisitor: Each kind of inline markup reduces to its text
        self.assertEqual(
            reduce_markup("Use `retry()` in ~~v1~~ *v2*, see <https://example.com> and "
                          "\\*this\\* <b>now</b>?"),
            "Use retry() in v1 v2, see https://example.com and *this* <b>now</b>?")
        self.assertEqual(reduce_markup("![a chart](x.png) and __strong__ and _em_"),
                         "a chart and strong and em")
        self.assertEqual(reduce_markup("snake_case stays, as does 2 * 3 * 4"),
                         "snake_case stays, as does 2 * 3 * 4")

    def test_discord_forms_stay(self) -> None:
        # @scenario inquisitor: Discord's angle-bracket forms and a single tilde stay as written
        text = "<@123> should ~this~ wait until <t:1700000000>?"
        self.assertEqual(reduce_markup(text), text)
        for form in ("<a:name:id>", "<#456>", "<:name:789>"):
            self.assertEqual(reduce_markup(form), form)
        self.assertEqual(reduce_markup("a <br/> b </i>"), "a <br/> b </i>")


class SentencesAndTerms(unittest.TestCase):
    def test_sentence_ends_at_question_mark(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        self.assertEqual(sentences("We cap at v1.2 today. Should retries back off? I think so."),
                         ["We cap at v1.2 today.", "Should retries back off?", "I think so."])

    def test_terms_are_lowercased_words(self) -> None:
        # @scenario inquisitor: A question's terms are its lowercased words
        self.assertEqual(terms("Should Retries back-off on 503, or retry?"),
                         {"should", "retries", "back", "off", "on", "503", "or", "retry"})
        self.assertEqual(terms("Größe_Ändern"), {"größe", "ändern"})



def texts(found: list[FoundQuestion]) -> list[str]:
    return [question_text(f.question) for f in found]


class FindQuestions(unittest.TestCase):
    def test_colon_line_and_labels_begin_a_section(self) -> None:
        # @scenario inquisitor: A plain line ending in a colon begins an open-questions section
        for label in ("Open questions:", "**Open questions:**", "**Open questions**:", "Questions:",
                      "## Still open", "Question:", "Not in this change:", "### Deferred", "Not done:"):
            found = find_questions(f"{label}\n\n- Use a queue\n- Cap retries\n")
            self.assertEqual(texts(found), ["Use a queue", "Cap retries"], label)
            self.assertEqual([f.item for f in found], [1, 2])
            deferred = label.strip("#* :").startswith(("Not", "Deferred"))
            self.assertEqual([f.deferred for f in found], [deferred, deferred], label)

    def test_section_runs_to_next_heading_or_bold_label(self) -> None:
        # @scenario inquisitor: A section runs to the next heading or bold label
        body = ("# Open questions\n\n- One\n- Two\n\n1. Three\n- **Four** is bold\n\n"
                "**Notes:**\n\n- Not a question\n")
        found = find_questions(body)
        self.assertEqual(texts(found), ["One", "Two", "Three", "Four is bold"])
        self.assertEqual([f.item for f in found], [1, 2, 3, 4])

    def test_colon_line_naming_no_questions(self) -> None:
        # @scenario inquisitor: A colon line that names no questions begins nothing
        self.assertEqual(find_questions("Open a terminal and run:\n\n- ls\n- make test\n"), [])

    def test_other_heading_begins_nothing(self) -> None:
        # @scenario inquisitor: A heading that starts with another word is not an open-questions section
        self.assertEqual(find_questions("## OpenSpec changes\n\n- inquisitor\n- sequencer\n"), [])

    def test_no_question_in_code_or_quotes(self) -> None:
        # @scenario answer-service: A person's question in a code block is not shown
        body = "Intro.\n\n```\nIs this code?\n```\n\n> Should we?\n\n~~~py\nok?\n~~~\n"
        self.assertEqual(find_questions(body), [])

    def test_footer_keeps_questions(self) -> None:
        # @scenario inquisitor: Signing after vetting keeps the post vetted
        body = "Summary.\n\nShould retries back off?\n"
        signed = body + "\nprose ✓ 3f2a91\n"
        self.assertEqual(texts(find_questions(signed)), texts(find_questions(body)))
        deferred = body + "\nprose ✓ 3f2a91 (cold read deferred to the hand-back)"
        self.assertEqual(texts(find_questions(deferred)), ["Should retries back off?"])

    def test_sentence_related_line(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        body = ("We cap at v1.2 today. Should retries back off? Should they cap at a minute?\n"
                "Related: https://github.com/o/r/pull/3\n")
        found = find_questions(body)
        self.assertEqual(texts(found), ["Should retries back off?", "Should they cap at a minute?"])
        self.assertEqual([f.lines for f in found], [(), ()])
        self.assertEqual([f.item for f in found], [None, None])

    def test_related_line_with_more_than_a_url(self) -> None:
        # @scenario inquisitor: A `Related:` line holding more than a URL is part of the question
        body = "## Open questions\n\n- Should we retry?\n  Related: [the retry decision](https://github.com/o/r/pull/3)\n"
        found = find_questions(body)
        self.assertEqual(texts(found), ["Should we retry? Related: the retry decision"])
        self.assertEqual(found[0].lines, ())

    def test_tag_line_keeps_the_hash(self) -> None:
        # @scenario inquisitor: Adding the tag line keeps the vetted hash
        before = "Open questions:\n\n- Should retries back off?\n  Related: https://github.com/o/r/pull/3\n"
        for tag in ("@alice", UNTAGGED_LINE):
            after = before + f"  {tag}\n"
            self.assertEqual([question_hash(t) for t in texts(find_questions(after))],
                             [question_hash(t) for t in texts(find_questions(before))])
            self.assertEqual(find_questions(after)[0].lines[-1].strip(), tag)

    def test_markup_in_item_and_sentence(self) -> None:
        # @scenario inquisitor: A post question's text drops its list marker and markup
        found = find_questions("## Open questions\n\n- Should we **retry** [on 503](https://example.com)?\n\n"
                               "And is **this ok?** Yes.\n")
        self.assertEqual(texts(found), ["Should we retry on 503?", "And is this ok?"])


class FindQuestionsEdges(unittest.TestCase):
    def test_line_kind_first_line_is_text(self) -> None:
        # @scenario inquisitor: A trimmed related-decision line is left out of a picker question
        # (its "its first line never is")
        self.assertEqual(texts(find_questions("Related: https://x.com/?")), ["Related: https://x.com/?"])
        found = find_questions("Open questions:\n\n- Concerns: o/api\n")
        self.assertEqual(found[0].lines, ())

    def test_question_in_link_text_ends_the_paragraph(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        self.assertEqual(texts(find_questions("See [Retry?](https://x)")), ["See Retry?"])

    def test_lazy_continuation_and_list_colon(self) -> None:
        # @scenario inquisitor: A plain line ending in a colon begins an open-questions section
        found = find_questions("Open questions:\n\n- Should we\nretry?\n")
        self.assertEqual(texts(found), ["Should we retry?"])
        self.assertEqual(find_questions("- Questions:\n- Should we retry\n"), [])

    def test_footer_after_an_item(self) -> None:
        # @scenario inquisitor: Signing after vetting keeps the post vetted
        body = "Open questions:\n- Should we retry?\n"
        self.assertEqual(texts(find_questions(body + "prose ✓ 3f2a91")), texts(find_questions(body)))


class FindQuestionsMarkup(unittest.TestCase):
    def test_escaped_backtick_opens_no_code_span(self) -> None:
        # @scenario inquisitor: Each kind of inline markup reduces to its text
        self.assertEqual(texts(find_questions("Is \\`this? fine` or not.")), ["Is `this?"])

    def test_indented_code_block_holds_no_question(self) -> None:
        # @scenario answer-service: A person's question in a code block is not shown
        self.assertEqual(find_questions("Run this:\n\n    if ready? then\n        go\n\nDone."), [])

    def test_question_mark_in_link_title_or_tag(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        self.assertEqual(find_questions('See [the doc](https://x.io "Really? yes") here.'), [])
        self.assertEqual(texts(find_questions('See <abbr title="why? because">it</abbr> here.')),
                         ['See <abbr title="why?'])


class FindQuestionsReducedSentences(unittest.TestCase):
    def test_bold_run_of_two_questions(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        self.assertEqual(texts(find_questions("**Should we retry? Or give up?** Tell me.\n")),
                         ["Should we retry?", "Or give up?"])

    def test_question_ending_link_text_or_tag(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        self.assertEqual(texts(find_questions("Should we [retry?](https://example.com) I lean yes.\n")),
                         ["Should we retry?"])
        self.assertEqual(texts(find_questions("Should we <b>retry?</b> I lean yes.\n")), ["Should we <b>retry?"])


class FindQuestionsIndentedCode(unittest.TestCase):
    def test_markup_inside_indented_code(self) -> None:
        # @scenario answer-service: A person's question in a code block is not shown
        self.assertEqual(find_questions("Example of the format:\n\n    **Open questions:**\n"
                                        "    - Should we retry?\n"), [])
        self.assertEqual(find_questions("Open questions:\n\n    - is this code?\n"), [])
        found = find_questions("Open questions:\n- Should we retry?\n\nExample:\n\n    - Is this code?\n")
        self.assertEqual(texts(found), ["Should we retry?"])

    def test_code_after_a_list_and_a_block(self) -> None:
        # @scenario answer-service: A person's question in a code block is not shown
        for body in ("- Ran the tests\n\n## Logs\n\n    Continue? [y/N]\n",
                     "- Ran the tests\n\n```\nx\n```\n\n    Continue? [y/N]\n",
                     "- done\n\n> quoted\n\n    Continue? [y/N]\n"):
            self.assertEqual(find_questions(body), [], body)



class BracketedLinkText(unittest.TestCase):
    def test_link_text_with_brackets(self) -> None:
        # @scenario inquisitor: Each kind of inline markup reduces to its text
        self.assertEqual(reduce_markup("[see [1] here](https://x.example)?"), "see [1] here?")


class MarkupAtTheEnd(unittest.TestCase):
    def test_markup_ending_the_text(self) -> None:
        # @scenario inquisitor: Each kind of inline markup reduces to its text
        self.assertEqual(reduce_markup("ends \\"), "ends \\")
        self.assertEqual(reduce_markup("a `"), "a `")
        self.assertEqual(reduce_markup("use `x`"), "use x")
        self.assertEqual(reduce_markup("`a``"), "`a``")
        self.assertEqual(reduce_markup("`` `a` ``"), "`a`")


class UnicodeWords(unittest.TestCase):
    def test_underscore_inside_non_ascii_word(self) -> None:
        # @scenario inquisitor: Each kind of inline markup reduces to its text
        self.assertEqual(reduce_markup("Should 設定_名前_値 change?"), "Should 設定_名前_値 change?")
        self.assertEqual(reduce_markup("größe__x__wert"), "größe__x__wert")


class RecordLines(unittest.TestCase):
    def test_only_a_record_line_in_its_form_is_left_out(self) -> None:
        # @scenario inquisitor: The picker shows where the answer will be recorded
        # @scenario inquisitor: Not recorded gives a listed reason
        bare = Question("picker", "Should retries back off?", ("Yes", "No"))
        h = question_hash(question_text(bare))
        for line in ("Recorded: o/api questions branch (private)",
                     "Recorded: o/lore questions branch (public), more visible than o/api (private), "
                     "where this was asked",
                     "Not recorded: about your way of working",
                     "Not recorded: only a security advisory may hold it",
                     "Not recorded: it has a category",
                     "Not recorded: no push access to its questions branch",
                     "Not recorded: no team's lore repository serves it",
                     "Not recorded: no GitHub login configured",
                     "Not recorded: asked outside any repository"):
            q = Question("picker", bare.question + "\n" + line, bare.options)
            self.assertEqual(question_hash(question_text(q)), h, line)
        for line in ("Not recorded: also, may I force-push main?",
                     "Recorded: and should we delete the staging cluster?"):
            q = Question("picker", bare.question + "\n" + line, bare.options)
            self.assertNotEqual(question_hash(question_text(q)), h, line)
        post = Question("post", "Should retries back off?\nRecorded: o/api questions branch (private)")
        self.assertIn("Recorded:", question_text(post))


class MarkupAtTheEdges(unittest.TestCase):
    def test_unfinished_markup_at_the_end_stays(self) -> None:
        # @scenario inquisitor: Each kind of inline markup reduces to its text
        for text in ("is <b", "Is <a b?", "see [x]", "[a](b ", '[a](b "t"'):
            self.assertEqual(reduce_markup(text), text)
        self.assertEqual(reduce_markup("[a](b(c)) \\"), "a \\")


class HeadingForms(unittest.TestCase):
    def test_heading_forms_begin_a_section(self) -> None:
        # @scenario inquisitor: A section runs to the next heading or bold label
        for heading in ("   ## Open questions", "###### Open questions", "## Open questions ##"):
            self.assertEqual(texts(find_questions(f"{heading}\n\n- Use a queue\n")), ["Use a queue"], heading)
        self.assertEqual(find_questions("    ## Open questions\n\n- Use a queue\n"), [])
        self.assertEqual(find_questions("    ## Why not use a queue?\n"), [])

    def test_question_in_a_heading_or_bold_label(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        for line in ("## Why not use a queue?", "**Why not use a queue?**", "## Why not use a queue? ##"):
            found = find_questions(line + "\n")
            self.assertEqual(texts(found), ["Why not use a queue?"], line)
            self.assertEqual(found[0].raw, "Why not use a queue?", line)

    def test_thematic_break_is_no_bold_label(self) -> None:
        # @scenario inquisitor: A section runs to the next heading or bold label
        for rule in ("****", "____", "****:", "*****", "______", "* * *", "- - -", "---"):
            found = find_questions(f"Open questions:\n\n- One\n\n{rule}\n\n- Two\n")
            self.assertEqual(texts(found), ["One", "Two"], rule)
            self.assertEqual([f.item for f in found], [1, 2], rule)


class BreaksAndLabels(unittest.TestCase):
    def test_indented_break_stays_in_its_item(self) -> None:
        # @scenario inquisitor: A section runs to the next heading or bold label
        found = find_questions("## Open questions\n\n- Retry policy\n  ***\n  Should we cap it?\n")
        self.assertEqual([(f.item, question_text(f.question)) for f in found],
                         [(1, "Retry policy *** Should we cap it?")])
        found = find_questions("## Not in this change\n\n- Should we retry?\n\n  ---\n\n  @alice\n")
        self.assertEqual(found[0].lines, ("  @alice",))

    def test_line_bold_only_at_its_ends_is_no_bold_label(self) -> None:
        # @scenario inquisitor: A section runs to the next heading or bold label
        body = "## Open questions\n\n- Should we retry?\n**Note:** both depend on **the budget**\n- Cap at 10 or 20\n"
        self.assertEqual([f.item for f in find_questions(body)], [1, 2])


class IterationThree(unittest.TestCase):
    def test_line_after_an_indented_break_is_not_lazy(self) -> None:
        # @scenario inquisitor: A section runs to the next heading or bold label
        for rule in ("  ***", " ***"):
            found = find_questions(f"## Open questions\n\n- Should we retry?\n{rule}\nShould we also log?\n")
            self.assertEqual([(f.item, question_text(f.question)) for f in found][1:],
                             [(None, "Should we also log?")], rule)

    def test_code_span_in_a_bold_label(self) -> None:
        # @scenario inquisitor: A section runs to the next heading or bold label
        for label in ("**Questions about `**kwargs`:**", "__Questions on `__init__`__"):
            found = find_questions(f"{label}\n\n- Should it take a timeout\n")
            self.assertEqual([(f.item, question_text(f.question)) for f in found],
                             [(1, "Should it take a timeout")], label)

    def test_strong_around_intraword_emphasis(self) -> None:
        # @scenario inquisitor: Each kind of inline markup reduces to its text
        self.assertEqual(reduce_markup("Is **re*try*able** the right word?"), "Is retryable the right word?")
        self.assertEqual(reduce_markup("**foo*bar*baz**"), "foobarbaz")
        self.assertEqual(reduce_markup("*foo**bar*"), "foo**bar")

class FailTowardFinding(unittest.TestCase):
    def test_angle_bracket_not_starting_a_letter_is_text(self) -> None:
        # @scenario inquisitor: Discord's angle-bracket forms and a single tilde stay as written
        self.assertEqual(texts(find_questions("Should timeouts be <5 s or <10 s? We pick one > 3.\n")),
                         ["Should timeouts be <5 s or <10 s?"])
        self.assertEqual(reduce_markup("Is <a b?\nok> yes"), "Is <a b?\nok> yes")
        self.assertEqual(reduce_markup('a <abbr title="x">b</abbr> c'), 'a <abbr title="x">b</abbr> c')
        found = find_questions("Open questions:\n\n- Is a < b here?\n- Should we <b>ship</b> it?\n")
        self.assertEqual(texts(found), ["Is a < b here?", "Should we <b>ship</b> it?"])

    def test_leftover_markup_after_a_mark_hides_no_question(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        self.assertEqual(texts(find_questions("Is it **ok?** Fine.\n")), ["Is it ok?"])
        self.assertEqual(texts(find_questions("Is it ok?** Fine.\n")), ["Is it ok?"])

class RunTwoGaps(unittest.TestCase):
    def test_heading_question_followed_by_text(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        self.assertEqual(texts(find_questions("## Why not use a queue?\nSome text.\n")),
                         ["Why not use a queue?"])

    def test_question_in_a_bold_label_with_colon_after(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        self.assertEqual(texts(find_questions("**Why not?**:\n")), ["Why not?"])

    def test_closing_only_runs_stay(self) -> None:
        # @scenario inquisitor: Each kind of inline markup reduces to its text
        self.assertEqual(reduce_markup("Is a* b* ok?"), "Is a* b* ok?")
        self.assertEqual(reduce_markup("Is a_ b_ ok?"), "Is a_ b_ ok?")

    def test_break_after_a_list_ends_it(self) -> None:
        # @scenario answer-service: A person's question in a code block is not shown
        self.assertEqual(find_questions("- item\n\n---\n\n    Continue? [y/N]\n"), [])


class NoQuestionMissed(unittest.TestCase):
    def test_indented_text_without_a_blank_line_is_no_code(self) -> None:
        self.assertEqual(texts(find_questions("1. Run the setup:\n    ```\n    make\n    ```\n"
                                              "    Does this work on macOS?\n")), ["Does this work on macOS?"])
        self.assertEqual(texts(find_questions("- First point that is\nwrapped lazily.\n\n    Is this ok?\n")),
                         ["Is this ok?"])
        self.assertEqual(texts(find_questions("**Open questions:**\n    - Which backend\n    - Who signs tokens\n")),
                         ["Which backend", "Who signs tokens"])
        for body in ("Questions:\n    Should we cache?\n", "**Note**\n    Should we cache?\n",
                     "> context\n    Should we cache?\n"):
            self.assertEqual(texts(find_questions(body)), ["Should we cache?"], body)

    def test_a_label_that_asks_keeps_its_question(self) -> None:
        # @scenario inquisitor: A plain line ending in a colon begins an open-questions section
        found = find_questions("## Questions: should we ship today?\n\n- Which region\n")
        self.assertEqual(texts(found), ["Questions: should we ship today?", "Which region"])
        found = find_questions("Question: should we keep the cache? Options below:\n\n- Yes\n")
        self.assertEqual(texts(found), ["Question: should we keep the cache?", "Yes"])
        self.assertEqual(texts(find_questions("**Open question: is the cache needed?**\n")),
                         ["Open question: is the cache needed?"])

    def test_more_label_forms(self) -> None:
        # @scenario inquisitor: A setext heading begins a section
        for label in ("Open questions\n--------------", "Open questions\n===", "*Open questions:*",
                      "## 1. Open questions"):
            self.assertEqual(texts(find_questions(f"{label}\n\n- Which backend\n")), ["Which backend"], label)

    def test_inline_code_at_line_start_opens_no_fence(self) -> None:
        self.assertEqual(texts(find_questions("```npm ci``` fails here, should we pin it?\n\nMore text.\n")),
                         ["npm ci fails here, should we pin it?"])

    def test_question_mark_before_closing_punctuation_or_a_tag(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        for body, want in (("Should we retry?<br>I think so.", "Should we retry?"),
                           ("Should we retry?[^1]\n\n[^1]: See the log.", "Should we retry?"),
                           ("We could cache it (or should we?)", "We could cache it (or should we?"),
                           ("He asked \"should we retry?\" today.", "He asked \"should we retry?")):
            self.assertEqual(texts(find_questions(body + "\n")), [want], body)


class BlocksInsideItems(unittest.TestCase):
    def test_indented_fence_under_a_paragraph_opens_nothing(self) -> None:
        body = "Some context here\n    ```bash\nShould we ship?\n\nAnother question here?\n"
        self.assertEqual(texts(find_questions(body)), ["Some context here ```bash Should we ship?",
                                                       "Another question here?"])

    def test_block_inside_a_list_item_keeps_the_list(self) -> None:
        for head in ("- a\n\n  ```\n  code\n  ```\n", "- a\n  > quote\n", "- a\n\n  **Note**\n",
                     "- a\n  ---\n", "- a\n  ## Sub\n"):
            self.assertEqual(texts(find_questions(head + "\n    Should we ship?\n")), ["Should we ship?"], head)

    def test_indented_label_inside_a_section_item(self) -> None:
        # @scenario inquisitor: A section runs to the next heading or bold label
        for inner in ("\n  **Context:**\n  blah\n", "  ### Detail\n  blah\n"):
            found = find_questions(f"Open questions:\n- Should we ship\n{inner}- Retry policy\n")
            self.assertEqual([f.item for f in found], [1, 2], inner)

    def test_question_mark_before_more_punctuation(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        self.assertEqual(texts(find_questions("Should we really ship?!\n")), ["Should we really ship?"])
        self.assertEqual(texts(find_questions('Ask "should we ship?", then decide.\n')),
                         ['Ask "should we ship?'])


# -- property tests -------------------------------------------------------------
# A seeded generator of markdown fragments, each built beside the text it must
# reduce to, so a property checks the exact result rather than a weaker shape.

_WORDS = ("retry", "back", "off", "cap", "v1.2", "503", "queue", "don't", "snake_case", "größe",
          "設定", "x2", "(see", "it)", "a,", "b;", "2 * 3", "a ~ b", "~one~", "#7", "&amp;", "50%")
_CODE_PIECES = ("x", "*", "_", "[", "]", "<b>", "\\", "ready go", "a.b", "~~", "**y**", "f()")
_DESTINATIONS = ("https://x.y/a?b=1", "https://x.y/(c)", "rel/path.md", "", "a\\)b")
_TITLES = (' "Really? *yes*"', " 'why? [no]'", "")
_ESCAPED = "*_[]<>`#\\~"


class _Fragments:
    """Builds (markdown, expected reduced text) pairs from a seeded random."""

    def __init__(self, seed: int) -> None:
        self.rng = random.Random(seed)

    def code(self) -> tuple[str, str]:
        inner = " ".join(self.rng.choice(_CODE_PIECES) for _ in range(self.rng.randint(1, 3)))
        return f"`{inner}`", inner

    def construct(self, depth: int, in_link: bool = False) -> tuple[str, str]:
        r = self.rng
        kinds = ["word", "word", "code", "escape", "html", "br"]
        if not in_link:
            kinds.append("autolink")
        if depth > 0:
            kinds += ["em", "em", "strike"] + ([] if in_link else ["link", "image"])
        kind = r.choice(kinds)
        if kind == "word":
            word = r.choice(_WORDS)
            return word, word
        if kind == "code":
            return self.code()
        if kind == "escape":
            c = r.choice(_ESCAPED)
            return "\\" + c, c
        if kind == "html":
            md, text = self.run(depth - 1, in_link)
            tag = r.choice(("b", "i"))
            return f"<{tag}>{md}</{tag}>", f"<{tag}>{text}</{tag}>"
        if kind == "br":
            return "<br/>", "<br/>"
        if kind == "autolink":
            url = r.choice(("https://example.com/a_b*c", "https://x.y/?q=1", "mailto:a@b.co"))
            return f"<{url}>", url
        md, text = self.run(depth - 1, in_link)
        if not (md[0].isalnum() and md[-1].isalnum()):
            # Emphasis whose text starts or ends with punctuation can be
            # read two ways when another emphasis encloses it; a word at
            # each end keeps the fragment unambiguous.
            md, text = f"cap {md} cap", f"cap {text} cap"
        if kind == "em":
            mark = r.choice(("*", "_", "**", "__"))
            return f"{mark}{md}{mark}", text
        if kind == "strike":
            return f"~~{md}~~", text
        dest = r.choice(_DESTINATIONS)
        # A title follows only a destination (CommonMark).
        dest += r.choice(_TITLES) if dest else ""
        if kind == "link":
            md, text = self.run(depth - 1, True)
            return f"[{md}]({dest})", text
        return f"![{md}]({dest})", text

    def run(self, depth: int, in_link: bool = False) -> tuple[str, str]:
        """Constructs joined by single spaces; the run starts and ends with
        no whitespace, so emphasis around it opens and closes."""
        parts = [self.construct(depth, in_link) for _ in range(self.rng.randint(1, 3))]
        md = " ".join(p[0] for p in parts)
        text = " ".join(p[1] for p in parts)
        if not text.strip() or md != md.strip():
            return "word", "word"
        return md, text


class ReductionProperties(unittest.TestCase):
    def test_reduced_text_holds_no_markup_it_should_drop(self) -> None:
        # @scenario inquisitor: Each kind of inline markup reduces to its text
        gen = _Fragments(25)
        for _ in range(3000):
            md, text = gen.run(3)
            self.assertEqual(reduce_markup(md), text, md)

    def test_long_unmatched_openers_reduce_quickly(self) -> None:
        # @scenario inquisitor: Each kind of inline markup reduces to its text
        # 64 KB of openers that never close: the reduction this parser replaced took 9 s on "*a ".
        for unit in ("*a ", " _a", "**a ", "~~a ", "`` a ` ", "<a ", "[", "![", "[](x", '[a](b "',
                     "[a](((", "*a _b **c [d `e <f "):
            body = (unit * (65536 // len(unit) + 1))[:65536]
            start = time.perf_counter()
            reduce_markup(body)
            find_questions(body)
            find_questions("Open questions:\n\n- " + body)
            self.assertLess(time.perf_counter() - start, 1.0, unit)


def _sentence(gen: _Fragments, mark: str) -> tuple[str, str]:
    md, text = gen.run(2)
    return md + mark, " ".join((text + mark).split())


class FindQuestionsProperties(unittest.TestCase):
    def test_listed_question_text_is_found_with_that_text(self) -> None:
        # @scenario inquisitor: A question's text posted as a listed item is found with that text
        rng = random.Random(7)
        pool = [c for c in map(chr, range(0x21, 0x2FF)) if c not in "*_`~[<\\" and not c.isspace()]
        pool += list("??..!!:##--()]>@") + ["é", "ß", "設", "🙂", "✓"]
        for _ in range(3000):
            words = ["".join(rng.choice(pool) for _ in range(rng.randint(1, 8)))
                     for _ in range(rng.randint(1, 6))]
            text = " ".join(words)
            found = find_questions(f"Open questions:\n\n- {text}\n")
            self.assertEqual(len(found), 1, text)
            self.assertEqual(found[0].item, 1, text)
            self.assertEqual(question_text(found[0].question), text)
            self.assertEqual(question_hash(question_text(found[0].question)), question_hash(text))

    def test_each_question_is_found_with_the_text_it_reports(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        # @scenario inquisitor: A post question's text drops its list marker and markup
        gen = _Fragments(11)
        for _ in range(1500):
            items = [gen.run(2) for _ in range(gen.rng.randint(0, 3))]
            pieces = [_sentence(gen, gen.rng.choice(".?!?")) for _ in range(gen.rng.randint(1, 4))]
            paragraph = ""
            for md, _ in pieces:
                paragraph += (gen.rng.choice((" ", "\n")) if paragraph else "") + md
            body = paragraph + "\n"
            if items:
                body += "\nOpen questions:\n\n" + "".join(f"- {md}\n" for md, _ in items)
            found = find_questions(body)
            want = ([text for _, text in pieces if text.endswith("?")]
                    + [" ".join(text.split()) for _, text in items])
            self.assertEqual(texts(found), want, body)
            self.assertEqual([f.item for f in found],
                             [None] * (len(want) - len(items)) + list(range(1, len(items) + 1)))

    def test_hash_is_stable_across_tag_lines_and_footer(self) -> None:
        # @scenario inquisitor: Adding the tag line keeps the vetted hash
        # @scenario inquisitor: Signing after vetting keeps the post vetted
        gen = _Fragments(3)
        related = "Related: https://github.com/o/r/pull/3"
        for _ in range(1000):
            sentence_md, _ = _sentence(gen, "?")
            items = [gen.run(2)[0] for _ in range(gen.rng.randint(1, 3))]
            relate = [gen.rng.random() < 0.5 for _ in range(len(items) + 1)]
            tags = [gen.rng.choice(("@alice", UNTAGGED_LINE)) for _ in range(len(items) + 1)]

            def body(tagged: bool) -> str:
                out = sentence_md + "\n"
                out += related + "\n" if relate[0] else ""
                out += tags[0] + "\n" if tagged else ""
                out += "\nOpen questions:\n\n"
                for md, rel, tag in zip(items, relate[1:], tags[1:]):
                    out += f"- {md}\n" + (f"  {related}\n" if rel else "") + (f"  {tag}\n" if tagged else "")
                return out

            before = [question_hash(t) for t in texts(find_questions(body(False)))]
            self.assertEqual(len(before), len(items) + 1)
            for after in (body(True), body(True) + "\nprose ✓ 3f2a91\n",
                          body(False) + "prose ✓ 3f2a91 (cold read deferred to the hand-back)"):
                self.assertEqual([question_hash(t) for t in texts(find_questions(after))], before, after)


class OnlyClosedPlacedFencesHide(unittest.TestCase):
    def test_a_misplaced_or_unclosed_fence_is_text(self) -> None:
        for head in ("# Notes\n    ```\n", "# Notes\n\t```\n", "***\n    ```\n", "```\nx\n```\n    ```\n",
                     "Title\n=====\n    ```\n", "- a\n      ```\n", "- a\n\n        ```\n  ",
                     "- a\n  ```\n  make\n", "```\n"):
            found = texts(find_questions(head + "Should we ship it?\n"))
            self.assertEqual(len(found), 1, head)
            self.assertTrue(found[0].endswith("Should we ship it?"), head)

    def test_a_closed_fence_in_its_place_hides_its_lines(self) -> None:
        # @scenario answer-service: A person's question in a code block is not shown
        for body in ("```\nHidden?\n```\nShould we ship it?\n",
                     "- a\n\n  ```\n  Hidden?\n  ```\n\n    Should we ship it?\n",
                     "- a\n  ~~~~\n  Hidden?\n  ~~~\n  ~~~~\nShould we ship it?\n"):
            self.assertEqual(texts(find_questions(body)), ["Should we ship it?"], body)

    def test_a_fence_leaving_its_item_before_closing_is_text(self) -> None:
        found = texts(find_questions("- a\n  ```\nShould we ship it?\n  ```\n"))
        self.assertTrue(found and found[0].endswith("Should we ship it?"), found)

    def test_a_block_indented_under_a_section_item_stays_in_it(self) -> None:
        # @scenario inquisitor: An item holds the code block and quote indented under it
        # The quote's text joins the item's; code GitHub shows as a block does not.
        for block, want in (("  > note\n", "Which one > note Should we ship it?"),
                            ("  ```\n  x\n  ```\n", "Which one Should we ship it?")):
            found = find_questions(f"Open questions:\n- Which one\n{block}\n    Should we ship it?\n")
            self.assertEqual(texts(found), [want], block)

    def test_many_unclosed_fences_read_fast(self) -> None:
        for body in ("```a\n" * 13000, "- a\n" + "  ```a\n" * 9000 + "b\n```\n"):
            start = time.perf_counter()
            find_questions(body)
            self.assertLess(time.perf_counter() - start, 1.0)


class LooseQuestionEnds(unittest.TestCase):
    def test_a_question_mark_before_anything_but_a_letter_or_digit_ends_it(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        for body in ("Should we ship it?\\\nI think so.", "Should we ship it?<!-- todo -->",
                     "Should we ship it?&nbsp;I think so.", "Should we ship it?&quot; she asked.",
                     "Should we ship it&#63;", "Should we ship it&quest; I think so.",
                     "Should we ship it?\u2014I think so.", "Should we ship it?\u2026"):
            self.assertEqual(texts(find_questions(body)), ["Should we ship it?"], body)

    def test_a_table_cell_question_is_found(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        for body in ("|Q|A|\n|---|---|\n|Should we ship it?|maybe|\n",
                     "| Q | A |\n| --- | --- |\n| x | Should we ship it?|\n"):
            found = texts(find_questions(body))
            self.assertEqual(len(found), 1, body)
            self.assertTrue(found[0].endswith("Should we ship it?"), body)

    def test_a_run_of_marks_after_a_question_starts_no_sentence(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        self.assertEqual(texts(find_questions("Seriously?? What?!? Why...? What!? Next?\n")),
                         ["Seriously?", "What?", "Why...?", "What!?", "Next?"])

    def test_a_question_mark_inside_a_word_ends_nothing(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        self.assertEqual(texts(find_questions("See https://x.y/?q=1 for the form. Fine?\n")), ["Fine?"])


class SanitizedTagNames(unittest.TestCase):
    def test_a_tag_stays_as_written(self) -> None:
        # @scenario inquisitor: Discord's angle-bracket forms and a single tilde stay as written
        self.assertEqual(texts(find_questions("Should we use <T or Any? I think a > b.\n")),
                         ["Should we use <T or Any?"])
        self.assertEqual(texts(find_questions("Should we <b>ship</b> it? <details><summary>x</summary></details>\n")),
                         ["Should we <b>ship</b> it?"])


class FencesAndTagsInContext(unittest.TestCase):
    def test_a_fence_under_a_nested_list_ends_with_its_item(self) -> None:
        for body, want in (
                ("1. Step one\n   - detail\n   ```sh\n   run\n2. Is step two right?\n\n```sh\nother\n```\n",
                 "Is step two right?"),
                ("- a\n  - b\n  ```\n  code\nIs this ok?\n\n```\nx\n```\n", "Is this ok?"),
                ("- a\n\n para\n    ```\n  Is this hidden?\n    ```\n", "Is this hidden?")):
            found = texts(find_questions(body))
            self.assertTrue(any(t.endswith(want) for t in found), (body, found))

    def test_a_fence_on_an_item_marker_line_pairs_with_its_closer(self) -> None:
        # @scenario answer-service: A person's question in a code block is not shown
        body = "- ```sh\n  npm ci\n  ```\n  Should this be npm install instead?\n  ```sh\n  npm install\n  ```\n"
        self.assertEqual(texts(find_questions(body)), ["Should this be npm install instead?"])

    def test_a_tag_name_with_no_valid_attributes_is_text(self) -> None:
        # @scenario inquisitor: Discord's angle-bracket forms and a single tilde stay as written
        self.assertEqual(texts(find_questions("Is the limit <a minute? I think a minute is >30s here.\n")),
                         ["Is the limit <a minute?"])
        self.assertEqual(texts(find_questions("Is i<q for all q? Yes for i>0.\n")), ["Is i<q for all q?"])
        self.assertEqual(reduce_markup('Go <a href="x">here</a> <br/> </b >now'), 'Go <a href="x">here</a> <br/> </b >now')

class MutationGapsRunThree(unittest.TestCase):
    def test_a_fence_pairs_with_its_nearest_closer(self) -> None:
        # @scenario answer-service: A person's question in a code block is not shown
        self.assertEqual(texts(find_questions("- a\n  ```\n  Hidden?\n  ````\n  ```\nShown?\n```\n")),
                         ["``` Shown?"])

    def test_a_fence_four_columns_in_is_text_even_when_closed(self) -> None:
        self.assertEqual(texts(find_questions("Para\n    ```\nHidden?\n```\n")), ["Para ``` Hidden?"])

    def test_an_empty_items_text_starts_after_its_marker(self) -> None:
        # @scenario answer-service: A person's question in a code block is not shown
        self.assertEqual(texts(find_questions("-\n     ```\n     Hidden?\n     ```\nAfter?\n")), ["After?"])

    def test_a_question_entity_reduces_once(self) -> None:
        # @scenario inquisitor: Each kind of inline markup reduces to its text
        self.assertEqual(reduce_markup("Should we ship it&#63; Yes&quest; &amp;"), "Should we ship it? Yes? &amp;")


class DemotedFenceChains(unittest.TestCase):
    def test_the_closer_of_a_fence_read_as_text_opens_nothing(self) -> None:
        # @scenario answer-service: A person's question in a code block is not shown
        for body, want in (("- a\n    ```\n  Q?\n    ```\n    Shown?\n    ```\n", "Shown?"),
                           ("- a\n  <div>\n- ```\n\n  Q?\n  ```\n  Shown?\n  ```\n", "Shown?"),
                           ("<p/x\n```\n\n```\nShown?\n```\n", "Shown?"),
                           ("## Open questions\n- Should A?\n  - ```sh\n    x\n    ```\n    Should B?\n    ```\n",
                            "Should B?")):
            found = find_questions(body)
            self.assertTrue(any(want in question_text(q.question) for q in found), (body, found))

    def test_an_unclosed_marker_line_fence_opens_no_code_span(self) -> None:
        for body in ("Intro.\n\n- ```sh\n  Should we ship? ```\n", "- ```\n  Is it ok?\n  run ``` now\n"):
            found = texts(find_questions(body))
            self.assertTrue(any("?" in t for t in found), (body, found))


class FencesInListsAndHtml(unittest.TestCase):
    def test_a_fence_is_placed_against_the_item_its_line_is_in(self) -> None:
        for body in ("- a\n  - b\n\n  para\n      ~~~\n      code?\n      ~~~\n",
                     "- a\n  - b\n\n  para\n      ```\n      code?\n      ````\n",
                     "-     x\n  para\n      ~~~\n      code?\n      ~~~\n",
                     "Open questions:\n\n- a\n  - b\n\n  para\n      ~~~\n      code?\n      ~~~\n"):
            found = find_questions(body)
            self.assertTrue(any("code?" in question_text(q.question) for q in found), (body, found))

    def test_an_ordered_item_not_starting_at_one_does_not_interrupt_a_paragraph(self) -> None:
        for body in ("text\n2. ~~~\n   code?\n   ~~~\n", "text\n2. ```\n   code?\n   ````\n",
                     "Open questions:\n\ntext\n2. ~~~\n   code?\n   ~~~\n"):
            found = find_questions(body)
            self.assertTrue(any("code?" in question_text(q.question) for q in found), (body, found))

class RoundFiveScenarios(unittest.TestCase):
    def test_a_question_in_a_quote_is_not_a_question(self) -> None:
        body = "> Should we ship?\n> Or wait?\n"
        self.assertEqual(find_questions(body), [])

    def test_a_quote_left_open_stays_in_the_question(self) -> None:
        # @scenario inquisitor: A quote left open stays in the question
        self.assertEqual(texts(find_questions('He asked "should retries back off?" twice.\n')),
                         ['He asked "should retries back off?'])

    def test_a_question_mark_before_an_underscore_ends_nothing(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        self.assertEqual(texts(find_questions("Is a?_b set? Yes.\n")), ["Is a?_b set?"])
        self.assertEqual(texts(find_questions("Should retries back off?) Fine.\n")), ["Should retries back off?"])
        self.assertEqual(texts(find_questions("Is a?b set\n")), [])

    def test_any_reference_to_a_question_mark_counts(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        for body in ("Ship it&#63;", "Ship it&#x3F;", "Ship it&#x3f;", "Ship it&#063;", "Ship it&quest;"):
            self.assertEqual(texts(find_questions(body)), ["Ship it?"], body)

    def test_a_list_item_of_dashes_is_a_thematic_break(self) -> None:
        # @scenario inquisitor: A list item of dashes is a thematic break
        found = find_questions("Open questions:\n- Retry policy\n- --\n- Cache size\n- - -\n- Log level\n")
        self.assertEqual([(f.item, question_text(f.question)) for f in found],
                         [(1, "Retry policy"), (2, "Cache size"), (3, "Log level")])

    def test_only_a_closed_fence_makes_a_code_block(self) -> None:
        # @scenario answer-service: A person's question in a code block is not shown
        for body in ("Intro.\n\n```\nShould we ship?\n",):
            self.assertTrue(any("Should we ship?" in t for t in texts(find_questions(body))), body)
        self.assertEqual(find_questions("Intro.\n\n```\nShould we ship?\n```\n"), [])
        self.assertEqual(find_questions("Intro.\n\n    ```\n    Should we ship?\n    ```\n"), [])

    def test_a_question_mark_starting_a_sentence_ends_it(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        self.assertEqual([question_text(q.question) for q in find_questions("? what")], ["?"])

    def test_a_person_s_question_in_code_is_not_found(self) -> None:
        # @scenario answer-service: A person's question in a code block is not shown
        body = ("Intro.\n\n```\nShould we ship?\n```\n\n    Is it indented?\n\nRun `retry --why?` now.\n\n"
                "<!-- Should we wait? -->\n\nSee <!-- why? --> here.\n")
        self.assertEqual(texts(find_questions(body)), ["Run retry --why?", "See <!-- why?"])

    def test_the_hiding_reading_hides_a_comment_across_whole_lines(self) -> None:
        body = "Is it ready?\n<!-- Is it?\nReally? -->\nIs it done?\n"
        self.assertEqual(texts(find_questions(body)), ["Is it ready?", "Is it done?"])

    def test_a_comment_sharing_a_line_with_text_is_text(self) -> None:
        for body in ("Is it ready? <!-- why? --> ok\n", "<!-- note --> Is it shown?\n", "<!-- a\nb --> Is it shown?\n",
                     "Intro.\n\n<!-- c --> Is it shown?\n"):
            self.assertTrue(any(t.endswith("shown?") or t.endswith("why?") for t in texts(find_questions(body))), body)


class LinksAndComments(unittest.TestCase):
    def test_a_one_line_comment_of_closing_marks_ends_a_paragraph(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        for body, want in (("Is it?\n<!-->\nIs that?\n", ["Is it?", "Is that?"]), ("a\n<!--->\nb? c\n", ["b?"])):
            self.assertEqual(texts(find_questions(body)), want)

    def test_a_quote_after_a_space_in_a_link_tail_is_no_title(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        for body in ('Pick [x]( "one or two?") now\n', 'Pick [x](\n"one or two?") now\n', "Pick [x]( 'a or b?' ) now\n"):
            self.assertTrue(any(t.endswith("two?") or t.endswith("b?") for t in texts(find_questions(body))), body)

    def test_a_bracket_inside_a_tag_or_comment_opens_no_link(self) -> None:
        # @scenario inquisitor: Each kind of inline markup reduces to its text
        for body in ('<b title="[">x</b>](u "q1?")\n', '<b title="[x](u ">q1?</b>")\n', '<!-- [ -->](u "q1? or not")\n'):
            self.assertTrue(any("q1?" in t for t in texts(find_questions(body))), body)

    def test_an_autolink_reduces_to_its_address_and_ends_no_text_early(self) -> None:
        # @scenario inquisitor: Each kind of inline markup reduces to its text
        self.assertEqual(reduce_markup("<a@b.co>"), "a@b.co")
        self.assertEqual(texts(find_questions("Is it q?<http://x.y>\n")), ["Is it q?"])

    def test_a_comment_indented_under_a_paragraph_is_text(self) -> None:
        # @scenario inquisitor: A question's sentence ends at its question mark
        # The comment is text in the paragraph, so the question is found.
        body = "Some text here\n    <!-- note -->\n    Should we retry?\n"
        self.assertEqual(texts(find_questions(body)), ["Some text here <!-- note --> Should we retry?"])

    def test_comment_floods_stay_linear(self) -> None:
        for body in ("<!--" * 16384, "<!-- -" * 10923, "<!--\n" * 13107, "-->\n<!--\n" * 6553, "<!--\n" + "x -->\n" * 10922):
            start = time.perf_counter()
            find_questions(body)
            read_regions(body)
            self.assertLess(time.perf_counter() - start, 2.0)


class LinkTails(unittest.TestCase):
    def test_a_link_tail_reads_whitespace_and_titles_as_commonmark_does(self) -> None:
        # @scenario inquisitor: Each kind of inline markup reduces to its text
        self.assertEqual(texts(find_questions("[a]( u) q?\n")), ["a q?"])
        self.assertEqual(texts(find_questions('[a](u "x\ny") q?\n')), ["a q?"])
        self.assertEqual(reduce_markup('[a](u "x\n\nb q?")'), '[a](u "x\n\nb q?")')

    def test_an_item_keeps_a_paragraph_break_no_title_spans(self) -> None:
        # @scenario inquisitor: A post question's text drops its list marker and markup
        body = '## Questions\n- [a](u\n\n  "t") q?\n'
        self.assertEqual(texts(find_questions(body)), ['[a](u "t") q?'])

def items(body: str) -> list[str]:
    return [question_text(q.question) for q in read_regions(body).items]


def strays(body: str, sections: bool = True) -> list[str]:
    return [s.text for s in read_regions(body, sections).strays]


class Regions(unittest.TestCase):
    def test_a_question_mark_on_any_line_of_a_title_counts(self) -> None:
        # @scenario inquisitor: A question in a title is refused on every surface
        self.assertTrue(holds_question_mark("Retries\nwith backoff?"))
        self.assertFalse(holds_question_mark("Retries\nwith backoff"))

    def test_a_not_a_question_line_inside_an_item_covers_nothing(self) -> None:
        # @scenario inquisitor: A not-a-question line inside an item covers nothing
        body = "## Open questions\n\nWhy cache?\n\n- Should we X?\n  (not a question)\n"
        self.assertEqual(read_regions(body).strays, (Stray(line=2, text="Why cache?"),))

    def test_an_item_holds_the_code_block_and_quote_indented_under_it(self) -> None:
        # @scenario inquisitor: An item holds the code block and quote indented under it
        body = ("Open questions:\n\n- Should we use this?\n  ```\n  a ? b : c\n  ```\n"
                "  > as noted?\n  @alice\n- Cap at 10?\n")
        regions = read_regions(body)
        self.assertEqual(regions.strays, ())
        self.assertEqual([(q.item, question_text(q.question)) for q in regions.items],
                         [(1, "Should we use this? > as noted?"), (2, "Cap at 10?")])
        self.assertEqual(regions.items[0].lines, ("  @alice",))
        self.assertEqual(regions.items[0].at, (2, 3, 4, 5, 6, 7))
        self.assertEqual(list(regions.items), [q for q in find_questions(body) if q.item is not None])

    def test_an_item_span_takes_in_a_nested_list_after_a_block(self) -> None:
        # @scenario inquisitor: An item holds the code block and quote indented under it
        # The list after the code block is indented under the item too.
        body = "Open questions:\n\n- Should we use this?\n  ```\n  x\n  ```\n  - Or that?\n- Cap at 10?\n"
        self.assertEqual([(q.item, question_text(q.question)) for q in find_questions(body)],
                         [(1, "Should we use this? - Or that?"), (2, "Cap at 10?")])

    def test_a_line_not_indented_after_a_block_leaves_the_item(self) -> None:
        # @scenario inquisitor: An item holds the code block and quote indented under it
        for block in ("  ```\n  x\n  ```\n", "  ---\n", "\n"):
            with self.subTest(block=block):
                body = f"Open questions:\n\n- Should we use this?\n{block}Why not?\n"
                self.assertEqual(strays(body), ["Why not?"])
        # Paragraph text and a quote's text take a lazy line in.
        for block in ("", "  > note\n"):
            with self.subTest(block=block):
                self.assertEqual(strays(f"Open questions:\n\n- Should we use this?\n{block}Why not?\n"), [])

    def test_an_ordered_items_span_starts_at_its_text_column(self) -> None:
        # @scenario inquisitor: A question mark outside the regions is blocked
        # Under `1. `, text starts 3 columns in: a fence or quote indented 2
        # columns closes the list on GitHub.
        for block in ("  ```\n  a ? b\n  ```\n", "  > quoted?\n"):
            with self.subTest(block=block):
                self.assertEqual(len(strays(f"## Not in this change\n\n1. Should X wait?\n{block}")), 1)

    def test_a_comment_line_right_after_an_item_ends_it(self) -> None:
        # @scenario inquisitor: A question mark outside the regions is blocked
        self.assertEqual(strays("## Questions\n\n1. Is B ok?\n<!-- vetted? -->\n"), ["<!-- vetted? -->"])

    def test_no_line_of_an_item_is_lost_to_a_wider_span(self) -> None:
        # @scenario inquisitor: A question mark outside the regions is blocked
        body = "## Questions\n\n  - Is A ok?\n\t- Is B ok?\n  - Is C ok?\n"
        self.assertEqual(strays(body), [])
        found = find_questions(body)
        self.assertTrue(any("Is C ok?" in question_text(q.question) for q in found), found)

    def test_an_items_span_keeps_its_paragraph_breaks(self) -> None:
        # @scenario inquisitor: An item holds the code block and quote indented under it
        # A blank line or a whole-line comment keeps a paragraph break in an
        # item's raw text, so no link or link title spans the break; a code
        # block adds no break.
        fence = "  ```\n  x\n  ```\n"
        for body, raw, at in (
                (f"## Questions\n\n- Q?\n{fence}\n  more text\n", "Q?\n\n  more text", (2, 3, 4, 5, 7)),
                ("## Questions\n\n- Q?\n  > a\n  <!-- c -->\n  b\n", "Q?\n  > a\n\n  b", (2, 3, 4, 5)),
                ("## Questions\n\n- Q?\n\n  p1\n  p2\n", "Q?\n\n  p1\n  p2", (2, 4, 5)),
                (f"## Questions\n\n- Q?\n{fence}\n  a\n  b\n", "Q?\n\n  a\n  b", (2, 3, 4, 5, 7, 8)),
                (f"## Questions\n\n- Q?\n\n  para\n{fence}  c\n", "Q?\n\n  para\n  c", (2, 4, 5, 6, 7, 8))):
            with self.subTest(body=body):
                regions = read_regions(body)
                self.assertEqual([(q.raw, q.at) for q in regions.items], [(raw, at)])
                self.assertEqual(regions.strays, ())
        # After a heading inside an item, an unindented line does not
        # continue the item.
        regions = read_regions("Open questions:\n\n- Q?\n  # h\nlazy\n  > quote?\n")
        self.assertEqual(regions.strays, (Stray(5, "> quote?"),))

    def test_after_a_blank_line_only_the_text_column_continues_an_item(self) -> None:
        # @scenario inquisitor: A question mark outside the regions is blocked
        # As on GitHub: under `- ` text starts 2 columns in, under `1. ` 3.
        for body, line in (("Open questions:\n- Q?\n\n Why?\n", 3),
                           ("Open questions:\n\n1. Q?\n\n  Why?\n", 4)):
            with self.subTest(body=body):
                regions = read_regions(body)
                self.assertEqual([q.at for q in regions.items], [tuple(range(line - 2, line - 1))])
                self.assertEqual(regions.strays, (Stray(line, "Why?"),))
                self.assertEqual(texts(find_questions(body))[1:], ["Why?"])
        regions = read_regions("Open questions:\n\n1. Q?\n\n   Why?\n")
        self.assertEqual((regions.items[0].at, regions.strays), ((2, 4), ()))

    def test_a_list_item_less_indented_than_an_items_text_is_its_sibling(self) -> None:
        # @scenario inquisitor: A question's text posted as a listed item is found with that text
        found = find_questions("Open questions:\n\n- Is A ok?\n - Is B ok?\n1. Is C ok?\n   - Is D ok?\n")
        self.assertEqual([(q.item, question_text(q.question)) for q in found],
                         [(1, "Is A ok?"), (2, "Is B ok?"), (3, "Is C ok? - Is D ok?")])

    def test_no_lazy_line_continues_an_item_after_a_fence_or_heading(self) -> None:
        # @scenario inquisitor: A question mark outside the regions is blocked
        for block in ("- ```sh\n  x\n  ```\n", "- Q?\n  ## h\n"):
            with self.subTest(block=block):
                body = f"Open questions:\n\n{block}lazy?\n"
                self.assertEqual([s.text for s in read_regions(body).strays], ["lazy?"])
                self.assertIn("lazy?", texts(find_questions(body)))

    def test_a_comment_or_fence_less_indented_than_an_items_text_ends_it(self) -> None:
        # @scenario inquisitor: A question mark outside the regions is blocked
        # A fence line less indented than the item's text column ends the
        # item, though the reader takes an unclosed fence as text. So does
        # a comment with any line that indented. After a fence line past the
        # column, an unindented line ends the item.
        for block, last in (("1. Q?\n<!-- note -->\n   Why?\n", "Why?"),
                            ("- Q?\n\n<!-- c -->\n  Why?\n", "Why?"),
                            ("- Q?\n  <!--\n  c\n-->\n  Why?\n", "Why?"),
                            ("1. Should we run this?\n   ```sh\n   make test\n```\nOr is CI enough?\n",
                             "Or is CI enough?"),
                            ("10. Q?\n  ```\n  more?\n", "more?"),
                            ("- Q?\n   ```\nWhy?\n", "Why?")):
            with self.subTest(block=block):
                body = f"Open questions:\n\n{block}"
                self.assertEqual([s.text for s in read_regions(body).strays], [last])
                self.assertTrue(any(t.endswith(last) for t in texts(find_questions(body))))

    def test_a_line_at_the_text_column_continues_an_item_after_a_blank_line(self) -> None:
        # @scenario inquisitor: A question mark outside the regions is blocked
        # A break at the column stays in the item, and the lazy line after it does not.
        body = "## Open questions\n\n- First?\n\n  ---\ntext?\n"
        self.assertEqual([s.text for s in read_regions(body).strays], ["text?"])
        self.assertIn("text?", texts(find_questions(body)))

    def test_a_lazy_label_line_stays_in_its_item(self) -> None:
        # @scenario inquisitor: A deferred question may be listed in a post
        found = find_questions("## Open questions\n\n- First?\nDeferred:\n- Second?\n")
        self.assertEqual([(texts([q])[0], q.deferred) for q in found],
                         [("First? Deferred:", False), ("Second?", False)])

    def test_an_item_at_the_parents_text_column_is_nested(self) -> None:
        # @scenario inquisitor: A deferred question may be listed in a post
        # A label at the parent's text column is inside the parent, so the
        # section does not change.
        found = find_questions("## Open questions\n\n- P?\n  - C?\n  **Deferred**\n- N?\n")
        self.assertEqual([(q.item, q.deferred) for q in found if texts([q])[0] == "N?"], [(2, False)])

    def test_a_fence_at_a_nested_items_text_column_is_code(self) -> None:
        # @scenario inquisitor: An item holds the code block and quote indented under it
        for body in ("- a\n  - b\n    ```\n    is this code?\n    ```\n",
                     "1. a\n   - b\n\n    ```\n    code?\n    ```\n"):
            with self.subTest(body=body):
                self.assertEqual(find_questions(body), [])

    def test_a_not_a_question_line_covers_a_whole_setext_heading(self) -> None:
        # @scenario inquisitor: A not-a-question line covers back to the previous label
        self.assertEqual(read_regions("Should we\nretry?\n===\n(not a question)\n").strays, ())

    def test_a_question_mark_outside_the_regions_is_a_stray(self) -> None:
        # @scenario inquisitor: A question mark outside the regions is blocked
        for body, want in (("Summary.\n\nShould retries back off?\n", ["Should retries back off?"]),
                           ("> Should we?\n", ["> Should we?"]),
                           ("```\na ? b : c\n```\n", ["a ? b : c"]),
                           ("    Is it indented?\n", ["Is it indented?"]),
                           ("<!-- Should we wait? -->\n", ["<!-- Should we wait? -->"]),
                           ("Ship it&#63;\n", ["Ship it&#63;"])):
            with self.subTest(body=body):
                self.assertEqual(strays(body), want)
                self.assertEqual(read_regions(body).items, ())
        regions = read_regions("Why?\n\nOpen questions:\n\n1. Should retries back off?\n")
        self.assertEqual(regions.strays, (Stray(0, "Why?"),))
        self.assertEqual([question_text(q.question) for q in regions.items], ["Should retries back off?"])

    def test_a_question_mark_in_a_url_needs_no_region(self) -> None:
        # @scenario inquisitor: A question mark in a URL needs no region
        for body in ("See https://x/?page=2 now.\n", "See [page 2](https://x/?page=2).\n",
                     "See <https://x/?page=2>.\n", "Related: http://x/?a=1\n"):
            with self.subTest(body=body):
                self.assertEqual(strays(body), [])
        self.assertEqual(strays("See https://x/?page=2. Why?\n"), ["See https://x/?page=2. Why?"])
        self.assertEqual(strays("See ftp://x/?page=2\n"), ["See ftp://x/?page=2"])
        self.assertTrue(holds_question_mark("Retry with backoff?"))
        self.assertFalse(holds_question_mark("See https://x/?page=2"))

    def test_a_not_a_question_line_covers_back_to_the_previous_label(self) -> None:
        # @scenario inquisitor: A not-a-question line covers back to the previous label
        body = ("Open questions:\n\n1. Should retries back off?\n\nWhy not cache? We tried it.\n\n"
                "```\na ? b : c\n```\n(not a question)\n")
        regions = read_regions(body)
        self.assertEqual(regions.strays, ())
        self.assertEqual([question_text(q.question) for q in regions.items], ["Should retries back off?"])
        # It stops at the previous such line, or at a heading, which it then
        # covers too, and covers nothing below itself.
        self.assertEqual(strays("Why?\n(not a question)\nAnd this?\n(not a question)\nLast?\n"), ["Last?"])
        self.assertEqual(strays("Before?\n\n## Why this change?\n\nBecause?\n\n(not a question)\n"), ["Before?"])
        self.assertEqual(strays("Before?\n\n**Why?**\n(not a question)\n"), ["Before?"])
        self.assertEqual(strays("Before?\n\nWhy\n===\n(not a question)\n"), ["Before?"])
        # Only a line holding just the words counts, and none in code, a
        # comment, a quote or an item.
        for body in ("Why?\n*(not a question)*\n", "Why?\n- (not a question)\n", "Why?\n> (not a question)\n",
                     "Why?\n```\n(not a question)\n```\n", "Why?\n<!--\n(not a question)\n-->\n",
                     "Open questions:\n\n- Ship?\n  (not a question)\n\nWhy?\n"):
            with self.subTest(body=body):
                self.assertIn("Why?", strays(body))

    def test_an_igor_s_handback_lists_its_question_and_labels_a_quote(self) -> None:
        # @scenario inquisitor: An Igor's handback lists its question and labels a quote
        body = ("<!-- igor:handback -->\nThe worker stopped on one question.\n\n"
                "> retry: should I back off? (y/n)\n\n(not a question)\n\n"
                "Open questions:\n\n1. Should retries back off?\n   Concerns: o/api\n   @alice\n")
        regions = read_regions(body)
        self.assertEqual(regions.strays, ())
        self.assertEqual([(q.item, question_text(q.question)) for q in regions.items],
                         [(1, "Should retries back off?")])
        self.assertEqual(regions.items[0].lines, ("   Concerns: o/api", "   @alice"))

    def test_items_read_as_find_questions_reads_them(self) -> None:
        # @scenario inquisitor: A question's text posted as a listed item is found with that text
        # @scenario inquisitor: Signing after vetting keeps the post vetted
        body = ("Open questions:\n\n- Should we retry?\n  @alice\n- Cap at 10?\n\n"
                "Not in this change:\n\n- Caching\n")
        self.assertEqual(list(read_regions(body).items), [q for q in find_questions(body) if q.item is not None])
        self.assertEqual(items(body), ["Should we retry?", "Cap at 10?", "Caching"])
        self.assertEqual([q.deferred for q in read_regions(body).items], [False, False, True])
        signed = body.rstrip("\n") + "\nprose ✓ 3f2a91\n"
        self.assertEqual(read_regions(signed), read_regions(body))

    def test_without_sections_an_item_is_no_region(self) -> None:
        # @scenario inquisitor: A question in a Linear project's summary is refused
        body = "Open questions:\n\n- Should we retry?\n"
        self.assertEqual(strays(body, sections=False), ["- Should we retry?"])
        self.assertEqual(read_regions(body, sections=False).items, ())
        self.assertEqual(strays("```\na ? b\n```\n(not a question)\n", sections=False), [])


class Mentions(unittest.TestCase):
    """mentions() leans toward finding a mention. Off Discord, a mention on
    a `>` line, or in code or an HTML comment find_questions skips, does
    not count; on Discord, every mention counts."""

    def names(self, body: str) -> list[str]:
        return [m.name for m in mentions(body)]

    def test_every_login_counts_outside_hidden_code_and_quotes(self) -> None:
        # @scenario answer-service: A GitHub mention counts outside quote lines and hidden text
        self.assertEqual(self.names("Ask @alice, `@bob`, [@carol](https://x/) <!-- @dave -->"),
                         ["alice", "bob", "carol", "dave"])
        self.assertEqual(self.names("_cc @alice_ and **@bob**"), ["alice", "bob"])
        self.assertEqual(self.names("> @alice said\n\n```\n@bob\n```\n\n    @carol\n\n"
                                    "<!--\n@dave\n-->\nThen @erin."), ["erin"])

    def test_what_is_no_mention(self) -> None:
        self.assertEqual(self.names("Mail a@alice.com, see x/@alice, @@alice, @bob-"), [])
        # An HTML comment indented under a section's item, filling its own
        # line, is hidden like one at the line's start.
        self.assertEqual(self.names("Open questions:\n\n- Should we X?\n    <!-- @alice -->\n"), [])

    def test_discord_user_mentions(self) -> None:
        self.assertEqual(self.names("Ask <@123>, <@!456> or <@&789>, not <@!&1>"),
                         ["123", "456", "&789"])

    def test_teams_count(self) -> None:
        self.assertEqual(self.names("Ask @o/devs or _@o/core-team_, not x/@o/devs."),
                         ["o/devs", "o/core-team"])
        self.assertEqual(self.names("See @o/devs/x and @o/my_team."), ["o/devs", "o/my_team"])

    def test_discord_counts_every_line(self) -> None:
        # @scenario answer-service: A Discord mention counts on every line
        for body, names in (("> <@1> and @bob", ["1", "bob"]), ("<@&789>", ["&789"]),
                            ("<!-- <@2> -->", ["2"]), ("```\n<@3>\n```", ["3"]),
                            ("Run ``` then\n```\n<@4>\n```", ["4"]),
                            ("Hi.\n\n    <@5>\n\n~~~\n<@6>\n~~~", ["5", "6"]),
                            ("<!--\n<@7>\n-->", ["7"])):
            with self.subTest(body=body):
                self.assertEqual([m.name for m in mentions(body, discord=True)], names)
        self.assertEqual(self.names("> <@1>\n\n```\n<@3>\n```\n\n    <@5>"), [])

    def test_a_linear_profile_link_is_a_mention_in_a_post_to_linear(self) -> None:
        # @scenario answer-service: A Linear profile link in a post to Linear is a mention
        link = "https://linear.app/acme/profiles/maya"
        body = f"Ask {link}.\n> {link}\n\n```\n{link}\n```"
        self.assertEqual([m.name for m in mentions(body, linear=True)], ["maya"])
        self.assertEqual(self.names(body), [])
        self.assertEqual(mentions(body, discord=True), [])  # a Linear link is no Discord mention
        # It counts wherever `@maya` would: in a markdown link, an autolink
        # or a code span, in position order among other mentions. A path
        # after the name, http, and an upper-case host change nothing.
        for text, names in ((f"@bob, [Maya]({link}) or @carol", ["bob", "maya", "carol"]),
                            (f"<{link}> and `{link}`", ["maya", "maya"]),
                            ("http://LINEAR.app/a-b/profiles/m.y_z-1/activity", ["m.y_z-1"])):
            with self.subTest(text=text):
                self.assertEqual([m.name for m in mentions(text, linear=True)], names)
        for text in ("https://linear.app/acme/profile/maya", "https://xlinear.app/acme/profiles/maya",
                     "https://linear.app/profiles/maya"):
            with self.subTest(text=text):
                self.assertEqual(mentions(text, linear=True), [])

    def test_lone_carriage_returns_end_lines(self) -> None:
        self.assertEqual(mentions("a\rb\r@bob"), [Mention("bob", 2)])

    def test_lines_are_the_post_s(self) -> None:
        body = "Open questions:\n\n- Should retries back off?\n\n    Ask @alice."
        self.assertEqual(mentions(body), [Mention("alice", 4)])
        [found] = find_questions(body)
        self.assertEqual(found.at, (2, 4))
        self.assertIn(4, found.at)


if __name__ == "__main__":
    unittest.main()

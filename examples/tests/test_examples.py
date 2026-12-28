"""Tests that the billing case and the seeded bugs do what their pages say.

Run from the repository root:

    python -m unittest discover -s examples/tests -v
"""
import os
import sys
import unittest

EXAMPLES = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BILLING = os.path.join(EXAMPLES, "billing")
SEEDED = os.path.join(EXAMPLES, "seeded_bugs")
sys.path.insert(0, SEEDED)

import run as seeded  # noqa: E402
import reconcile  # noqa: E402  (put on the path by run)
import reqcheck  # noqa: E402


def read(*path):
    with open(os.path.join(*path), encoding="utf-8") as f:
        return f.read()


class Billing(unittest.TestCase):

    def reconcile(self, answers=True, glossary=True):
        sets = reconcile.load([os.path.join(BILLING, n) for n in ("finance_notes.tenet", "product_notes.tenet")])
        return reconcile.reconcile(
            sets, reconcile.read_answers(os.path.join(BILLING, "answers.txt")) if answers else {},
            reconcile.read_glossary(os.path.join(BILLING, "glossary.txt")) if glossary else None)

    def test_page_gives_the_right_counts(self):
        page = read(BILLING, "README.md")
        self.assertIn(f"{len(self.reconcile(answers=False).questions)} questions", page)
        without = self.reconcile(answers=False, glossary=False)
        self.assertNotIn("overlap:R2+R20", [q.key for q in without.questions])

    def test_every_answer_is_used_and_settles_the_set(self):
        result = self.reconcile()
        self.assertEqual((result.questions, result.unused, result.waiting), ([], [], []))
        self.assertEqual(reqcheck.gate(result.model, result.findings, True, 0), [])

    def test_settled_set_is_what_the_answers_give(self):
        self.assertEqual(read(BILLING, "billing.tenet"), reconcile.render_notation(self.reconcile().model))
        self.assertEqual(reqcheck.check_text(read(BILLING, "billing.tenet")), [])


class SeededBugs(unittest.TestCase):

    def test_each_bug_gives_what_the_corpus_says(self):
        bugs, base, aliases = seeded.load()
        for bug in bugs:
            with self.subTest(bug["bug"]):
                self.assertEqual(seeded.find(seeded.plant(base, bug), bug, aliases), sorted(bug["expect"]))

    def test_every_rule_has_a_bug_and_every_miss_a_reason(self):
        bugs, _, _ = seeded.load()
        rules = {e.split()[0] for b in bugs if b.get("tool") != "reconcile" for e in b["expect"]}
        self.assertEqual(rules, {f"N{n:02d}" for n in range(23)})
        for bug in bugs:
            self.assertTrue(bug["expect"] or bug.get("why"), bug["bug"])

    def test_page_shows_the_corpus(self):
        bugs, _, _ = seeded.load()
        self.assertIn(seeded.markdown(bugs), read(SEEDED, "README.md"))
        self.assertIn(f"{len(bugs)} bugs", read(SEEDED, "README.md"))


if __name__ == "__main__":
    unittest.main()

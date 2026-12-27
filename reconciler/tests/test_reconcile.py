"""Tests for the reconciler.

Run from the repository root:

    python -m unittest discover -s reconciler/tests -v
"""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
RECONCILER = os.path.dirname(HERE)
EXAMPLES = os.path.join(RECONCILER, "examples")
sys.path.insert(0, RECONCILER)

import reconcile  # noqa: E402
import reqcheck  # noqa: E402  (put on the path by reconcile)

HEADER = """Tenet: 0.1
System: Robot

Glossary:
  Robot: one warehouse robot.
  Gate: the only door into the Zone.
  Zone: the fenced work area.
  Stop: come to a full stop and hold position.
"""

GOOD = "WHEN the Gate is opened, every Robot in the Zone shall Stop."


def req(text, rid="R1", risk="Low", extra=""):
    return f"\nID: {rid}\nText: {text}\nPattern: Event\nRisk: {risk}\n{extra}"


def run(*texts, answers=None):
    sets = [(f"set{n}.tenet", reqcheck.parse(t)) for n, t in enumerate(texts, start=1)]
    return reconcile.reconcile(sets, answers or {})


def keys(result):
    return [q.key for q in result.questions]


def example_paths():
    return [os.path.join(EXAMPLES, "safety_workshop.tenet"),
            os.path.join(EXAMPLES, "product_workshop.tenet")]


class Merging(unittest.TestCase):

    def test_two_small_sets_merge_into_one_model(self):
        result = run(HEADER + req(GOOD, "R1"), HEADER + req(GOOD.replace("every", "each"), "R2"))
        self.assertEqual([r.id for r in result.model.requirements], ["R1", "R2"])

    def test_glossary_conflict_becomes_a_question(self):
        other = HEADER.replace("one warehouse robot.", "a robot that carries Shelves.")
        result = run(HEADER + req(GOOD), other)
        self.assertIn("glossary:Robot", keys(result))

    def test_glossary_conflict_answered_by_number_or_text(self):
        other = HEADER.replace("one warehouse robot.", "a robot that carries Shelves.")
        by_number = run(HEADER + req(GOOD), other, answers={"glossary:Robot": "2"})
        self.assertEqual(by_number.model.glossary["Robot"], "a robot that carries Shelves.")
        by_text = run(HEADER + req(GOOD), other, answers={"glossary:Robot": "a new meaning."})
        self.assertEqual(by_text.model.glossary["Robot"], "a new meaning.")

    def test_same_id_two_texts_keeps_both_until_answered(self):
        result = run(HEADER + req(GOOD), HEADER + req("The Robot shall carry one Gate key."))
        self.assertIn("same-id:R1:2", keys(result))
        self.assertEqual([r.id for r in result.model.requirements], ["R1", "R1-2"])

    def test_same_id_answer_second(self):
        result = run(HEADER + req(GOOD), HEADER + req("The Robot shall carry one Gate key."),
                     answers={"same-id:R1:2": "second"})
        self.assertEqual([r.get("Text") for r in result.model.requirements],
                         ["The Robot shall carry one Gate key."])

    def test_same_id_same_text_fills_missing_fields(self):
        result = run(HEADER + req(GOOD), HEADER + req(GOOD, extra="Source: workshop\n"))
        self.assertEqual(result.model.requirements[0].get("Source"), "workshop")
        self.assertNotIn("same-id:R1:2", keys(result))

    def test_duplicate_text_under_two_ids(self):
        result = run(HEADER + req(GOOD, "R1") + req(GOOD, "R2"))
        self.assertIn("duplicate:R1+R2", keys(result))
        kept = run(HEADER + req(GOOD, "R1") + req(GOOD, "R2"), answers={"duplicate:R1+R2": "R2"})
        self.assertEqual([r.id for r in kept.model.requirements], ["R2"])

    def test_state_table_cell_conflict(self):
        table = "States: Moving, Stopped\nEvents: Gate opens\n\nState table:\n  Moving | Gate opens | Stopped |\n  Stopped | Gate opens | Same |\n"
        other = table.replace("Moving | Gate opens | Stopped", "Moving | Gate opens | Same")
        result = run(HEADER + table + req(GOOD), HEADER + other)
        self.assertIn("cell-conflict:Moving|Gate opens", keys(result))
        settled = run(HEADER + table + req(GOOD), HEADER + other,
                      answers={"cell-conflict:Moving|Gate opens": "1"})
        row = [r for r in settled.model.table if r.state == "Moving"][0]
        self.assertEqual(row.next, "Stopped")


class Questions(unittest.TestCase):

    def test_overlap_same_condition_different_response(self):
        other = "WHEN the Gate is opened, the Robot shall finish the current move."
        result = run(HEADER + req(GOOD, "R1") + req(other, "R2"))
        self.assertIn("overlap:R1+R2", keys(result))

    def test_overlap_answer_removes_the_loser(self):
        other = "WHEN the Gate is opened, the Robot shall finish the current move."
        result = run(HEADER + req(GOOD, "R1") + req(other, "R2"), answers={"overlap:R1+R2": "R1 wins"})
        self.assertEqual([r.id for r in result.model.requirements], ["R1"])

    def test_overlap_answer_under_the_other_order_counts(self):
        other = "WHEN the Gate is opened, the Robot shall finish the current move."
        result = run(HEADER + req(GOOD, "R1") + req(other, "R2"), answers={"overlap:R2+R1": "R1 wins"})
        self.assertEqual([r.id for r in result.model.requirements], ["R1"])
        self.assertNotIn("overlap:R1+R2", keys(result))
        self.assertEqual(result.unused, [])

    def test_numbered_answer_under_the_other_order_keeps_its_meaning(self):
        # Written as an answer to "overlap:R2+R1", whose options were
        # 1. both hold, 2. R2 wins, 3. R1 wins: so 3 means R1 wins.
        other = "WHEN the Gate is opened, the Robot shall finish the current move."
        result = run(HEADER + req(GOOD, "R1") + req(other, "R2"), answers={"overlap:R2+R1": "3"})
        self.assertEqual([r.id for r in result.model.requirements], ["R1"])

    def test_overlap_both_hold_is_recorded(self):
        other = "WHEN the Gate is opened, the Robot shall sound a chime."
        result = run(HEADER + req(GOOD, "R1") + req(other, "R2"), answers={"overlap:R1+R2": "1"})
        self.assertIn("holds with R2", result.model.requirements[0].get("Agreed"))

    def test_missing_field_question_and_answer(self):
        result = run(HEADER + req(GOOD, risk="Medium", extra="Source: workshop\n"))
        self.assertIn("field:R1:Verify", keys(result))
        done = run(HEADER + req(GOOD, risk="Medium", extra="Source: workshop\n"),
                   answers={"field:R1:Verify": "Test: open the Gate."})
        self.assertNotIn("field:R1:Verify", keys(done))

    def test_undefined_term_question_and_answer(self):
        text = "WHEN the Gate is opened, the Robot shall go to the Charger."
        self.assertIn("define:Charger", keys(run(HEADER + req(text))))
        done = run(HEADER + req(text), answers={"define:Charger": "a charging point."})
        self.assertEqual(done.model.glossary["Charger"], "a charging point.")

    def test_not_a_term_writes_it_in_lower_case(self):
        text = "WHEN the Gate is opened, the Robot shall go to the Charger."
        done = run(HEADER + req(text), answers={"define:Charger": "not a term"})
        self.assertIn("the charger", done.model.requirements[0].get("Text"))

    def test_unit_question_and_answer(self):
        text = "WHEN the Gate is opened, the Robot shall Stop within 2."
        self.assertIn("unit:R1:2", keys(run(HEADER + req(text))))
        done = run(HEADER + req(text), answers={"unit:R1:2": "seconds"})
        self.assertIn("within 2 seconds", done.model.requirements[0].get("Text"))

    def test_wording_question_and_answer(self):
        text = "WHEN the Gate is opened, it shall Stop quickly."
        result = run(HEADER + req(text), answers={"wording:R1:it": "the Robot",
                                                  "wording:R1:quickly": "within 1 second"})
        self.assertEqual(result.model.requirements[0].get("Text"),
                         "WHEN the Gate is opened, the Robot shall Stop within 1 second.")

    def test_split_two_shalls(self):
        text = "WHEN the Gate is opened, the Robot shall Stop and the Robot shall beep."
        answer = ("WHEN the Gate is opened, the Robot shall Stop. || "
                  "WHEN the Gate is opened, the Robot shall beep.")
        result = run(HEADER + req(text), answers={"split:R1": answer})
        self.assertEqual([r.id for r in result.model.requirements], ["R1a", "R1b"])

    def test_rewrite_text_that_fits_no_pattern(self):
        result = run(HEADER + req("Robots stop at the Gate.", extra=""),
                     answers={"text:R1": GOOD})
        self.assertEqual(result.model.requirements[0].get("Text"), GOOD)

    def test_empty_cell_and_way_out(self):
        table = "States: Moving, Stopped\nEvents: Gate opens, Resume pressed\n\nState table:\n  Moving | Gate opens | Stopped | R1\n  Moving | Resume pressed | Same |\n  Stopped | Gate opens | Same | R1\n"
        result = run(HEADER + table + req(GOOD, risk="High",
                                         extra="Source: s\nWhy: w\nVerify: v\n"))
        self.assertIn("cell:Stopped|Resume pressed", keys(result))
        done = run(HEADER + table + req(GOOD, risk="High", extra="Source: s\nWhy: w\nVerify: v\n"),
                   answers={"cell:Stopped|Resume pressed": "Moving | | only if the Gate is closed"})
        self.assertEqual(done.questions, [])

    def test_open_value_question_and_answer(self):
        text = "WHEN the Gate is opened, the Robot shall Stop within [2] seconds."
        self.assertIn("open:R1:Text:2", keys(run(HEADER + req(text))))
        done = run(HEADER + req(text), answers={"open:R1:Text:2": "1"})
        self.assertIn("within 1 seconds", done.model.requirements[0].get("Text"))

    def test_high_risk_table_question_answered_none(self):
        extra = "Source: s\nWhy: w\nVerify: v\n"
        self.assertIn("table:R1", keys(run(HEADER + req(GOOD, risk="High", extra=extra))))
        done = run(HEADER + req(GOOD, risk="High", extra=extra),
                   answers={"table:R1": "none, no states here"})
        self.assertEqual(done.questions, [])

    def test_auto_fixes_need_no_answer(self):
        result = run(HEADER + "\nID: R1\nText: when the Gate is opened, the Robot shall Stop.\n"
                              "Pattern: State\nRisk: Low\n")
        self.assertEqual(result.model.requirements[0].get("Pattern"), "Event")
        self.assertTrue(result.model.requirements[0].get("Text").startswith("WHEN"))

    def test_answer_for_a_question_that_never_arises_is_reported(self):
        result = run(HEADER + req(GOOD), answers={"define:Forklift": "a lifting truck."})
        self.assertEqual(result.unused, ["define:Forklift"])


class Example(unittest.TestCase):

    def setUp(self):
        self.sets = reconcile.load(example_paths())

    def test_example_without_answers_has_ten_questions(self):
        result = reconcile.reconcile(self.sets, {})
        self.assertEqual(len(result.questions), 10)

    def test_example_with_answers_is_settled_and_passes_the_checker(self):
        answers = reconcile.read_answers(os.path.join(EXAMPLES, "answers.txt"))
        result = reconcile.reconcile(self.sets, answers)
        self.assertEqual(result.questions, [])
        self.assertEqual(result.unused, [])
        merged = reconcile.render_notation(result.model)
        findings = reqcheck.check_text(merged)
        # The example sets have no guards, so the merged set gets only N20's notice (spec 0.3).
        self.assertEqual([f.rule for f in findings], ["N20"])
        self.assertEqual(reconcile.scores(result),
                         {"well formed": 100, "complete": 100, "testable": 100, "open questions": 0})

    def test_example_settles_whichever_set_comes_first(self):
        answers = reconcile.read_answers(os.path.join(EXAMPLES, "answers.txt"))
        result = reconcile.reconcile(reconcile.load(list(reversed(example_paths()))), answers)
        self.assertEqual(result.questions, [])
        self.assertEqual(result.unused, [])

    def test_scores_rise_as_answers_come_in(self):
        before = reconcile.scores(reconcile.reconcile(self.sets, {}))
        answers = reconcile.read_answers(os.path.join(EXAMPLES, "answers.txt"))
        after = reconcile.scores(reconcile.reconcile(self.sets, answers))
        self.assertLess(before["complete"], after["complete"])
        self.assertLess(before["testable"], after["testable"])

    def test_renders(self):
        answers = reconcile.read_answers(os.path.join(EXAMPLES, "answers.txt"))
        result = reconcile.reconcile(self.sets, answers)
        text = reconcile.render_text(result)
        self.assertIn("**R12.** WHEN the Gate is opened", text)
        self.assertIn("## State table", text)
        diagram = reconcile.render_diagram(result.model)
        self.assertIn("Moving --> Stopped : Gate opens (R12)", diagram)
        report = reconcile.render_report(result)
        self.assertIn("0 open questions", report)


class AskLoop(unittest.TestCase):

    def test_ask_loop_saves_answers_and_goes_round_again(self):
        given = iter(["1", "Stopped", "R12 wins", "", "", "", "", "", "", ""])
        asked = []
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "answers.txt")
            result = reconcile.ask_loop(example_paths(), path,
                                        read=lambda prompt: next(given, ""),
                                        write=asked.append)
            saved = reconcile.read_answers(path)
        self.assertEqual(saved, {"glossary:Robot": "1",
                                 "cell-conflict:Moving|Gate opens": "Stopped",
                                 "overlap:R12+R4": "R12 wins"})
        self.assertEqual(len(result.questions), 7)

    def test_command_line_writes_the_merged_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "merged.tenet")
            code = reconcile.main(example_paths() + [
                "--answers", os.path.join(EXAMPLES, "answers.txt"), "--out", out, "--render", "scores"])
            with open(out, encoding="utf-8") as f:
                merged = f.read()
        self.assertEqual(code, 0)
        self.assertIn("ID: R20", merged)
        self.assertNotIn("ID: R4\n", merged)

    def test_command_line_makes_the_output_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "new", "folder", "merged.tenet")
            reconcile.main(example_paths() + [
                "--answers", os.path.join(EXAMPLES, "answers.txt"), "--out", out, "--render", "scores"])
            self.assertTrue(os.path.exists(out))


# ---------------------------------------------------------------- 0.2 guards

GUARDED = HEADER.replace("Tenet: 0.1", "Tenet: 0.2") + """
States: Moving, Stopped, Docking
Events: Gate opens, Battery low

Inputs: gate_open, battery_low

Guards:
  Gate opens: gate_open
  Battery low: battery_low

State table:
  Moving | Gate opens | Stopped | R1
  Moving | Battery low | Docking |
  Stopped | Gate opens | Same | R1
  Stopped | Battery low | Same |
  Docking | Gate opens | Stopped | R1
  Docking | Battery low | Same |
""" + req(GOOD, risk="High", extra="Source: workshop\nWhy: people enter by the Gate.\nVerify: Test: open the Gate.\n")

KEY_MOVING = "guard-overlap:Moving|Gate opens+Battery low"
KEY_DOCKING = "guard-overlap:Docking|Gate opens+Battery low"


class Guards(unittest.TestCase):

    def test_overlap_becomes_a_question(self):
        result = run(GUARDED)
        self.assertIn(KEY_MOVING, keys(result))
        self.assertIn(KEY_DOCKING, keys(result))
        q = [q for q in result.questions if q.key == KEY_MOVING][0]
        self.assertEqual(q.options, ["Gate opens wins", "Battery low wins"])

    def test_answer_adds_a_priority_and_settles(self):
        result = run(GUARDED, answers={KEY_MOVING: "Gate opens wins", KEY_DOCKING: "1"})
        self.assertEqual(result.model.priorities["Moving"][0], ["Gate opens", "Battery low"])
        self.assertNotIn(KEY_MOVING, keys(result))
        self.assertNotIn(KEY_DOCKING, keys(result))
        merged = reconcile.render_notation(result.model)
        self.assertIn("Priorities:\n  Moving: Gate opens > Battery low", merged)
        again = reqcheck.check_text(merged)
        self.assertEqual([f for f in again if f.rule in ("N00", "N17")], [])

    def test_guard_answer_under_the_other_order_counts(self):
        swapped = "guard-overlap:Moving|Battery low+Gate opens"
        result = run(GUARDED, answers={swapped: "1"})
        self.assertEqual(result.model.priorities["Moving"][0], ["Battery low", "Gate opens"])
        self.assertNotIn(KEY_MOVING, keys(result))

    def test_other_answer_puts_the_winner_first(self):
        result = run(GUARDED, answers={KEY_MOVING: "Battery low wins"})
        self.assertEqual(result.model.priorities["Moving"][0], ["Battery low", "Gate opens"])

    def test_render_keeps_inputs_and_guards(self):
        merged = reconcile.render_notation(run(GUARDED).model)
        self.assertIn("Inputs: gate_open, battery_low", merged)
        self.assertIn("Guards:\n  Gate opens: gate_open\n  Battery low: battery_low", merged)

    def test_missing_guard_question_and_answer(self):
        text = GUARDED.replace("  Battery low: battery_low\n", "")
        result = run(text)
        self.assertIn("guard:Battery low", keys(result))
        result = run(text, answers={"guard:Battery low": "battery_low"})
        self.assertNotIn("guard:Battery low", keys(result))
        self.assertIn(KEY_MOVING, keys(result))

    def test_two_sets_with_different_guards_ask_which(self):
        other = GUARDED.replace("Battery low: battery_low", "Battery low: battery_low and not gate_open")
        result = run(GUARDED, other)
        self.assertIn("guard-clash:Battery low", keys(result))
        result = run(GUARDED, other, answers={"guard-clash:Battery low": "2"})
        self.assertEqual(result.model.guards["Battery low"][0], "battery_low and not gate_open")
        self.assertNotIn(KEY_MOVING, keys(result))


if __name__ == "__main__":
    unittest.main()


class InputRulesMerge(unittest.TestCase):

    def test_merged_set_keeps_every_input_rule_once(self):
        base = GUARDED
        a = base.replace("\nGuards:", "\nInput rules:\n  not (gate_open and battery_low)\n\nGuards:")
        b = base.replace("\nGuards:", "\nInput rules:\n  not (gate_open and  battery_low)\n  true\n\nGuards:")
        result = reconcile.reconcile([("a", reqcheck.parse(a)), ("b", reqcheck.parse(b))], {})
        text = reconcile.render_notation(result.model)
        self.assertIn("Input rules:\n  not (gate_open and battery_low)\n  true\n", text)

    def test_one_condition_from_two_sets_keeps_both_sources(self):
        a = GUARDED.replace("\nGuards:", "\nInput rules:\n  not (gate_open and battery_low) | source: safety workshop\n\nGuards:")
        b = GUARDED.replace("\nGuards:", "\nInput rules:\n  not (gate_open and battery_low) | source: product workshop\n\nGuards:")
        result = reconcile.reconcile([("a", reqcheck.parse(a)), ("b", reqcheck.parse(b))], {})
        text = reconcile.render_notation(result.model)
        self.assertIn("  not (gate_open and battery_low) | source: safety workshop, product workshop\n", text)
        self.assertEqual(text.count("not (gate_open and battery_low)"), 1)


# ---------------------------------------------------------------- 0.4 draft (builder questions)

BUILDER = os.path.join(EXAMPLES, "builder_questions.txt")


class BuilderQuestions(unittest.TestCase):

    def notes(self, answers=None):
        answers = answers if answers is not None else {}
        result = reconcile.reconcile(reconcile.load(example_paths()), answers)
        return result, reconcile.match_builder_notes(result, answers, reconcile.read_questions(BUILDER))

    def test_file_is_read_with_why_lines(self):
        notes = reconcile.read_questions(BUILDER)
        self.assertEqual([n.key for n in notes], ["cell-conflict:Moving|Gate opens", "overlap:R4+R12",
                                                  "unit:R20:20", "ask:R8"])
        self.assertIn("safe reading", notes[0].why)
        self.assertEqual(notes[3].line, 9)

    def test_before_the_owner_answers_they_sit_beside_open_questions(self):
        _, notes = self.notes()
        self.assertEqual([n.status for n in notes], ["open", "open", "open", "new"])

    def test_after_the_owner_answers_differences_show(self):
        answers = reconcile.read_answers(os.path.join(EXAMPLES, "answers.txt"))
        _, notes = self.notes(answers)
        self.assertEqual([n.status for n in notes], ["agreed", "answered", "agreed", "new"])
        self.assertEqual(notes[1].owner, "R12 wins")

    def test_builder_answers_are_never_applied(self):
        result, _ = self.notes()
        plain = reconcile.reconcile(reconcile.load(example_paths()), {})
        self.assertEqual(reconcile.render_notation(result.model), reconcile.render_notation(plain.model))
        self.assertEqual(len(result.questions), len(plain.questions))

    def test_report_lists_them(self):
        answers = reconcile.read_answers(os.path.join(EXAMPLES, "answers.txt"))
        result, notes = self.notes(answers)
        text = reconcile.render_report(result, notes)
        self.assertIn("Builder answers that differ from the owner's:", text)
        self.assertIn("[overlap:R4+R12] assumed: R4 wins.", text)
        self.assertIn("The owner's answer: R12 wins.", text)
        self.assertIn("Decisions the set doesn't ask about:", text)
        self.assertIn("Builder answers that match the owner's: 2", text)



class GlossaryOfAliases(unittest.TestCase):

    GATE = req("WHEN the Gate is opened, the Robot shall Stop.", "R1")
    DOOR = req("WHEN the Zone door opens, the Robot shall finish the move.", "R2")
    FILE = "# one line per phrase\n\nthe Gate is opened: the Zone door opens, gate opens\n"

    def overlap_questions(self, *texts, glossary=None):
        aliases = reconcile.parse_glossary(glossary) if glossary else None
        sets = [(f"set{n}.tenet", reqcheck.parse(HEADER + t)) for n, t in enumerate(texts, start=1)]
        result = reconcile.reconcile(sets, {}, aliases)
        return result, [q for q in result.questions if q.kind == "overlap"]

    def test_aliased_conditions_meet_in_one_question(self):
        _, asked = self.overlap_questions(self.GATE, self.DOOR, glossary=self.FILE)
        self.assertEqual([q.key for q in asked], ["overlap:R1+R2"])
        self.assertIn("The glossary file says their conditions mean the same.", asked[0].prompt)

    def test_without_an_alias_they_stay_separate(self):
        self.assertEqual(self.overlap_questions(self.GATE, self.DOOR)[1], [])
        other = "the Gate is opened: the hatch opens\n"
        self.assertEqual(self.overlap_questions(self.GATE, self.DOOR, glossary=other)[1], [])

    def test_same_wording_needs_no_note_about_the_glossary(self):
        again = req("WHEN the Gate is opened, the Robot shall finish the move.", "R2")
        _, asked = self.overlap_questions(self.GATE, again, glossary=self.FILE)
        self.assertNotIn("glossary file", asked[0].prompt)

    def test_aliased_responses_are_the_same_response(self):
        halt = req("WHEN the Zone door opens, the Robot shall halt.", "R2")
        self.assertEqual(len(self.overlap_questions(self.GATE, halt, glossary=self.FILE)[1]), 1)
        both = self.FILE + "Stop: halt\n"
        self.assertEqual(self.overlap_questions(self.GATE, halt, glossary=both)[1], [])

    def test_wording_is_kept_everywhere(self):
        result, asked = self.overlap_questions(self.GATE, self.DOOR, glossary=self.FILE)
        for text in ("WHEN the Gate is opened, the Robot shall Stop.",
                     "WHEN the Zone door opens, the Robot shall finish the move."):
            self.assertIn(text, asked[0].prompt)
            self.assertIn(text, reconcile.render_notation(result.model))

    def test_longest_phrase_is_replaced_once(self):
        aliases = reconcile.parse_glossary("main gate: gate\nshut: main gate closed\n")
        self.assertEqual(reconcile._canonical("gate opens", aliases), "main gate opens")
        self.assertEqual(reconcile._canonical("main gate opens", aliases), "main gate opens")
        self.assertEqual(reconcile._canonical("main gate closed", aliases), "shut")
        self.assertEqual(reconcile._canonical("gateway opens, sub-gate opens", aliases),
                         "gateway opens, sub-gate opens")

    def test_two_lines_may_add_to_one_phrase(self):
        aliases = reconcile.parse_glossary("Gate: door\nthe gate: hatch, door, gate\n")
        self.assertEqual(aliases, {"gate": "gate", "door": "gate", "hatch": "gate"})

    def test_conflicts_name_the_line(self):
        cases = (("Gate: door\n\nLid: hatch, the Door\n", "line 3: 'door'", "line 1"),
                 ("Gate: door\nLid: gate\n", "line 2: 'gate'", "line 1"),
                 ("Gate: lid\nLid: hatch\n", "line 1: 'lid'", "line 2"))
        for text, where, other in cases:
            with self.assertRaises(ValueError) as caught:
                reconcile.parse_glossary(text)
            self.assertIn(where, str(caught.exception))
            self.assertIn(other, str(caught.exception))

    def test_unreadable_lines_name_the_line(self):
        for text in ("Gate door\n", "Gate:\n", ": door\n", "Gate: the, door\n"):
            with self.assertRaises(ValueError) as caught:
                reconcile.parse_glossary("# aliases\n" + text)
            self.assertIn("line 2", str(caught.exception))

    def test_command_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for name, text in (("a.tenet", HEADER + self.GATE), ("b.tenet", HEADER + self.DOOR),
                               ("good.txt", self.FILE), ("bad.txt", "Gate: door\nLid: door\n")):
                paths.append(os.path.join(tmp, name))
                with open(paths[-1], "w", encoding="utf-8") as f:
                    f.write(text)
            tool = [sys.executable, os.path.join(RECONCILER, "reconcile.py"), *paths[:2],
                    "--render", "questions", "--glossary"]
            good = subprocess.run([*tool, paths[2]], capture_output=True, text=True)
            self.assertEqual(good.returncode, 0, good.stderr)
            self.assertIn("[overlap:R1+R2]", good.stdout)
            bad = subprocess.run([*tool, paths[3]], capture_output=True, text=True)
            self.assertEqual(bad.returncode, 2)
            self.assertIn("bad.txt, line 2", bad.stderr)

    def test_ask_loop_uses_the_aliases(self):
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for name, text in (("a.tenet", HEADER + self.GATE), ("b.tenet", HEADER + self.DOOR)):
                paths.append(os.path.join(tmp, name))
                with open(paths[-1], "w", encoding="utf-8") as f:
                    f.write(text)
            shown = []
            reconcile.ask_loop(paths, os.path.join(tmp, "answers.txt"), read=lambda _: "",
                               write=shown.append, aliases=reconcile.parse_glossary(self.FILE))
            self.assertTrue(any("[overlap:R1+R2]" in s for s in shown))


class LimitsForABuild(unittest.TestCase):

    GUARD_EXAMPLES = os.path.join(os.path.dirname(RECONCILER), "notation", "examples")

    def run_cli(self, *args):
        return subprocess.run([sys.executable, os.path.join(RECONCILER, "reconcile.py"), *args],
                              capture_output=True, text=True)

    def test_exit_code_stays_zero_without_a_limit(self):
        self.assertEqual(self.run_cli(*example_paths()).returncode, 0)

    def test_open_bits_in_the_merged_set_fail_the_limit(self):
        path = os.path.join(self.GUARD_EXAMPLES, "robot_guards.tenet")
        self.assertEqual(self.run_cli(path, "--max-ambiguity", "2").returncode, 0)
        result = self.run_cli(path, "--max-ambiguity", "1", "--render", "notation")
        self.assertEqual(result.returncode, 1)
        self.assertTrue(result.stdout.startswith("Tenet: "))
        self.assertIn("Too ambiguous: 2.00 bits left open", result.stderr)

    def test_strict_fails_on_open_questions_too(self):
        path = os.path.join(self.GUARD_EXAMPLES, "robot_guards.tenet")
        result = self.run_cli(path, "--strict", "--max-ambiguity", "2")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Not settled: 2 open questions", result.stderr)
        self.assertIn("Not well formed: the checker finds 2 errors", result.stderr)

    def test_strict_passes_a_settled_set(self):
        path = os.path.join(self.GUARD_EXAMPLES, "robot_guards_settled.tenet")
        result = self.run_cli(path, "--strict")
        self.assertEqual((result.returncode, result.stderr), (0, ""))

    def test_a_bad_limit_is_refused(self):
        self.assertEqual(self.run_cli(*example_paths(), "--max-ambiguity", "some").returncode, 2)
        self.assertEqual(self.run_cli(*example_paths(), "--max-ambiguity").returncode, 2)


class OpenValueInAnInputRule(unittest.TestCase):

    RULES = """Tenet: 0.4
System: Robot
Inputs: a, b
Input rules:
  not (a and b) | source: [who: safety?] | why: one switch
"""

    def test_it_is_asked_and_settled(self):
        # In 0.4, answering this question stopped the reconciler with an error.
        self.assertEqual(keys(run(self.RULES)), ["open:input-rule:who: safety?"])
        result = run(self.RULES, answers={"open:input-rule:who: safety?": "site safety officer"})
        self.assertEqual(result.questions, [])
        self.assertIn("not (a and b) | source: site safety officer | why: one switch",
                      reconcile.render_notation(result.model))


THREE = """Tenet: 0.4
System: Robot

States: Moving, Stopped, Docking
Events: Gate opens, Battery low, Alarm rings
Inputs: gate, battery, alarm

Guards:
  Gate opens: gate
  Battery low: battery
  Alarm rings: alarm
PRIORITIES
State table:
  Moving | Gate opens | Stopped |
  Moving | Battery low | Docking |
  Moving | Alarm rings | Same |
  Stopped | Gate opens | Same |
  Stopped | Battery low | Same |
  Stopped | Alarm rings | Same |
  Docking | Gate opens | Same |
  Docking | Battery low | Same |
  Docking | Alarm rings | Same |
"""
GATE_BATTERY = "guard-overlap:Moving|Gate opens+Battery low"
GATE_ALARM = "guard-overlap:Moving|Gate opens+Alarm rings"
BATTERY_ALARM = "guard-overlap:Moving|Battery low+Alarm rings"


class AnswersKeepThePriorityLine(unittest.TestCase):

    def order(self, line, answers):
        text = THREE.replace("PRIORITIES", f"\nPriorities:\n  Moving: {line}\n" if line else "")
        result = run(text, answers=answers)
        return result, " > ".join(result.model.priorities.get("Moving", ([], 0))[0])

    def test_an_answer_never_reverses_the_line(self):
        # In 0.4 this came out as Battery low > Gate opens > Alarm rings.
        result, order = self.order("Gate opens > Battery low", {GATE_ALARM: "Gate opens wins",
                                                                 BATTERY_ALARM: "Battery low wins"})
        self.assertEqual(order, "Gate opens > Battery low > Alarm rings")
        self.assertEqual((result.unused, result.waiting), ([], []))

    def test_every_answer_counts(self):
        _, order = self.order("Gate opens > Battery low", {BATTERY_ALARM: "Alarm rings wins",
                                                            GATE_ALARM: "Alarm rings wins"})
        self.assertEqual(order, "Alarm rings > Gate opens > Battery low")

    def test_an_answer_waits_when_it_would_decide_another_question(self):
        # In 0.4 this put Gate opens before Alarm rings, which nobody had said.
        result, order = self.order("Gate opens > Battery low", {BATTERY_ALARM: "Alarm rings wins"})
        self.assertEqual(order, "Gate opens > Battery low")
        self.assertIn(GATE_ALARM, keys(result))
        self.assertNotIn(BATTERY_ALARM, keys(result))
        self.assertIn("answer the open ones first", result.waiting[0])
        self.assertIn("Answers not applied yet:", reconcile.render_report(result))

    def test_what_follows_from_the_line_needs_no_answer(self):
        # Alarm rings beats Gate opens, which beats Battery low.
        result, order = self.order("Gate opens > Battery low", {GATE_ALARM: "Alarm rings wins"})
        self.assertEqual(order, "Alarm rings > Gate opens > Battery low")
        self.assertNotIn(BATTERY_ALARM, keys(result))

    def test_answers_that_go_round_in_a_circle_stay_open(self):
        result, order = self.order("", {GATE_BATTERY: "Gate opens wins", BATTERY_ALARM: "Battery low wins",
                                        GATE_ALARM: "Alarm rings wins"})
        self.assertEqual(order, "")
        self.assertIn(GATE_BATTERY, keys(result))
        self.assertIn("go round in a circle", result.waiting[0])

    def test_random_lines_and_answers(self):
        import itertools
        import random
        rnd = random.Random(3)
        events = "ABCDE"
        for _ in range(2000):
            line = rnd.sample(events, rnd.choice([0, 2, 3, 4]))
            free = [p for p in itertools.combinations(events, 2) if not set(p) <= set(line)]
            clashes = {frozenset(p) for p in free if rnd.random() < 0.7}
            wins = [tuple(rnd.sample(sorted(c), 2)) for c in clashes if rnd.random() < 0.6]
            new, circular = reconcile._order_events(line, wins, clashes)
            self.assertEqual([e for e in new if e in line], line)
            at = {e: i for i, e in enumerate(new)}
            known = {(a, b) for i, a in enumerate(line) for b in line[i + 1:]} | set(wins)
            for _ in events:
                known |= {(a, d) for a, b in known for c, d in known if b == c}
            for a, b in wins:
                if a in at and b in at:
                    self.assertLess(at[a], at[b])
            for pair in clashes:
                if pair <= set(new):
                    a, b = sorted(pair, key=at.get)
                    self.assertIn((a, b), known)


class AnswersThatSettleNothing(unittest.TestCase):

    def test_the_question_stays_open_and_the_report_says_why(self):
        # In 0.4 each of these made its question disappear.
        sets = reconcile.load(example_paths())
        plain = len(reconcile.reconcile(sets, {}).questions)
        for key, answer, why in (("overlap:R12+R4", "maybe later", "isn't an answer"),
                                 ("table:R5", "no idea", "isn't an answer"),
                                 ("cell:Stopped|Power returns", "skip", "skipped"),
                                 ("glossary:Robot", "skip", "skipped")):
            result = reconcile.reconcile(reconcile.load(example_paths()), {key: answer})
            self.assertEqual(len(result.questions), plain, key)
            self.assertIn(key, keys(result))
            self.assertEqual(result.unused, [])
            self.assertIn(why, result.waiting[0])

    def test_same_id_and_duplicate_need_an_option(self):
        a, b = HEADER + req(GOOD), HEADER + req("WHEN the Gate is opened, the Robot shall wait.")
        self.assertIn("same-id:R1:2", keys(run(a, b, answers={"same-id:R1:2": "whichever"})))
        b = HEADER + req(GOOD, rid="R2")
        self.assertIn("duplicate:R1+R2", keys(run(a, b, answers={"duplicate:R1+R2": "R7"})))

    def test_guard_overlap_needs_an_option(self):
        result = run(GUARDED, answers={KEY_MOVING: "the safe one", KEY_DOCKING: "1"})
        self.assertIn(KEY_MOVING, keys(result))
        self.assertNotIn(KEY_DOCKING, keys(result))
        self.assertIn("isn't an answer", result.waiting[0])

    def test_ask_loop_asks_again_but_leaves_a_skipped_question(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "a.tenet")
            with open(path, "w", encoding="utf-8") as f:
                f.write(GUARDED)
            replies = iter(["skip", "the safe one", "1", "skip"])   # way-out, Moving twice, Docking
            shown = []
            result = reconcile.ask_loop([path], os.path.join(tmp, "answers.txt"),
                                        read=lambda _: next(replies), write=shown.append)
        self.assertIn("  'the safe one' isn't an answer to this question.", shown)
        self.assertEqual(keys(result), ["way-out:Stopped", KEY_DOCKING])

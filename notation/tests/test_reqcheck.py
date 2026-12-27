"""Tests for the notation checker: one or more for each rule.

Run from the repository root:

    python -m unittest discover -s notation/tests -v
"""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NOTATION = os.path.dirname(HERE)
sys.path.insert(0, NOTATION)

import reqcheck  # noqa: E402

HEADER = """Tenet: 0.1
System: Robot

Glossary:
  Robot: one warehouse robot.
  Gate: the only door into the Zone.
  Zone: the fenced work area.
  Stop: come to a full stop and hold position.
"""


LOW_VERIFY = "Verify: Test: open the Gate; every Robot Stops.\n"


def req(text, pattern="Event", risk="Low", extra="", rid="R1"):
    if risk == "Low" and "Verify:" not in extra:
        extra = LOW_VERIFY + extra
    return f"\nID: {rid}\nText: {text}\nPattern: {pattern}\nRisk: {risk}\n{extra}"


def rules(text, severity=None):
    found = reqcheck.check_text(HEADER + text)
    return [f.rule for f in found if severity is None or f.severity == severity]


GOOD = "WHEN the Gate is opened, every Robot in the Zone shall Stop."


class CleanExamples(unittest.TestCase):

    def test_good_requirement_has_no_findings(self):
        self.assertEqual(rules(req(GOOD)), [])

    def test_robot_example_has_only_open_values(self):
        with open(os.path.join(NOTATION, "examples", "robot.tenet"), encoding="utf-8") as f:
            found = reqcheck.check_text(f.read())
        self.assertTrue(found)
        # Open values, and since 0.3 the N20 notice that the table has no guards.
        self.assertEqual({x.rule for x in found}, {"N15", "N20"})

    def test_flawed_example_trips_every_rule_but_n00(self):
        with open(os.path.join(NOTATION, "examples", "robot_flawed.tenet"), encoding="utf-8") as f:
            found = {x.rule for x in reqcheck.check_text(f.read())}
        expected = {f"N{n:02d}" for n in range(1, 17)} | {"N20"}
        self.assertEqual(found, expected)


class TextRules(unittest.TestCase):

    def test_n01_two_shalls(self):
        self.assertIn("N01", rules(req("WHEN the Gate is opened, the Robot shall Stop and shall beep.")))

    def test_n01_no_shall(self):
        self.assertIn("N01", rules(req("WHEN the Gate is opened, the Robot will Stop.")))

    def test_n02_wrong_start(self):
        self.assertIn("N02", rules(req("Robots in the Zone shall Stop.", pattern="Always")))

    def test_n02_lowercase_keyword_is_a_warning(self):
        found = reqcheck.check_text(HEADER + req("when the Gate is opened, the Robot shall Stop."))
        self.assertIn(("N02", "warning"), [(f.rule, f.severity) for f in found])

    def test_n02_always_pattern_may_start_with_the_system(self):
        self.assertNotIn("N02", rules(req("The Robot shall carry one load at a time.", pattern="Always")))

    def test_n03_if_without_then(self):
        self.assertIn("N03", rules(req("IF the Gate jams, the Robot shall Stop.", pattern="Unwanted")))

    def test_n03_if_with_then_is_fine(self):
        self.assertNotIn("N03", rules(req("IF the Gate jams, THEN the Robot shall Stop.", pattern="Unwanted")))

    def test_n04_pattern_mismatch(self):
        self.assertIn("N04", rules(req(GOOD, pattern="State")))

    def test_n04_complex_pattern(self):
        text = "WHILE the Gate is open, WHEN a load is lifted, the Robot shall Stop."
        self.assertNotIn("N04", rules(req(text, pattern="Complex")))

    def test_n04_unknown_pattern_name(self):
        self.assertIn("N04", rules(req(GOOD, pattern="Trigger"), severity="error"))

    def test_n05_watch_list(self):
        self.assertIn("N05", rules(req("WHEN the Gate is opened, the Robot shall Stop quickly.")))

    def test_n05_multi_word_phrase(self):
        self.assertIn("N05", rules(req("WHEN the Gate is opened, the Robot shall Stop where possible.")))

    def test_n06_pronoun(self):
        self.assertIn("N06", rules(req("WHEN the Gate is opened, it shall Stop.")))

    def test_n07_unknown_capitalized_term(self):
        found = reqcheck.check_text(HEADER + req("IF the Safety PLC fails, THEN the Robot shall Stop.",
                                                 pattern="Unwanted"))
        messages = [f.message for f in found if f.rule == "N07"]
        self.assertEqual(messages, ["'Safety PLC' is capitalized but isn't in the glossary."])

    def test_n07_glossary_term_inflections_are_known(self):
        self.assertNotIn("N07", rules(req("WHEN a Gate is opened, all Robots shall remain Stopped.")))

    def test_n08_number_without_unit(self):
        self.assertIn("N08", rules(req("WHEN the Gate is opened, the Robot shall Stop within 2.")))

    def test_n08_number_with_unit_or_percent(self):
        text = "WHEN the Gate is opened, the Robot shall Stop within 2 seconds at 50% load."
        self.assertNotIn("N08", rules(req(text)))

    def test_n08_open_number_in_brackets_keeps_its_unit_check(self):
        self.assertNotIn("N08", rules(req("WHEN the Gate is opened, the Robot shall Stop within [2] seconds.")))
        self.assertIn("N08", rules(req("WHEN the Gate is opened, the Robot shall Stop within [2].")))

    def test_n08_custom_unit_from_header(self):
        text = "WHEN the Gate is opened, the Robot shall drop no more than 1 crate."
        self.assertIn("N08", rules(req(text)))
        found = reqcheck.check_text(HEADER + "Units: crate, crates\n" + req(text))
        self.assertNotIn("N08", [f.rule for f in found])


class FieldRules(unittest.TestCase):

    def test_n09_low_needs_verify(self):
        bare = f"\nID: R1\nText: {GOOD}\nPattern: Event\nRisk: Low\n"
        found = reqcheck.check_text(HEADER + bare)
        self.assertTrue(any(f.rule == "N09" and "Verify" in f.message for f in found))
        self.assertNotIn("N09", rules(req(GOOD)))

    def test_old_notation_header_is_still_read(self):
        old = HEADER.replace("Tenet: 0.1", "Notation: 0.1")
        self.assertEqual(reqcheck.parse(old + req(GOOD)).version, "0.1")
        self.assertEqual(reqcheck.check_text(old + req(GOOD)), [])

    def test_n09_medium_needs_source_and_verify(self):
        self.assertIn("N09", rules(req(GOOD, risk="Medium")))
        extra = "Source: workshop\nVerify: Test: open the Gate.\n"
        self.assertNotIn("N09", rules(req(GOOD, risk="Medium", extra=extra)))

    def test_n09_high_also_needs_why(self):
        extra = "Source: workshop\nVerify: Test: open the Gate.\nTable: none, no states here\n"
        self.assertIn("N09", rules(req(GOOD, risk="High", extra=extra)))

    def test_n09_unknown_risk(self):
        self.assertIn("N09", rules(req(GOOD, risk="Severe")))

    def test_n10_duplicate_id(self):
        self.assertIn("N10", rules(req(GOOD) + req(GOOD)))

    def test_n16_terms_not_in_glossary(self):
        self.assertIn("N16", rules(req(GOOD, extra="Terms: Gate, Forklift\n")))

    def test_continuation_lines_join_the_text(self):
        rs = reqcheck.parse(HEADER + "\nID: R1\nText: WHEN the Gate is opened,\n  every Robot shall Stop.\n")
        self.assertEqual(rs.requirements[0].get("Text"),
                         "WHEN the Gate is opened, every Robot shall Stop.")


TABLE = """States: Moving, Stopped
Events: Gate opens, Resume pressed

State table:
  Moving | Gate opens | Stopped | R1
  Moving | Resume pressed | Same |
  Stopped | Gate opens | Same | R1
  Stopped | Resume pressed | Moving |
"""

HIGH = "Source: workshop\nWhy: people enter by the Gate.\nVerify: Test: open the Gate.\n"


class TableRules(unittest.TestCase):

    def test_complete_table_is_clean(self):
        # A table with no guards is well formed; N20 only says its clashes can't be checked.
        self.assertEqual(rules(TABLE + req(GOOD, risk="High", extra=HIGH)), ["N20"])

    def test_n11_high_risk_not_in_table(self):
        self.assertIn("N11", rules(req(GOOD, risk="High", extra=HIGH)))

    def test_n11_table_none_with_reason(self):
        extra = HIGH + "Table: none, this behavior has no states\n"
        self.assertNotIn("N11", rules(req(GOOD, risk="High", extra=extra)))

    def test_n12_unknown_next_state(self):
        bad = TABLE.replace("Moving | Gate opens | Stopped", "Moving | Gate opens | Parked")
        self.assertIn("N12", rules(bad + req(GOOD, risk="High", extra=HIGH)))

    def test_n12_row_names_unknown_requirement(self):
        bad = TABLE.replace("Stopped | Gate opens | Same | R1", "Stopped | Gate opens | Same | R9")
        self.assertIn("N12", rules(bad + req(GOOD, risk="High", extra=HIGH)))

    def test_n13_empty_cell(self):
        bad = TABLE.replace("  Stopped | Resume pressed | Moving |\n", "")
        self.assertIn("N13", rules(bad + req(GOOD, risk="High", extra=HIGH)))

    def test_n14_no_way_out(self):
        bad = TABLE.replace("Stopped | Resume pressed | Moving", "Stopped | Resume pressed | Same")
        self.assertIn("N14", rules(bad + req(GOOD, risk="High", extra=HIGH)))

    def test_n15_open_values_listed(self):
        bad = TABLE.replace("Moving | Resume pressed | Same", "Moving | Resume pressed | [owner]")
        found = reqcheck.check_text(HEADER + bad + req(GOOD, risk="High", extra=HIGH))
        self.assertEqual([f.severity for f in found if f.rule == "N15"], ["info"])


class CommandLine(unittest.TestCase):

    def run_cli(self, name):
        path = os.path.join(NOTATION, "examples", name)
        return subprocess.run([sys.executable, os.path.join(NOTATION, "reqcheck.py"), path],
                              capture_output=True, text=True)

    def test_exit_code_zero_without_errors(self):
        result = self.run_cli("robot.tenet")
        self.assertEqual(result.returncode, 0)
        self.assertIn("0 errors, 1 warnings", result.stdout)

    def test_exit_code_one_with_errors(self):
        self.assertEqual(self.run_cli("robot_flawed.tenet").returncode, 1)


# ---------------------------------------------------------------- 0.2 guards (N17)

GUARDED = """Tenet: 0.2
System: Robot

Glossary:
  Robot: one warehouse robot.
  Gate: the only door into the Zone.
  Zone: the fenced work area.
  Stop: come to a full stop and hold position.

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
"""


def guarded(text=GUARDED):
    return reqcheck.check_text(text + req(GOOD, risk="High", extra=HIGH))


def n17(found):
    return [f for f in found if f.rule == "N17"]


class GuardRules(unittest.TestCase):

    def test_overlapping_events_with_different_next_states_warn(self):
        found = n17(guarded())
        self.assertEqual([f.where for f in found],
                         ["Moving | Gate opens + Battery low", "Docking | Gate opens + Battery low"])
        self.assertEqual({f.severity for f in found}, {"error"})
        self.assertIn("battery_low true, gate_open true", found[0].message)

    def test_same_next_state_is_no_conflict(self):
        # Stopped: both rows say Same, so they agree.
        self.assertNotIn("Stopped | Gate opens + Battery low", [f.where for f in n17(guarded())])

    def test_same_means_the_row_state(self):
        text = GUARDED.replace("Moving | Battery low | Docking |", "Moving | Battery low | Stopped |")
        self.assertNotIn("Moving | Gate opens + Battery low", [f.where for f in n17(guarded(text))])

    def test_disjoint_guards_are_no_conflict(self):
        text = GUARDED.replace("Battery low: battery_low", "Battery low: battery_low and not gate_open")
        self.assertEqual(n17(guarded(text)), [])

    def test_priorities_settle_a_conflict(self):
        text = GUARDED.replace("\nState table:", "\nPriorities:\n  Moving: Gate opens > Battery low\n"
                               "  Docking: Gate opens > Battery low\n\nState table:")
        found = guarded(text)
        self.assertEqual(n17(found), [])
        self.assertEqual([f for f in found if f.rule == "N00"], [])

    def test_open_and_na_rows_are_skipped(self):
        text = GUARDED.replace("Moving | Battery low | Docking |", "Moving | Battery low | [owner] |")
        text = text.replace("Docking | Battery low | Same |", "Docking | Battery low | n/a |")
        self.assertEqual(n17(guarded(text)), [])

    def test_event_without_a_guard_warns(self):
        text = GUARDED.replace("  Battery low: battery_low\n", "")
        found = n17(guarded(text))
        self.assertEqual([f.where for f in found], ["Battery low"])
        self.assertIn("has no guard", found[0].message)
        self.assertEqual(found[0].severity, "warning")

    def test_unreadable_guard_is_n00(self):
        text = GUARDED.replace("Battery low: battery_low", "Battery low: battery_low and (gate_open")
        found = [f for f in guarded(text) if f.rule == "N00"]
        self.assertEqual(len(found), 1)
        self.assertIn("no matching ')'", found[0].message)

    def test_guard_with_unknown_input_is_n00(self):
        text = GUARDED.replace("Battery low: battery_low", "Battery low: battery_flat")
        found = [f for f in guarded(text) if f.rule == "N00"]
        self.assertIn("battery_flat, which isn't in Inputs", found[0].message)

    def test_guard_for_unknown_event_is_n00(self):
        text = GUARDED.replace("  Battery low: battery_low\n", "  Battery low: battery_low\n  Fire alarm: gate_open\n")
        self.assertIn("isn't in Events", [f for f in guarded(text) if f.rule == "N00"][0].message)

    def test_guards_need_inputs(self):
        text = GUARDED.replace("Inputs: gate_open, battery_low\n", "")
        messages = [f.message for f in guarded(text) if f.rule == "N00"]
        self.assertIn("guards need an Inputs header.", messages)

    def test_priority_naming_unknown_event_is_n00(self):
        text = GUARDED.replace("\nState table:", "\nPriorities:\n  Moving: Gate opens > Fire alarm\n\nState table:")
        self.assertIn("'Fire alarm', which isn't in Events", " ".join(f.message for f in guarded(text)))

    def test_guard_operators_and_constants(self):
        tree = reqcheck.parse_guard("not (a or b) and true")
        self.assertTrue(reqcheck.eval_guard(tree, {"a": False, "b": False}))
        self.assertFalse(reqcheck.eval_guard(tree, {"a": True, "b": False}))
        self.assertEqual(reqcheck.guard_names(tree), {"a", "b"})

    def test_too_many_inputs_are_not_enumerated(self):
        names = [f"x{n}" for n in range(reqcheck.MAX_GUARD_INPUTS + 1)]
        text = GUARDED.replace("Inputs: gate_open, battery_low", "Inputs: gate_open, battery_low, " + ", ".join(names))
        text = text.replace("Battery low: battery_low", "Battery low: " + " and ".join(names))
        found = [f for f in n17(guarded(text)) if " + " in f.where]
        self.assertIn("overlap not checked", found[0].message)
        self.assertEqual(found[0].severity, "warning")

    def test_a_set_without_guards_is_unchanged(self):
        found = reqcheck.check_text(HEADER + TABLE + req(GOOD, risk="High", extra=HIGH))
        self.assertEqual(n17(found), [])

    def test_guard_examples(self):
        def cli(name):
            path = os.path.join(NOTATION, "examples", name)
            return subprocess.run([sys.executable, os.path.join(NOTATION, "reqcheck.py"), path],
                                  capture_output=True, text=True)
        raw, settled = cli("robot_guards.tenet"), cli("robot_guards_settled.tenet")
        self.assertEqual(raw.returncode, 1)  # a clash fails the check
        self.assertIn("2 errors, 0 warnings", raw.stdout)
        self.assertIn("0 errors, 0 warnings, 0 open values", settled.stdout)


# ---------------------------------------------------------------- 0.3 draft (N18, N19)

def rule(found, name):
    return [f for f in found if f.rule == name]


class NaAndPriorityRules(unittest.TestCase):

    def test_na_row_whose_event_can_happen_warns(self):
        text = GUARDED.replace("Docking | Battery low | Same |", "Docking | Battery low | n/a |")
        found = rule(guarded(text), "N18")
        self.assertEqual([f.where for f in found], ["Docking | Battery low"])
        self.assertEqual(found[0].severity, "warning")
        self.assertIn("battery_low true", found[0].message)

    def test_na_row_whose_guard_never_holds_is_fine(self):
        text = GUARDED.replace("Battery low: battery_low", "Battery low: battery_low and not battery_low")
        text = text.replace("Docking | Battery low | Same |", "Docking | Battery low | n/a |")
        self.assertEqual(rule(guarded(text), "N18"), [])

    def test_na_rows_without_guards_are_read_as_in_0_1(self):
        text = GUARDED.split("Inputs:")[0] + "State table:" + GUARDED.split("State table:")[1]
        text = text.replace("Docking | Battery low | Same |", "Docking | Battery low | n/a |")
        self.assertEqual(rule(guarded(text), "N18"), [])

    def test_second_priority_line_for_a_state_warns(self):
        text = GUARDED.replace("\nState table:", "\nPriorities:\n  Moving: Gate opens > Battery low\n"
                               "  Moving: Battery low > Gate opens\n\nState table:")
        found = guarded(text)
        n19 = rule(found, "N19")
        self.assertEqual(len(n19), 1)
        self.assertIn("second priority line for Moving", n19[0].message)
        # The first line still counts, so Moving's clash stays settled.
        self.assertNotIn("Moving | Gate opens + Battery low", [f.where for f in n17(found)])

    def test_event_named_twice_in_a_priority_line_warns(self):
        text = GUARDED.replace("\nState table:", "\nPriorities:\n  Moving: Gate opens > Battery low > Gate opens\n\nState table:")
        n19 = rule(guarded(text), "N19")
        self.assertEqual(len(n19), 1)
        self.assertIn("Gate opens more than once", n19[0].message)

    def test_settled_example_stays_clean(self):
        path = os.path.join(os.path.dirname(__file__), "..", "examples", "robot_guards_settled.tenet")
        with open(path) as f:
            self.assertEqual(reqcheck.check_text(f.read()), [])


if __name__ == "__main__":
    unittest.main()


# ---------------------------------------------------------------- 0.3 draft (N20)

class NoGuardsRule(unittest.TestCase):

    def test_table_without_guards_warns_once(self):
        found = rule(reqcheck.check_text(HEADER + TABLE + req(GOOD, risk="High", extra=HIGH)), "N20")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].severity, "warning")
        self.assertEqual(found[0].where, "State table")
        self.assertIn("no guards", found[0].message)

    def test_guarded_set_has_no_n20(self):
        self.assertEqual(rule(guarded(), "N20"), [])

    def test_partly_guarded_set_gets_n17_not_n20(self):
        text = GUARDED.replace("  Battery low: battery_low\n", "")
        found = guarded(text)
        self.assertEqual(rule(found, "N20"), [])
        self.assertEqual([f.where for f in n17(found)], ["Battery low"])

    def test_no_n20_when_no_state_has_two_next_states(self):
        text = GUARDED.replace("Inputs: gate_open, battery_low\n", "")
        text = text.replace("Guards:\n  Gate opens: gate_open\n  Battery low: battery_low\n", "")
        # Every state's rows agree, apart from n/a and open values, so no clash is possible.
        for old, new in (("Moving | Battery low | Docking |", "Moving | Battery low | [owner] |"),
                         ("Docking | Gate opens | Stopped | R1", "Docking | Gate opens | n/a | R1")):
            text = text.replace(old, new)
        found = reqcheck.check_text(text + req(GOOD, risk="High", extra=HIGH))
        self.assertEqual(rule(found, "N20"), [])

    def test_set_without_a_table_has_no_n20(self):
        self.assertNotIn("N20", rules(req(GOOD)))

    def test_n20_names_the_states(self):
        found = rule(reqcheck.check_text(HEADER + TABLE + req(GOOD, risk="High", extra=HIGH)), "N20")
        self.assertIn("Moving", found[0].message)


# ---------------------------------------------------------------- 0.4 draft (exact N17)

THIRD = GUARDED.replace("Events: Gate opens, Battery low", "Events: Gate opens, Battery low, Alarm") \
    .replace("  Battery low: battery_low\n", "  Battery low: battery_low\n  Alarm: battery_low\n") \
    .replace("\nState table:", "\nPriorities:\n  Moving: Alarm > Battery low\n  Docking: Gate opens > Battery low > Alarm\n\nState table:") \
    .replace("  Moving | Battery low | Docking |\n",
             "  Moving | Battery low | Docking |\n  Moving | Alarm | Stopped |\n") \
    .replace("  Stopped | Battery low | Same |\n", "  Stopped | Battery low | Same |\n  Stopped | Alarm | Same |\n") \
    .replace("  Docking | Battery low | Same |\n", "  Docking | Battery low | Same |\n  Docking | Alarm | Same |\n")


class ExactClashRule(unittest.TestCase):

    def test_clash_that_a_higher_event_always_settles_is_not_reported(self):
        # In Moving, whenever Gate opens and Battery low both hold, Alarm holds too,
        # beats Battery low, and agrees with Gate opens: every step has one next state.
        self.assertEqual(n17(guarded(THIRD)), [])

    def test_clash_is_reported_when_the_higher_event_can_be_absent(self):
        text = THIRD.replace("  Alarm: battery_low\n", "  Alarm: battery_low and not gate_open\n")
        found = n17(guarded(text))
        self.assertEqual([f.where for f in found], ["Moving | Gate opens + Battery low"])
        self.assertIn("battery_low true, gate_open true", found[0].message)

    def test_pairwise_check_would_have_reported_it(self):
        # The 0.2 reading, one pair at a time, still finds the overlap.
        rs = reqcheck.parse(THIRD + req(GOOD, risk="High", extra=HIGH))
        trees = {e: reqcheck.parse_guard(t) for e, (t, _) in rs.guards.items()}
        rows = [r for r in rs.table if r.state == "Moving"]
        found = []
        reqcheck._check_state_pairs("Moving", rows, rs.priorities["Moving"][0], trees, found.append)
        self.assertEqual([f.where for f in found], ["Moving | Gate opens + Battery low"])

    def test_clean_check_means_every_step_has_one_next_state(self):
        # Theorem 3 both ways, on small random tables: N17 is silent exactly when
        # every step of every state has one next state.
        import itertools
        import random
        rnd = random.Random(7)
        states, events, inputs = ["A", "B", "C"], ["E1", "E2", "E3"], ["x", "y", "z"]
        atoms = inputs + [f"not {i}" for i in inputs]
        for _ in range(300):
            guards = {e: " and ".join(rnd.sample(atoms, rnd.randint(1, 2))) for e in events}
            rows = [(s, e, rnd.choice(states + ["Same"])) for s in states for e in events]
            prios = {s: rnd.sample(events, rnd.randint(0, 3)) for s in states}
            text = ("Tenet: 0.3\nSystem: Robot\n\nStates: A, B, C\nEvents: E1, E2, E3\n"
                    "Inputs: x, y, z\n\nGuards:\n" + "".join(f"  {e}: {g}\n" for e, g in guards.items())
                    + "\nPriorities:\n" + "".join(f"  {s}: {' > '.join(o)}\n" for s, o in prios.items() if o)
                    + "\nState table:\n" + "".join(f"  {s} | {e} | {n} |\n" for s, e, n in rows))
            rs = reqcheck.parse(text)
            trees = {e: reqcheck.parse_guard(t) for e, (t, _) in rs.guards.items()}
            settled = True
            for s in states:
                order = rs.priorities.get(s, ([], 0))[0]
                nxt = {e: (s if n == "Same" else n) for st, e, n in rows if st == s}
                for bits in itertools.product([False, True], repeat=3):
                    v = dict(zip(inputs, bits))
                    hold = [e for e in events if reqcheck.eval_guard(trees[e], v)]
                    top = {nxt[e] for e in hold if not any(reqcheck._beats(order, o, e) for o in hold)}
                    settled = settled and len(top) <= 1
            self.assertEqual(n17(reqcheck.check(rs)) == [], settled, text)


# ---------------------------------------------------------------- 0.4 draft (ambiguity score)

def amb(text):
    return reqcheck.ambiguity(reqcheck.parse(text + req(GOOD, risk="High", extra=HIGH)))


class AmbiguityScore(unittest.TestCase):

    def test_each_unsettled_clash_leaves_one_bit(self):
        a = amb(GUARDED)
        self.assertEqual(a["states"], {"Moving": 1.0, "Stopped": 0.0, "Docking": 1.0})
        self.assertEqual(a["bits"], 2.0)

    def test_settled_set_leaves_nothing_open(self):
        text = GUARDED.replace("\nState table:", "\nPriorities:\n  Moving: Gate opens > Battery low\n"
                               "  Docking: Gate opens > Battery low\n\nState table:")
        self.assertEqual(amb(text)["bits"], 0.0)

    def test_open_next_state_counts_every_state(self):
        text = GUARDED.replace("Battery low: battery_low", "Battery low: battery_low and not gate_open")
        text = text.replace("Stopped | Battery low | Same |", "Stopped | Battery low | [owner] |")
        a = amb(text)
        self.assertEqual(a["states"]["Stopped"], 1.58)   # log2 of three states
        self.assertEqual(a["bits"], 1.58)

    def test_a_higher_event_that_always_holds_leaves_nothing_open(self):
        self.assertEqual(amb(THIRD)["bits"], 0.0)

    def test_no_guards_gives_no_score(self):
        a = reqcheck.ambiguity(reqcheck.parse(HEADER + TABLE + req(GOOD, risk="High", extra=HIGH)))
        self.assertIsNone(a["bits"])
        self.assertEqual(a["reason"], "the set has no guards")
        self.assertIsNone(reqcheck.ambiguity_line(reqcheck.parse(HEADER + TABLE)))

    def test_event_without_a_guard_gives_no_score(self):
        a = amb(GUARDED.replace("  Battery low: battery_low\n", ""))
        self.assertIsNone(a["bits"])
        self.assertIn("Battery low has no readable guard", a["reason"])

    def test_report_prints_the_score_before_the_counts(self):
        path = os.path.join(NOTATION, "examples", "robot_guards.tenet")
        out = subprocess.run([sys.executable, os.path.join(NOTATION, "reqcheck.py"), path],
                             capture_output=True, text=True).stdout.splitlines()
        self.assertEqual(out[-2], "Ambiguity: 2.00 bits left open in the state table (Moving 1.00, Docking 1.00).")
        self.assertTrue(out[-1].startswith("2 errors"))

    def test_ambiguity_flag_prints_json(self):
        import json
        path = os.path.join(NOTATION, "examples", "robot_guards_settled.tenet")
        out = subprocess.run([sys.executable, os.path.join(NOTATION, "reqcheck.py"), path, "--ambiguity"],
                             capture_output=True, text=True).stdout
        self.assertEqual(json.loads(out)["bits"], 0.0)


# ---------------------------------------------------------------- 0.4 draft (input rules, N21)

RULED = GUARDED.replace("\nGuards:", "\nInput rules:\n  not (gate_open and battery_low)\n\nGuards:")


class InputRules(unittest.TestCase):

    def test_rule_rules_out_the_clash(self):
        # The Gate can't open while the Battery is low, so the two events never share a step.
        found = guarded(RULED)
        self.assertEqual(n17(found), [])
        self.assertEqual([f for f in found if f.rule in ("N00", "N21")], [])

    def test_rule_reaches_the_score(self):
        self.assertEqual(amb(RULED)["bits"], 0.0)
        self.assertEqual(amb(GUARDED)["bits"], 2.0)

    def test_rule_through_another_input(self):
        # gate_open implies maintenance, and maintenance rules out battery_low.
        text = GUARDED.replace("Inputs: gate_open, battery_low", "Inputs: gate_open, battery_low, maintenance")
        text = text.replace("\nGuards:", "\nInput rules:\n  not gate_open or maintenance\n"
                            "  not (maintenance and battery_low)\n\nGuards:")
        self.assertEqual(n17(guarded(text)), [])

    def test_rule_on_one_line(self):
        text = GUARDED.replace("\nGuards:", "\nInput rules: not (gate_open and battery_low)\n\nGuards:")
        self.assertEqual(n17(guarded(text)), [])

    def test_na_row_whose_event_the_rules_rule_out_is_fine(self):
        text = RULED.replace("Battery low: battery_low", "Battery low: battery_low and gate_open")
        text = text.replace("Docking | Battery low | Same |", "Docking | Battery low | n/a |")
        self.assertEqual(rule(guarded(text), "N18"), [])

    def test_rules_that_can_never_hold_warn(self):
        text = RULED.replace("  not (gate_open and battery_low)\n",
                             "  not (gate_open and battery_low)\n  gate_open\n  battery_low\n")
        found = rule(guarded(text), "N21")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].severity, "warning")

    def test_unreadable_or_unknown_rule_is_n00(self):
        text = RULED.replace("  not (gate_open and battery_low)\n", "  not (gate_open and\n  door_shut\n")
        messages = [f.message for f in guarded(text) if f.rule == "N00"]
        self.assertTrue(any("can't be read" in m for m in messages))
        self.assertTrue(any("door_shut, which isn't in Inputs" in m for m in messages))

    def test_rules_need_inputs(self):
        text = RULED.replace("Inputs: gate_open, battery_low\n", "")
        self.assertIn("input rules need an Inputs header.", [f.message for f in guarded(text)])

    def test_witness_keeps_the_rules(self):
        text = GUARDED.replace("Inputs: gate_open, battery_low", "Inputs: gate_open, battery_low, maintenance")
        text = text.replace("\nGuards:", "\nInput rules:\n  not gate_open or maintenance\n\nGuards:")
        found = n17(guarded(text))
        self.assertIn("maintenance true", found[0].message)


# ---------------------------------------------------------------- 0.4 draft (sources for input rules, N22)

class InputRuleSources(unittest.TestCase):

    def test_rule_without_a_source_warns(self):
        found = rule(guarded(RULED), "N22")
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].severity, "warning")
        self.assertIn("not (gate_open and battery_low)", found[0].message)

    def test_rule_with_a_source_is_quiet_and_still_applies(self):
        text = RULED.replace("  not (gate_open and battery_low)\n",
                             "  not (gate_open and battery_low) | source: site safety officer"
                             " | why: the Gate locks while a Robot charges\n")
        found = guarded(text)
        self.assertEqual(rule(found, "N22"), [])
        self.assertEqual(n17(found), [])
        self.assertEqual([f for f in found if f.rule == "N00"], [])

    def test_split_rule_reads_the_fields(self):
        cond, fields, bad = reqcheck.split_rule("not a | Source: ops lead | why: shared relay | oops")
        self.assertEqual(cond, "not a")
        self.assertEqual(fields, {"source": "ops lead", "why": "shared relay"})
        self.assertEqual(bad, ["oops"])

    def test_part_that_is_not_a_field_is_n00(self):
        text = RULED.replace("  not (gate_open and battery_low)\n",
                             "  not (gate_open and battery_low) | site safety officer\n")
        messages = [f.message for f in guarded(text) if f.rule == "N00"]
        self.assertTrue(any("'source: ...'" in m for m in messages))

    def test_open_source_is_an_open_value(self):
        text = RULED.replace("  not (gate_open and battery_low)\n",
                             "  not (gate_open and battery_low) | source: [site safety officer]\n")
        found = guarded(text)
        self.assertEqual(rule(found, "N22"), [])
        self.assertIn("open value in an input rule: [site safety officer]",
                      [f.message for f in rule(found, "N15")])


# ---------------------------------------------------------------- the 16-input limit is never silent

def wide(count):
    """GUARDED with `count` inputs in each state, no pair of guards over the limit:
    each guard uses about half of them."""
    names = [f"x{n}" for n in range(count - 2)]
    half = len(names) // 2
    return GUARDED.replace("Inputs: gate_open, battery_low",
                           "Inputs: gate_open, battery_low, " + ", ".join(names)) \
        .replace("Events: Gate opens, Battery low", "Events: Gate opens, Battery low, Alarm") \
        .replace("Gate opens: gate_open\n", "Gate opens: gate_open\n  Alarm: "
                 + " and ".join(names[half:]) + "\n") \
        .replace("Battery low: battery_low\n", "Battery low: battery_low and " + " and ".join(names[:half]) + "\n") \
        .replace("  Moving | Battery low | Docking |\n", "  Moving | Battery low | Docking |\n  Moving | Alarm | Docking |\n") \
        .replace("  Stopped | Battery low | Same |\n", "  Stopped | Battery low | Same |\n  Stopped | Alarm | Same |\n") \
        .replace("  Docking | Battery low | Same |\n", "  Docking | Battery low | Same |\n  Docking | Alarm | Same |\n")


def not_exact(found):
    return [(f.rule, f.where) for f in found if isinstance(f, reqcheck.NotExact)]


class InputLimit(unittest.TestCase):

    def test_sixteen_inputs_are_checked_on_every_step(self):
        found = guarded(wide(16))
        self.assertEqual(not_exact(found), [])
        self.assertTrue(n17(found))

    def test_seventeen_inputs_say_which_states_fell_back(self):
        found = guarded(wide(17))
        # Stopped has no two rows that lead apart, so nothing is lost there.
        self.assertEqual(not_exact(found), [("N17", "Moving"), ("N17", "Docking")])
        first = [f for f in found if isinstance(f, reqcheck.NotExact)][0]
        self.assertEqual(first.severity, "warning")
        self.assertIn("use 17 inputs, more than the 16", first.message)
        # The clashes themselves are still found, one pair at a time.
        self.assertIn("Moving | Gate opens + Battery low",
                      [f.where for f in found if f.severity == "error"])

    def test_na_row_over_the_limit_says_so(self):
        names = " and ".join(f"x{n}" for n in range(17))
        text = GUARDED.replace("Inputs: gate_open, battery_low",
                               "Inputs: gate_open, battery_low, " + names.replace(" and ", ", "))
        text = text.replace("Battery low: battery_low", "Battery low: " + names)
        text = text.replace("Stopped | Battery low | Same |", "Stopped | Battery low | n/a |")
        self.assertIn(("N18", "Stopped | Battery low"), not_exact(guarded(text)))

    def test_input_rules_over_the_limit_say_so(self):
        names = [f"x{n}" for n in range(17)]
        text = GUARDED.replace("Inputs: gate_open, battery_low",
                               "Inputs: gate_open, battery_low, " + ", ".join(names))
        text = text.replace("\nGuards:", "\nInput rules:\n  " + " or ".join(names)
                            + " | source: test\n\nGuards:")
        self.assertEqual(not_exact(guarded(text)), [("N21", "Input rules")])

    def test_the_fallback_misses_no_clash(self):
        # With the limit set to 2 of 3 inputs, every clash the exact check finds is
        # either reported by the pairwise check or named as a pair it couldn't check.
        import random
        from unittest import mock
        rnd = random.Random(11)
        states, events, inputs = ["A", "B"], ["E1", "E2", "E3"], ["x", "y", "z"]
        atoms = inputs + [f"not {i}" for i in inputs]
        clashes = extra = 0
        for _ in range(1500):
            text = ("Tenet: 0.4\nSystem: Robot\n\nStates: A, B\nEvents: E1, E2, E3\nInputs: x, y, z\n\n"
                    + ("Input rules: not (x and y) | source: test\n\n" if rnd.random() < 0.3 else "")
                    + "Guards:\n" + "".join(f"  {e}: {rnd.choice([' and ', ' or ']).join(rnd.sample(atoms, rnd.randint(1, 2)))}\n"
                                            for e in events)
                    + "\nPriorities:\n" + "".join(f"  {s}: {' > '.join(rnd.sample(events, 2))}\n" for s in states)
                    + "\nState table:\n" + "".join(f"  {s} | {e} | {rnd.choice(states)} |\n"
                                                    for s in states for e in events))
            exact = {f.where for f in n17(reqcheck.check_text(text)) if f.severity == "error"}
            with mock.patch.object(reqcheck, "MAX_GUARD_INPUTS", 2):
                found = n17(reqcheck.check_text(text))
            reported = {f.where for f in found}
            self.assertLessEqual(exact, reported, text)
            clashes += len(exact)
            extra += len({f.where for f in found if f.severity == "error"} - exact)
        self.assertGreater(clashes, 100)
        self.assertGreater(extra, 0)   # it does report clashes a third event settles

    def run_cli(self, text, *flags):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "set.tenet")
            with open(path, "w", encoding="utf-8") as f:
                f.write(text + req(GOOD, risk="High", extra=HIGH))
            return subprocess.run([sys.executable, os.path.join(NOTATION, "reqcheck.py"), path, *flags],
                                  capture_output=True, text=True)

    def test_require_exact_fails_a_set_with_no_errors(self):
        order = "Gate opens > Battery low > Alarm\n"
        text = wide(17).replace("\nGuards:", f"\nPriorities:\n  Docking: {order}\nGuards:")
        # Moving keeps two events that can't hold together, so it has a pair to check.
        text = text.replace("Gate opens: gate_open\n", "Gate opens: gate_open and not x0 and not x14\n")
        text = text.replace("Stopped | Battery low | Same", "Stopped | Battery low | Moving") \
            .replace("Stopped | Alarm | Same", "Stopped | Alarm | Moving")
        plain = self.run_cli(text)
        self.assertEqual(plain.returncode, 0, plain.stdout)
        strict = self.run_cli(text, "--require-exact")
        self.assertEqual(strict.returncode, 1)
        self.assertEqual(strict.stdout.splitlines()[-1], plain.stdout.splitlines()[-1])
        self.assertIn("Not exact: 2 parts of the check", strict.stderr)

    def test_require_exact_passes_within_the_limit(self):
        with open(os.path.join(NOTATION, "examples", "robot_guards_settled.tenet"), encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(reqcheck.gate(reqcheck.parse(text), reqcheck.check_text(text),
                                       require_exact=True), [])

    def test_unknown_option_is_refused(self):
        # A misspelt gate must not pass for one that ran.
        result = self.run_cli(GUARDED, "--require-exat")
        self.assertEqual(result.returncode, 2)
        self.assertIn("Unknown option --require-exat", result.stderr)


# ---------------------------------------------------------------- limits for a build

class AmbiguityLimit(unittest.TestCase):

    # Settled but for 2 open bits, with no error: the two events agree wherever they meet.
    OPEN = GUARDED.replace("Moving | Battery low | Docking |", "Moving | Battery low | [Docking?] |") \
        .replace("Docking | Battery low | Same |", "Docking | Battery low | Stopped |") \
        .replace("Stopped | Battery low | Same |", "Stopped | Battery low | Moving |") \
        .replace("Battery low: battery_low\n", "Battery low: battery_low and not gate_open\n")

    def run_cli(self, text, *flags):
        return InputLimit.run_cli(self, text, *flags)

    def test_without_a_limit_open_bits_never_fail(self):
        result = self.run_cli(self.OPEN)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("Ambiguity: 1.58 bits", result.stdout)
        self.assertEqual(result.stderr, "")

    def test_limit_fails_above_and_passes_at(self):
        over = self.run_cli(self.OPEN, "--max-ambiguity", "1.5")
        self.assertEqual(over.returncode, 1)
        self.assertIn("Too ambiguous: 1.58 bits left open, and the limit is 1.5 (Moving 1.58).", over.stderr)
        self.assertEqual(self.run_cli(self.OPEN, "--max-ambiguity", "1.58").returncode, 0)

    def test_strict_is_zero_bits_unless_a_limit_is_given(self):
        self.assertEqual(self.run_cli(self.OPEN, "--strict").returncode, 1)
        self.assertEqual(self.run_cli(self.OPEN, "--strict", "--max-ambiguity", "2").returncode, 0)

    def test_settled_set_passes_strict(self):
        path = os.path.join(NOTATION, "examples", "robot_guards_settled.tenet")
        result = subprocess.run([sys.executable, os.path.join(NOTATION, "reqcheck.py"), path, "--strict"],
                                capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stderr), (0, ""))

    def test_a_table_with_no_score_fails_the_limit(self):
        path = os.path.join(NOTATION, "examples", "robot.tenet")
        result = subprocess.run([sys.executable, os.path.join(NOTATION, "reqcheck.py"), path,
                                 "--max-ambiguity", "99"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        self.assertIn("the score can't be given", result.stderr)
        self.assertIn("the set has no guards", result.stderr)

    def test_a_set_with_no_table_has_nothing_to_score(self):
        rs = reqcheck.parse(HEADER + req(GOOD))
        self.assertEqual(reqcheck.gate(rs, reqcheck.check(rs), True, 0), [])

    def test_a_state_over_the_input_limit_fails_the_limit(self):
        rs = reqcheck.parse(wide(17))
        self.assertIn("more than 16 inputs", reqcheck.gate(rs, [], max_ambiguity=50)[0])

    def test_json_stays_readable(self):
        import json
        result = self.run_cli(self.OPEN, "--json", "--strict")
        self.assertEqual(result.returncode, 1)
        self.assertTrue(json.loads(result.stdout))

    def test_a_bad_limit_is_refused(self):
        for value in (["-1"], ["lots"], ["nan"], ["inf"], []):
            result = self.run_cli(self.OPEN, "--max-ambiguity", *value)
            self.assertEqual(result.returncode, 2, value)
            self.assertIn("needs a number of bits", result.stderr)


class RuleLists(unittest.TestCase):

    def test_every_page_that_lists_the_rules_lists_them_all(self):
        import re
        with open(os.path.join(NOTATION, "reqcheck.py"), encoding="utf-8") as f:
            rules = set(re.findall(r'(?:Finding|NotExact)\("(N\d\d)"', f.read()))
        self.assertEqual(rules, {f"N{n:02d}" for n in range(23)})
        for page, row in (("SPEC.md", r"^\| (N\d\d) \|"), ("README.md", r"^\| (N\d\d) \|"),
                          (os.path.join("..", "README.md"), r"\*\*(N\d\d)\*\*")):
            with open(os.path.join(NOTATION, page), encoding="utf-8") as f:
                listed = re.findall(row, f.read(), re.MULTILINE)
            self.assertEqual(sorted(listed), sorted(rules), page)

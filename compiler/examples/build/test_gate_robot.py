"""Acceptance tests compiled from gate_robot.tenet.

Don't edit this file by hand: change the requirements and compile again.
Write the steps in steps_gate_robot.py.
"""
# Compiled by reqcompile 0.1 from gate_robot.tenet (notation 0.1, source sha256 453e5a6977bb9847).
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import steps_gate_robot as steps  # noqa: E402


class Requirements(unittest.TestCase):

    def test_R1_the_robot_shall_travel_at_no_more_than(self):
        """The Robot shall travel at no more than 1.5 metres per second.

        Covers: R1
        Risk: High
        Verify: Test: command full speed and measure the top speed.
        """
        world = steps.World()
        steps.then_the_robot_shall_travel_at_no_more_than_n_metres_per_second(world, 1.5)

    def test_R8_the_robot_has_not_received_a_heartbeat(self):
        """IF the Robot has not received a Heartbeat for 3 seconds, THEN the Robot shall Stop.

        Covers: R8
        Risk: High
        Verify: Test: stop the Heartbeat during a run.
        """
        world = steps.World()
        steps.when_the_robot_has_not_received_a_heartbeat_for_n_seconds(world, 3)
        steps.then_the_robot_shall_stop(world)

    def test_R12_the_gate_is_opened(self):
        """WHEN the Gate is opened, the Robot shall Stop.

        Covers: R12
        Risk: High
        Verify: Test: open the Gate during a run.
        """
        world = steps.World()
        steps.when_the_gate_is_opened(world)
        steps.then_the_robot_shall_stop(world)

    def test_R14_the_gate_is_open(self):
        """WHILE the Gate is open, the Robot shall ignore Resume.

        Covers: R14
        Risk: High
        Verify: Test: press Resume with the Gate open.
        """
        world = steps.World()
        steps.given_the_gate_is_open(world)
        steps.then_the_robot_shall_ignore_resume(world)

    def test_R20_the_robot_stops(self):
        """WHEN the Robot Stops, the Operator app shall show the reason for the Stop.

        Covers: R20
        Risk: Medium
        Verify: Test: open the Gate during a run and read the Operator app.
        """
        world = steps.World()
        steps.when_the_robot_stops(world)
        steps.then_the_operator_app_shall_show_the_reason_for_the_stop(world)


class StateTable(unittest.TestCase):

    def test_R12_table_moving_gate_opens(self):
        """State table: Moving | Gate opens -> Stopped

        Covers: R12
        """
        world = steps.World()
        steps.given_state(world, 'Moving')
        steps.when_event(world, 'Gate opens')
        steps.then_state(world, 'Stopped')

    def test_R8_table_moving_heartbeat_lost_3_s(self):
        """State table: Moving | Heartbeat lost 3 s -> Stopped

        Covers: R8
        """
        world = steps.World()
        steps.given_state(world, 'Moving')
        steps.when_event(world, 'Heartbeat lost 3 s')
        steps.then_state(world, 'Stopped')

    def test_table_moving_resume_pressed(self):
        """State table: Moving | Resume pressed -> Same

        Covers: none
        """
        world = steps.World()
        steps.given_state(world, 'Moving')
        steps.when_event(world, 'Resume pressed')
        steps.then_state(world, 'Moving')

    def test_R12_table_stopped_gate_opens(self):
        """State table: Stopped | Gate opens -> Same

        Covers: R12
        """
        world = steps.World()
        steps.given_state(world, 'Stopped')
        steps.when_event(world, 'Gate opens')
        steps.then_state(world, 'Stopped')

    def test_R8_table_stopped_heartbeat_lost_3_s(self):
        """State table: Stopped | Heartbeat lost 3 s -> Same

        Covers: R8
        """
        world = steps.World()
        steps.given_state(world, 'Stopped')
        steps.when_event(world, 'Heartbeat lost 3 s')
        steps.then_state(world, 'Stopped')

    def test_R14_table_stopped_resume_pressed(self):
        """State table: Stopped | Resume pressed -> Moving
        Note: only if the Gate is closed

        Covers: R14
        """
        world = steps.World()
        steps.given_state(world, 'Stopped')
        steps.when_event(world, 'Resume pressed')
        steps.then_state(world, 'Moving')


if __name__ == "__main__":
    unittest.main()

"""Steps for the tests compiled from gate_robot.tenet.

This file is yours: write each step so it acts on, or checks, the system.
The compiler adds stubs for new steps and never changes a step that
is already here.

In this example the steps are written against robot_sim.py, the invented
robot in compiler/examples, the way a team would write them by hand.
"""
# Compiled by reqcompile 0.1 from gate_robot.tenet (notation 0.1, source sha256 8d98a0f81328db6e).
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from robot_sim import OperatorApp, Robot  # noqa: E402


def check(condition, message):
    if not condition:
        raise AssertionError(message)


class World:
    """Holds the system under test for one test. Set it up here."""

    def __init__(self):
        self.system = Robot()
        self.app = OperatorApp(self.system)
        self.system.resume()          # each test starts with the Robot on a run


def given_state(world, state):
    """GIVEN the system is in a state (used by state table)"""
    if state == "Stopped":
        world.system.stop("Operator pressed Stop")
    check(world.system.state == state, f"could not put the Robot in {state}")


def given_the_gate_is_open(world):
    """GIVEN the Gate is open (used by R14)"""
    world.system.open_gate()


def then_state(world, state):
    """THEN the system is in a state (used by state table)"""
    check(world.system.state == state, f"expected {state}, found {world.system.state}")


def then_the_operator_app_shall_show_the_reason_for_the_stop(world):
    """THEN the Operator app shall show the reason for the Stop (used by R20)"""
    check(world.system.stop_reason and world.system.stop_reason in world.app.message(),
          f"the app shows '{world.app.message()}'")


def then_the_robot_shall_ignore_resume(world):
    """THEN the Robot shall ignore Resume (used by R14)"""
    world.system.resume()
    check(world.system.state == "Stopped", "the Robot moved with the Gate open")


def then_the_robot_shall_stop(world):
    """THEN the Robot shall Stop (used by R12, R8)"""
    check(world.system.state == "Stopped" and world.system.speed == 0.0, "the Robot is still moving")


def then_the_robot_shall_travel_at_no_more_than_n_metres_per_second(world, n):
    """THEN The Robot shall travel at no more than 1.5 metres per second (used by R1)"""
    world.system.command_speed(10.0)
    check(world.system.speed <= n, f"speed {world.system.speed} is over {n}")


def when_event(world, event):
    """WHEN an event in the state table happens (used by state table)"""
    if event == "Gate opens":
        world.system.open_gate()
    elif event == "Heartbeat lost 3 s":
        world.system.tick(3.0, heartbeat=False)
    elif event == "Resume pressed":
        world.system.resume()
    else:
        raise NotImplementedError(f"no step for the event '{event}'")


def when_the_gate_is_opened(world):
    """WHEN the Gate is opened (used by R12)"""
    world.system.open_gate()


def when_the_robot_has_not_received_a_heartbeat_for_n_seconds(world, n):
    """WHEN the Robot has not received a Heartbeat for 3 seconds (used by R8)"""
    world.system.tick(n, heartbeat=False)


def when_the_robot_stops(world):
    """WHEN the Robot Stops (used by R20)"""
    world.system.stop("Operator pressed Stop")

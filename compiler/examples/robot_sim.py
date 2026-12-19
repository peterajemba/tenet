"""A tiny invented warehouse robot, for showing the compiler end to end.

It stands in for the code that an engineer or an agent would build from
gate_robot.tenet. It is made up for teaching and controls nothing real.
"""

MAX_SPEED = 1.5            # metres per second (R1)
HEARTBEAT_TIMEOUT = 3.0    # seconds (R8)


class Robot:
    def __init__(self):
        self.state = "Stopped"
        self.speed = 0.0
        self.gate_open = False
        self.since_heartbeat = 0.0
        self.stop_reason = None

    def resume(self):
        """Resume, unless the Gate is open (R14). Returns True if the Robot moves."""
        if self.gate_open:
            return False
        self.state = "Moving"
        self.stop_reason = None
        return True

    def command_speed(self, metres_per_second):
        if self.state == "Moving":
            self.speed = min(metres_per_second, MAX_SPEED)

    def stop(self, reason):
        if self.state != "Stopped":
            self.state = "Stopped"
            self.speed = 0.0
            self.stop_reason = reason

    def open_gate(self):
        self.gate_open = True
        self.stop("Gate opened")

    def close_gate(self):
        self.gate_open = False

    def tick(self, seconds, heartbeat=True):
        """Let time pass, with or without Heartbeats from the Operator app."""
        self.since_heartbeat = 0.0 if heartbeat else self.since_heartbeat + seconds
        if self.since_heartbeat >= HEARTBEAT_TIMEOUT:
            self.stop("Heartbeat lost")


class OperatorApp:
    def __init__(self, robot):
        self.robot = robot

    def message(self):
        if self.robot.state == "Stopped" and self.robot.stop_reason:
            return f"Stopped: {self.robot.stop_reason}"
        return ""

Feature: gate_robot.tenet
  Compiled by reqcompile 0.1 from gate_robot.tenet (notation 0.1, source sha256 453e5a6977bb9847).

  @R1 @High
  Scenario: R1 The Robot shall travel at no more than 1.5 metres per second.
    Then The Robot shall travel at no more than 1.5 metres per second

  @R8 @High
  Scenario: R8 IF the Robot has not received a Heartbeat for 3 seconds, THEN the Robot shall Stop.
    When the Robot has not received a Heartbeat for 3 seconds
    Then the Robot shall Stop

  @R12 @High
  Scenario: R12 WHEN the Gate is opened, the Robot shall Stop.
    When the Gate is opened
    Then the Robot shall Stop

  @R14 @High
  Scenario: R14 WHILE the Gate is open, the Robot shall ignore Resume.
    Given the Gate is open
    Then the Robot shall ignore Resume

  @R20 @Medium
  Scenario: R20 WHEN the Robot Stops, the Operator app shall show the reason for the Stop.
    When the Robot Stops
    Then the Operator app shall show the reason for the Stop

  Scenario Outline: State table
    Given the system is <state>
    When <event>
    Then the system is <next>

    Examples:
      | state | event | next | covers |
      | Moving | Gate opens | Stopped | R12 |
      | Moving | Heartbeat lost 3 s | Stopped | R8 |
      | Moving | Resume pressed | Moving |  |
      | Stopped | Gate opens | Stopped | R12 |
      | Stopped | Heartbeat lost 3 s | Stopped | R8 |
      | Stopped | Resume pressed | Moving | R14 |

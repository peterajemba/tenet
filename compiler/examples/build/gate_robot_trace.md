# Trace: gate_robot.tenet

Compiled by reqcompile 0.1 from gate_robot.tenet (notation 0.1, source sha256 453e5a6977bb9847).

| ID | Risk | Tests | Verify |
|---|---|---|---|
| R1 | High | test_R1_the_robot_shall_travel_at_no_more_than | Test: command full speed and measure the top speed. |
| R8 | High | test_R8_the_robot_has_not_received_a_heartbeat, test_R8_table_moving_heartbeat_lost_3_s, test_R8_table_stopped_heartbeat_lost_3_s | Test: stop the Heartbeat during a run. |
| R12 | High | test_R12_the_gate_is_opened, test_R12_table_moving_gate_opens, test_R12_table_stopped_gate_opens | Test: open the Gate during a run. |
| R14 | High | test_R14_the_gate_is_open, test_R14_table_stopped_resume_pressed | Test: press Resume with the Gate open. |
| R20 | Medium | test_R20_the_robot_stops | Test: open the Gate during a run and read the Operator app. |

State table cells that no requirement names:

- test_table_moving_resume_pressed

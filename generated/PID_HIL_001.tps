# ============================================================
# Test Program Set (.tps) — autogenerado, NO editar a mano
# ============================================================
TEST_ID: PID_HIL_001
GENERATION_DATE: 2026-12-13T05:07:27Z
GENERATOR_VERSION: 1.0
DICTIONARY_VERSION: 1.0
SOURCE_EXCEL: PID_HIL_001.hilproc.json
SOURCE_DICTIONARY: commands.json
REQUIREMENTS: REQ-PID-001, REQ-PID-002, REQ-PID-010, REQ-PID-020, REQ-PID-030, REQ-PID-040, REQ-PID-041, REQ-PID-050, REQ-PID-060
STEP_COUNT: 28

BEGIN_TEST

STEP 1:
  COMMAND: PID_HELLO
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: store_as='fw_id'
  REQUIREMENT: REQ-PID-001
  NOTES: Identificar firmware
  CODE:
    ctx.values['fw_id'] = ctx.arduino.hello()
  END_STEP

STEP 2:
  COMMAND: VERIFY_CONTAINS
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: value_name='fw_id', substring='PID_DUT'
  REQUIREMENT: REQ-PID-001
  CODE:
    _actual = str(ctx.values['fw_id'])
    _passed = 'PID_DUT' in _actual
    ctx.results.append({'command': 'VERIFY_CONTAINS', 'value_name': 'fw_id', 'actual': _actual, 'expected': 'PID_DUT', 'tolerance': 0, 'delta': 0, 'pass': _passed})
    assert _passed, f'VERIFY_CONTAINS failed: {'PID_DUT'!r} not in {_actual!r}'
  END_STEP

STEP 3:
  COMMAND: PID_RESET
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: -
  REQUIREMENT: REQ-PID-002
  NOTES: A estado conocido
  CODE:
    ctx.arduino.reset()
  END_STEP

STEP 4:
  COMMAND: PID_SET_SEED
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: seed=42
  REQUIREMENT: REQ-PID-002
  NOTES: Reproducible
  CODE:
    ctx.arduino.set_seed(42)
  END_STEP

STEP 5:
  COMMAND: PID_CLEAR_EVENTS
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: -
  REQUIREMENT: REQ-PID-002
  CODE:
    ctx.arduino.clear_events()
  END_STEP

STEP 6:
  COMMAND: PID_GET_STATE
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: store_as='state_before'
  REQUIREMENT: REQ-PID-010
  CODE:
    ctx.values['state_before'] = ctx.arduino.get_state()
  END_STEP

STEP 7:
  COMMAND: VERIFY_STRING_EQUALS
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: value_name='state_before', expected='IDLE'
  REQUIREMENT: REQ-PID-010
  NOTES: Tras RESET debe quedar IDLE
  CODE:
    _actual = str(ctx.values['state_before'])
    _passed = _actual == 'IDLE'
    ctx.results.append({'command': 'VERIFY_STRING_EQUALS', 'value_name': 'state_before', 'actual': _actual, 'expected': 'IDLE', 'tolerance': 0, 'delta': 0, 'pass': _passed})
    assert _passed, f'VERIFY_STRING_EQUALS failed: {_actual!r} != {'IDLE'!r}'
  END_STEP

STEP 8:
  COMMAND: PID_SET_AMBIENT
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: celsius=22.0
  REQUIREMENT: REQ-PID-020
  CODE:
    ctx.arduino.set_ambient(22.0)
  END_STEP

STEP 9:
  COMMAND: PID_SET_SETPOINT
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: celsius=45.0
  REQUIREMENT: REQ-PID-020
  NOTES: ΔT = 23 °C
  CODE:
    ctx.arduino.set_setpoint(45.0)
  END_STEP

STEP 10:
  COMMAND: PID_SET_GAINS
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: kp=8.0, ki=3.0, kd=0.5
  REQUIREMENT: REQ-PID-020
  NOTES: Ganancias nominales
  CODE:
    ctx.arduino.set_gains(8.0, 3.0, 0.5)
  END_STEP

STEP 11:
  COMMAND: PID_START
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: -
  REQUIREMENT: REQ-PID-030
  NOTES: IDLE → RUNNING
  CODE:
    ctx.arduino.start()
  END_STEP

STEP 12:
  COMMAND: PID_GET_STATE
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: store_as='state_running'
  REQUIREMENT: REQ-PID-030
  CODE:
    ctx.values['state_running'] = ctx.arduino.get_state()
  END_STEP

STEP 13:
  COMMAND: VERIFY_STRING_EQUALS
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: value_name='state_running', expected='RUNNING'
  REQUIREMENT: REQ-PID-030
  NOTES: Transición de estado OK
  CODE:
    _actual = str(ctx.values['state_running'])
    _passed = _actual == 'RUNNING'
    ctx.results.append({'command': 'VERIFY_STRING_EQUALS', 'value_name': 'state_running', 'actual': _actual, 'expected': 'RUNNING', 'tolerance': 0, 'delta': 0, 'pass': _passed})
    assert _passed, f'VERIFY_STRING_EQUALS failed: {_actual!r} != {'RUNNING'!r}'
  END_STEP

STEP 14:
  COMMAND: PID_WAIT_EVENT
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: kind='SETTLED', timeout_s=10.0, store_as='settle_time_s'
  REQUIREMENT: REQ-PID-040
  NOTES: Comportamiento: el DUT debe converger en <10s
  CODE:
    _ev = ctx.arduino.wait_for_event('SETTLED', 10.0)
    ctx.values['settle_time_s'] = _ev.t_rel
  END_STEP

STEP 15:
  COMMAND: VERIFY_RANGE
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: value_name='settle_time_s', expected=5.0, tolerance=5.0
  REQUIREMENT: REQ-PID-040
  NOTES: Tiempo de establecimiento dentro de spec
  CODE:
    _actual = ctx.values['settle_time_s']
    _delta = abs(_actual - 5.0)
    _passed = _delta <= 5.0
    ctx.results.append({'command': 'VERIFY_RANGE', 'value_name': 'settle_time_s', 'actual': _actual, 'expected': 5.0, 'tolerance': 5.0, 'delta': _delta, 'pass': _passed})
    assert _passed, f'VERIFY_RANGE failed: {_actual:.3f} not within 5.0 ± 5.0'
  END_STEP

STEP 16:
  COMMAND: PID_GET_TEMP
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: store_as='temp_steady'
  REQUIREMENT: REQ-PID-041
  CODE:
    ctx.values['temp_steady'] = ctx.arduino.get_temp()
  END_STEP

STEP 17:
  COMMAND: VERIFY_RANGE
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: value_name='temp_steady', expected=45.0, tolerance=1.0
  REQUIREMENT: REQ-PID-041
  NOTES: Error estacionario < 1 °C
  CODE:
    _actual = ctx.values['temp_steady']
    _delta = abs(_actual - 45.0)
    _passed = _delta <= 1.0
    ctx.results.append({'command': 'VERIFY_RANGE', 'value_name': 'temp_steady', 'actual': _actual, 'expected': 45.0, 'tolerance': 1.0, 'delta': _delta, 'pass': _passed})
    assert _passed, f'VERIFY_RANGE failed: {_actual:.3f} not within 45.0 ± 1.0'
  END_STEP

STEP 18:
  COMMAND: PID_GET_OUTPUT
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: store_as='output_steady'
  REQUIREMENT: REQ-PID-041
  CODE:
    ctx.values['output_steady'] = ctx.arduino.get_output()
  END_STEP

STEP 19:
  COMMAND: VERIFY_RANGE
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: value_name='output_steady', expected=50.0, tolerance=40.0
  REQUIREMENT: REQ-PID-041
  NOTES: Duty en rango físico (10-90%)
  CODE:
    _actual = ctx.values['output_steady']
    _delta = abs(_actual - 50.0)
    _passed = _delta <= 40.0
    ctx.results.append({'command': 'VERIFY_RANGE', 'value_name': 'output_steady', 'actual': _actual, 'expected': 50.0, 'tolerance': 40.0, 'delta': _delta, 'pass': _passed})
    assert _passed, f'VERIFY_RANGE failed: {_actual:.3f} not within 50.0 ± 40.0'
  END_STEP

STEP 20:
  COMMAND: PID_SET_AMBIENT
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: celsius=10.0
  REQUIREMENT: REQ-PID-050
  NOTES: Shock térmico
  CODE:
    ctx.arduino.set_ambient(10.0)
  END_STEP

STEP 21:
  COMMAND: PID_WAIT_EVENT
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: kind='SETTLED', timeout_s=15.0, store_as='resettle_time_s'
  REQUIREMENT: REQ-PID-050
  NOTES: Debe re-settlear
  CODE:
    _ev = ctx.arduino.wait_for_event('SETTLED', 15.0)
    ctx.values['resettle_time_s'] = _ev.t_rel
  END_STEP

STEP 22:
  COMMAND: PID_GET_TEMP
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: store_as='temp_after_perturb'
  REQUIREMENT: REQ-PID-050
  CODE:
    ctx.values['temp_after_perturb'] = ctx.arduino.get_temp()
  END_STEP

STEP 23:
  COMMAND: VERIFY_RANGE
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: value_name='temp_after_perturb', expected=45.0, tolerance=1.0
  REQUIREMENT: REQ-PID-050
  NOTES: Rechaza la perturbación
  CODE:
    _actual = ctx.values['temp_after_perturb']
    _delta = abs(_actual - 45.0)
    _passed = _delta <= 1.0
    ctx.results.append({'command': 'VERIFY_RANGE', 'value_name': 'temp_after_perturb', 'actual': _actual, 'expected': 45.0, 'tolerance': 1.0, 'delta': _delta, 'pass': _passed})
    assert _passed, f'VERIFY_RANGE failed: {_actual:.3f} not within 45.0 ± 1.0'
  END_STEP

STEP 24:
  COMMAND: PID_STOP
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: -
  REQUIREMENT: REQ-PID-060
  CODE:
    ctx.arduino.stop()
  END_STEP

STEP 25:
  COMMAND: PID_GET_STATE
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: store_as='state_after'
  REQUIREMENT: REQ-PID-060
  CODE:
    ctx.values['state_after'] = ctx.arduino.get_state()
  END_STEP

STEP 26:
  COMMAND: VERIFY_STRING_EQUALS
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: value_name='state_after', expected='IDLE'
  REQUIREMENT: REQ-PID-060
  NOTES: RUNNING → IDLE en STOP
  CODE:
    _actual = str(ctx.values['state_after'])
    _passed = _actual == 'IDLE'
    ctx.results.append({'command': 'VERIFY_STRING_EQUALS', 'value_name': 'state_after', 'actual': _actual, 'expected': 'IDLE', 'tolerance': 0, 'delta': 0, 'pass': _passed})
    assert _passed, f'VERIFY_STRING_EQUALS failed: {_actual!r} != {'IDLE'!r}'
  END_STEP

STEP 27:
  COMMAND: PID_GET_OUTPUT
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: store_as='output_after_stop'
  REQUIREMENT: REQ-PID-060
  CODE:
    ctx.values['output_after_stop'] = ctx.arduino.get_output()
  END_STEP

STEP 28:
  COMMAND: VERIFY_RANGE
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: value_name='output_after_stop', expected=0.0, tolerance=0.01
  REQUIREMENT: REQ-PID-060
  NOTES: Heater apagado al detener
  CODE:
    _actual = ctx.values['output_after_stop']
    _delta = abs(_actual - 0.0)
    _passed = _delta <= 0.01
    ctx.results.append({'command': 'VERIFY_RANGE', 'value_name': 'output_after_stop', 'actual': _actual, 'expected': 0.0, 'tolerance': 0.01, 'delta': _delta, 'pass': _passed})
    assert _passed, f'VERIFY_RANGE failed: {_actual:.3f} not within 0.0 ± 0.01'
  END_STEP

END_TEST

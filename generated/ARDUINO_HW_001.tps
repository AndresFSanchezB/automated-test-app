# ============================================================
# Test Program Set (.tps) — autogenerado, NO editar a mano
# ============================================================
TEST_ID: ARDUINO_HW_001
GENERATION_DATE: 2026-12-13T00:46:27Z
GENERATOR_VERSION: 1.0
DICTIONARY_VERSION: 1.0
SOURCE_EXCEL: ARDUINO_HW_001.hilproc.json
SOURCE_DICTIONARY: commands.json
REQUIREMENTS: REQ-HW-001, REQ-HW-010, REQ-HW-020
STEP_COUNT: 16

BEGIN_TEST

STEP 1:
  COMMAND: ARDUINO_PING
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: -
  REQUIREMENT: REQ-HW-001
  NOTES: Handshake
  CODE:
    assert ctx.arduino.ping(), 'Arduino no respondió PONG'
  END_STEP

STEP 2:
  COMMAND: ARDUINO_ID
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: store_as='fw_id'
  REQUIREMENT: REQ-HW-001
  CODE:
    ctx.values['fw_id'] = ctx.arduino.id_()
  END_STEP

STEP 3:
  COMMAND: VERIFY_CONTAINS
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: value_name='fw_id', substring='HIL_DUT'
  REQUIREMENT: REQ-HW-001
  NOTES: El firmware correcto está flasheado
  CODE:
    _actual = str(ctx.values['fw_id'])
    _passed = 'HIL_DUT' in _actual
    ctx.results.append({'command': 'VERIFY_CONTAINS', 'value_name': 'fw_id', 'actual': _actual, 'expected': 'HIL_DUT', 'tolerance': 0, 'delta': 0, 'pass': _passed})
    assert _passed, f'VERIFY_CONTAINS failed: {'HIL_DUT'!r} not in {_actual!r}'
  END_STEP

STEP 4:
  COMMAND: ARDUINO_PIN_MODE
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: pin=13, mode='OUT'
  REQUIREMENT: REQ-HW-010
  CODE:
    ctx.arduino.pin_mode(13, 'OUT')
  END_STEP

STEP 5:
  COMMAND: REPEAT
  COMMAND_VERSION: 1.0
  KIND: control
  CONTROL: BEGIN_REPEAT
  REPEAT_COUNT: 3
  PARAMETERS: count=3
  REQUIREMENT: REQ-HW-010
  NOTES: 3 ciclos
  CODE:
    # CONTROL: BEGIN_REPEAT count=3
  END_STEP

STEP 6:
  COMMAND: ARDUINO_DWRITE
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: pin=13, value=True
  REQUIREMENT: REQ-HW-010
  NOTES: LED ON
  CODE:
    ctx.arduino.digital_write(13, True)
  END_STEP

STEP 7:
  COMMAND: ARDUINO_DREAD
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: pin=13, store_as='led_hi'
  REQUIREMENT: REQ-HW-010
  CODE:
    ctx.values['led_hi'] = ctx.arduino.digital_read(13)
  END_STEP

STEP 8:
  COMMAND: VERIFY_EQUALS
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: value_name='led_hi', expected=1
  REQUIREMENT: REQ-HW-010
  NOTES: Latch HIGH confirmado
  CODE:
    _actual = ctx.values['led_hi']
    _passed = _actual == 1
    ctx.results.append({'command': 'VERIFY_EQUALS', 'value_name': 'led_hi', 'actual': _actual, 'expected': 1, 'tolerance': 0, 'delta': abs((_actual or 0) - 1), 'pass': _passed})
    assert _passed, f'VERIFY_EQUALS failed: {_actual!r} != 1'
  END_STEP

STEP 9:
  COMMAND: WAIT
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: seconds=0.2
  REQUIREMENT: REQ-HW-010
  CODE:
    from command_library.simulated import sleep_seconds
    sleep_seconds(0.2)
  END_STEP

STEP 10:
  COMMAND: ARDUINO_DWRITE
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: pin=13, value=False
  REQUIREMENT: REQ-HW-010
  NOTES: LED OFF
  CODE:
    ctx.arduino.digital_write(13, False)
  END_STEP

STEP 11:
  COMMAND: ARDUINO_DREAD
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: pin=13, store_as='led_lo'
  REQUIREMENT: REQ-HW-010
  CODE:
    ctx.values['led_lo'] = ctx.arduino.digital_read(13)
  END_STEP

STEP 12:
  COMMAND: VERIFY_EQUALS
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: value_name='led_lo', expected=0
  REQUIREMENT: REQ-HW-010
  NOTES: Latch LOW confirmado
  CODE:
    _actual = ctx.values['led_lo']
    _passed = _actual == 0
    ctx.results.append({'command': 'VERIFY_EQUALS', 'value_name': 'led_lo', 'actual': _actual, 'expected': 0, 'tolerance': 0, 'delta': abs((_actual or 0) - 0), 'pass': _passed})
    assert _passed, f'VERIFY_EQUALS failed: {_actual!r} != 0'
  END_STEP

STEP 13:
  COMMAND: WAIT
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: seconds=0.2
  REQUIREMENT: REQ-HW-010
  CODE:
    from command_library.simulated import sleep_seconds
    sleep_seconds(0.2)
  END_STEP

STEP 14:
  COMMAND: END_REPEAT
  COMMAND_VERSION: 1.0
  KIND: control
  CONTROL: END_REPEAT
  PARAMETERS: -
  REQUIREMENT: REQ-HW-010
  CODE:
    # CONTROL: END_REPEAT
  END_STEP

STEP 15:
  COMMAND: ARDUINO_TEMP
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: store_as='chip_temp_c'
  REQUIREMENT: REQ-HW-020
  CODE:
    ctx.values['chip_temp_c'] = ctx.arduino.read_temp()
  END_STEP

STEP 16:
  COMMAND: VERIFY_RANGE
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: value_name='chip_temp_c', expected=25.0, tolerance=25.0
  REQUIREMENT: REQ-HW-020
  NOTES: Esperamos algo entre 0 y 50 °C
  CODE:
    _actual = ctx.values['chip_temp_c']
    _delta = abs(_actual - 25.0)
    _passed = _delta <= 25.0
    ctx.results.append({'command': 'VERIFY_RANGE', 'value_name': 'chip_temp_c', 'actual': _actual, 'expected': 25.0, 'tolerance': 25.0, 'delta': _delta, 'pass': _passed})
    assert _passed, f'VERIFY_RANGE failed: {_actual:.3f} not within 25.0 ± 25.0'
  END_STEP

END_TEST

# ============================================================
# Test Program Set (.tps) — autogenerado, NO editar a mano
# ============================================================
TEST_ID: ardutest
GENERATION_DATE: 2026-12-13T01:07:40Z
GENERATOR_VERSION: 1.0
DICTIONARY_VERSION: 1.0
SOURCE_EXCEL: ardutest.hilproc.json
SOURCE_DICTIONARY: commands.json
REQUIREMENTS: -
STEP_COUNT: 11

BEGIN_TEST

STEP 1:
  COMMAND: ARDUINO_PING
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: -
  CODE:
    assert ctx.arduino.ping(), 'Arduino no respondió PONG'
  END_STEP

STEP 2:
  COMMAND: ARDUINO_ID
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: store_as='fwd_id'
  CODE:
    ctx.values['fwd_id'] = ctx.arduino.id_()
  END_STEP

STEP 3:
  COMMAND: VERIFY_CONTAINS
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: value_name='fwd_id', substring='HIL_DUT'
  CODE:
    _actual = str(ctx.values['fwd_id'])
    _passed = 'HIL_DUT' in _actual
    ctx.results.append({'command': 'VERIFY_CONTAINS', 'value_name': 'fwd_id', 'actual': _actual, 'expected': 'HIL_DUT', 'tolerance': 0, 'delta': 0, 'pass': _passed})
    assert _passed, f'VERIFY_CONTAINS failed: {'HIL_DUT'!r} not in {_actual!r}'
  END_STEP

STEP 4:
  COMMAND: ARDUINO_PIN_MODE
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: pin=13, mode='OUT'
  CODE:
    ctx.arduino.pin_mode(13, 'OUT')
  END_STEP

STEP 5:
  COMMAND: ARDUINO_DWRITE
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: pin=13, value=False
  CODE:
    ctx.arduino.digital_write(13, False)
  END_STEP

STEP 6:
  COMMAND: ARDUINO_AREAD
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: pin=13, store_as='led_hi'
  CODE:
    ctx.values['led_hi'] = ctx.arduino.analog_read(13)
  END_STEP

STEP 7:
  COMMAND: VERIFY_EQUALS
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: value_name='led_hi', expected=-1
  CODE:
    _actual = ctx.values['led_hi']
    _passed = _actual == -1
    ctx.results.append({'command': 'VERIFY_EQUALS', 'value_name': 'led_hi', 'actual': _actual, 'expected': -1, 'tolerance': 0, 'delta': abs((_actual or 0) - -1), 'pass': _passed})
    assert _passed, f'VERIFY_EQUALS failed: {_actual!r} != -1'
  END_STEP

STEP 8:
  COMMAND: WAIT
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: seconds=2.002
  CODE:
    from command_library.simulated import sleep_seconds
    sleep_seconds(2.002)
  END_STEP

STEP 9:
  COMMAND: ARDUINO_DWRITE
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: pin=13, value=False
  CODE:
    ctx.arduino.digital_write(13, False)
  END_STEP

STEP 10:
  COMMAND: ARDUINO_DREAD
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: pin=13, store_as='led_lo'
  CODE:
    ctx.values['led_lo'] = ctx.arduino.digital_read(13)
  END_STEP

STEP 11:
  COMMAND: VERIFY_EQUALS
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: value_name='led_lo', expected=0
  CODE:
    _actual = ctx.values['led_lo']
    _passed = _actual == 0
    ctx.results.append({'command': 'VERIFY_EQUALS', 'value_name': 'led_lo', 'actual': _actual, 'expected': 0, 'tolerance': 0, 'delta': abs((_actual or 0) - 0), 'pass': _passed})
    assert _passed, f'VERIFY_EQUALS failed: {_actual!r} != 0'
  END_STEP

END_TEST

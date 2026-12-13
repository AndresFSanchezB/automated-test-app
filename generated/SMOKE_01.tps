# ============================================================
# Test Program Set (.tps) — autogenerado, NO editar a mano
# ============================================================
TEST_ID: SMOKE_01
GENERATION_DATE: 2026-12-12T23:56:25Z
GENERATOR_VERSION: 1.0
DICTIONARY_VERSION: 1.0
SOURCE_EXCEL: SMOKE_01.hilproc.json
SOURCE_DICTIONARY: commands.json
REQUIREMENTS: REQ-1, REQ-2
STEP_COUNT: 13

BEGIN_TEST

STEP 1:
  COMMAND: POWER_ON
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: voltage=5.0
  REQUIREMENT: REQ-1
  CODE:
    ctx.psu.power_on(voltage=5.0)
  END_STEP

STEP 2:
  COMMAND: DUT_POWER_FLAG
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: powered=True
  REQUIREMENT: REQ-1
  CODE:
    ctx.dut.powered = True
  END_STEP

STEP 3:
  COMMAND: SET_ECG
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: bpm=75.0
  REQUIREMENT: REQ-2
  CODE:
    ctx.ecg.set_rate(bpm=75.0)
  END_STEP

STEP 4:
  COMMAND: ECG_START
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: -
  REQUIREMENT: REQ-2
  CODE:
    ctx.ecg.start()
  END_STEP

STEP 5:
  COMMAND: START_ACQUISITION
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: -
  CODE:
    ctx.dut.start_acquisition()
  END_STEP

STEP 6:
  COMMAND: WAIT
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: seconds=0.1
  CODE:
    from command_library.simulated import sleep_seconds
    sleep_seconds(0.1)
  END_STEP

STEP 7:
  COMMAND: REPEAT
  COMMAND_VERSION: 1.0
  KIND: control
  CONTROL: BEGIN_REPEAT
  REPEAT_COUNT: 2
  PARAMETERS: count=2
  CODE:
    # CONTROL: BEGIN_REPEAT count=2
  END_STEP

STEP 8:
  COMMAND: WAIT
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: seconds=0.05
  CODE:
    from command_library.simulated import sleep_seconds
    sleep_seconds(0.05)
  END_STEP

STEP 9:
  COMMAND: READ_BPM
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: store_as='bpm_x'
  CODE:
    ctx.values['bpm_x'] = ctx.dut.read_bpm()
  END_STEP

STEP 10:
  COMMAND: VERIFY_RANGE
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: value_name='bpm_x', expected=75.0, tolerance=10.0
  CODE:
    _actual = ctx.values['bpm_x']
    _delta = abs(_actual - 75.0)
    _passed = _delta <= 10.0
    ctx.results.append({'command': 'VERIFY_RANGE', 'value_name': 'bpm_x', 'actual': _actual, 'expected': 75.0, 'tolerance': 10.0, 'delta': _delta, 'pass': _passed})
    assert _passed, f'VERIFY_RANGE failed: {_actual:.3f} not within 75.0 ± 10.0'
  END_STEP

STEP 11:
  COMMAND: END_REPEAT
  COMMAND_VERSION: 1.0
  KIND: control
  CONTROL: END_REPEAT
  PARAMETERS: -
  CODE:
    # CONTROL: END_REPEAT
  END_STEP

STEP 12:
  COMMAND: ECG_STOP
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: -
  CODE:
    ctx.ecg.stop()
  END_STEP

STEP 13:
  COMMAND: POWER_OFF
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: -
  CODE:
    ctx.psu.power_off()
  END_STEP

END_TEST

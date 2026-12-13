# ============================================================
# Test Program Set (.tps) — autogenerado, NO editar a mano
# ============================================================
TEST_ID: GOLDEN_ECG
GENERATION_DATE: <normalized>
GENERATOR_VERSION: <normalized>
DICTIONARY_VERSION: <normalized>
SOURCE_EXCEL: input.hilproc.json
SOURCE_DICTIONARY: commands.json
REQUIREMENTS: REQ-GOLDEN-001, REQ-GOLDEN-010, REQ-GOLDEN-020
STEP_COUNT: 13

BEGIN_TEST

STEP 1:
  COMMAND: POWER_ON
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: voltage=5.0
  REQUIREMENT: REQ-GOLDEN-001
  NOTES: Energizar DUT
  CODE:
    ctx.psu.power_on(voltage=5.0)
  END_STEP

STEP 2:
  COMMAND: DUT_POWER_FLAG
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: powered=True
  REQUIREMENT: REQ-GOLDEN-001
  CODE:
    ctx.dut.powered = True
  END_STEP

STEP 3:
  COMMAND: SET_ECG
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: bpm=75.0
  REQUIREMENT: REQ-GOLDEN-010
  CODE:
    ctx.ecg.set_rate(bpm=75.0)
  END_STEP

STEP 4:
  COMMAND: ECG_START
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: -
  REQUIREMENT: REQ-GOLDEN-010
  CODE:
    ctx.ecg.start()
  END_STEP

STEP 5:
  COMMAND: START_ACQUISITION
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: -
  REQUIREMENT: REQ-GOLDEN-010
  CODE:
    ctx.dut.start_acquisition()
  END_STEP

STEP 6:
  COMMAND: WAIT
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: seconds=0.05
  REQUIREMENT: REQ-GOLDEN-010
  NOTES: Estabilización
  CODE:
    from command_library.simulated import sleep_seconds
    sleep_seconds(0.05)
  END_STEP

STEP 7:
  COMMAND: REPEAT
  COMMAND_VERSION: 1.0
  KIND: control
  CONTROL: BEGIN_REPEAT
  REPEAT_COUNT: 3
  PARAMETERS: count=3
  REQUIREMENT: REQ-GOLDEN-020
  CODE:
    # CONTROL: BEGIN_REPEAT count=3
  END_STEP

STEP 8:
  COMMAND: WAIT
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: seconds=0.02
  REQUIREMENT: REQ-GOLDEN-020
  CODE:
    from command_library.simulated import sleep_seconds
    sleep_seconds(0.02)
  END_STEP

STEP 9:
  COMMAND: READ_BPM
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: store_as='bpm_nominal'
  REQUIREMENT: REQ-GOLDEN-020
  CODE:
    ctx.values['bpm_nominal'] = ctx.dut.read_bpm()
  END_STEP

STEP 10:
  COMMAND: VERIFY_RANGE
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: value_name='bpm_nominal', expected=75.0, tolerance=5.0
  REQUIREMENT: REQ-GOLDEN-020
  CODE:
    _actual = ctx.values['bpm_nominal']
    _delta = abs(_actual - 75.0)
    _passed = _delta <= 5.0
    ctx.results.append({'command': 'VERIFY_RANGE', 'value_name': 'bpm_nominal', 'actual': _actual, 'expected': 75.0, 'tolerance': 5.0, 'delta': _delta, 'pass': _passed})
    assert _passed, f'VERIFY_RANGE failed: {_actual:.3f} not within 75.0 ± 5.0'
  END_STEP

STEP 11:
  COMMAND: END_REPEAT
  COMMAND_VERSION: 1.0
  KIND: control
  CONTROL: END_REPEAT
  PARAMETERS: -
  REQUIREMENT: REQ-GOLDEN-020
  CODE:
    # CONTROL: END_REPEAT
  END_STEP

STEP 12:
  COMMAND: ECG_STOP
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: -
  REQUIREMENT: REQ-GOLDEN-001
  CODE:
    ctx.ecg.stop()
  END_STEP

STEP 13:
  COMMAND: POWER_OFF
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: -
  REQUIREMENT: REQ-GOLDEN-001
  CODE:
    ctx.psu.power_off()
  END_STEP

END_TEST
# ============================================================
# Test Program Set (.tps) — autogenerado, NO editar a mano
# ============================================================
TEST_ID: NEW_TEST
GENERATION_DATE: 2026-12-13T00:12:56Z
GENERATOR_VERSION: 1.0
DICTIONARY_VERSION: 1.0
SOURCE_EXCEL: NEW_TEST.hilproc.json
SOURCE_DICTIONARY: commands.json
REQUIREMENTS: scmop-46
STEP_COUNT: 9

BEGIN_TEST

STEP 1:
  COMMAND: DUT_POWER_FLAG
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: powered=True
  CODE:
    ctx.dut.powered = True
  END_STEP

STEP 2:
  COMMAND: POWER_ON
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: voltage=0.0
  REQUIREMENT: scmop-46
  CODE:
    ctx.psu.power_on(voltage=0.0)
  END_STEP

STEP 3:
  COMMAND: SET_ECG
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: bpm=87.0
  CODE:
    ctx.ecg.set_rate(bpm=87.0)
  END_STEP

STEP 4:
  COMMAND: ECG_START
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: -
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
  COMMAND: READ_BPM
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: store_as='heartbeat'
  CODE:
    ctx.values['heartbeat'] = ctx.dut.read_bpm()
  END_STEP

STEP 7:
  COMMAND: VERIFY_RANGE
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: value_name='heartbeat', expected=87.0, tolerance=50.0
  CODE:
    _actual = ctx.values['heartbeat']
    _delta = abs(_actual - 87.0)
    _passed = _delta <= 50.0
    ctx.results.append({'command': 'VERIFY_RANGE', 'value_name': 'heartbeat', 'actual': _actual, 'expected': 87.0, 'tolerance': 50.0, 'delta': _delta, 'pass': _passed})
    assert _passed, f'VERIFY_RANGE failed: {_actual:.3f} not within 87.0 ± 50.0'
  END_STEP

STEP 8:
  COMMAND: ECG_STOP
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: -
  CODE:
    ctx.ecg.stop()
  END_STEP

STEP 9:
  COMMAND: POWER_OFF
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: -
  CODE:
    ctx.psu.power_off()
  END_STEP

END_TEST

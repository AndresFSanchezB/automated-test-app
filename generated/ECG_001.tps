# ============================================================
# Test Program Set (.tps) — autogenerado, NO editar a mano
# ============================================================
TEST_ID: ECG_001
GENERATION_DATE: 2026-12-12T23:40:41Z
GENERATOR_VERSION: 1.0
DICTIONARY_VERSION: 1.0
SOURCE_EXCEL: ECG_001.xlsx
SOURCE_DICTIONARY: commands.json
REQUIREMENTS: REQ-025, REQ-101, REQ-102, REQ-103, REQ-104, REQ-105
STEP_COUNT: 19

BEGIN_TEST

STEP 1:
  COMMAND: POWER_ON
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: voltage=5.0
  REQUIREMENT: REQ-025
  NOTES: Energizar DUT
  CODE:
    ctx.psu.power_on(voltage=5.0)
  END_STEP

STEP 2:
  COMMAND: DUT_POWER_FLAG
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: powered=True
  REQUIREMENT: REQ-025
  NOTES: Marca DUT alimentado
  CODE:
    ctx.dut.powered = True
  END_STEP

STEP 3:
  COMMAND: SET_ECG
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: bpm=75
  REQUIREMENT: REQ-101
  NOTES: Ritmo nominal
  CODE:
    ctx.ecg.set_rate(bpm=75)
  END_STEP

STEP 4:
  COMMAND: ECG_START
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: -
  REQUIREMENT: REQ-101
  CODE:
    ctx.ecg.start()
  END_STEP

STEP 5:
  COMMAND: START_ACQUISITION
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: -
  REQUIREMENT: REQ-102
  CODE:
    ctx.dut.start_acquisition()
  END_STEP

STEP 6:
  COMMAND: WAIT
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: seconds=0.2
  REQUIREMENT: REQ-102
  NOTES: Estabilización
  CODE:
    from command_library.simulated import sleep_seconds
    sleep_seconds(0.2)
  END_STEP

STEP 7:
  COMMAND: READ_BPM
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: store_as='bpm_nominal'
  REQUIREMENT: REQ-103
  CODE:
    ctx.values['bpm_nominal'] = ctx.dut.read_bpm()
  END_STEP

STEP 8:
  COMMAND: VERIFY_RANGE
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: value_name='bpm_nominal', expected=75, tolerance=5
  REQUIREMENT: REQ-103
  NOTES: Tolerancia ±5 BPM
  CODE:
    _actual = ctx.values['bpm_nominal']
    _delta = abs(_actual - 75)
    _passed = _delta <= 5
    ctx.results.append({'command': 'VERIFY_RANGE', 'value_name': 'bpm_nominal', 'actual': _actual, 'expected': 75, 'tolerance': 5, 'delta': _delta, 'pass': _passed})
    assert _passed, f'VERIFY_RANGE failed: {_actual:.3f} not within 75 ± 5'
  END_STEP

STEP 9:
  COMMAND: REPEAT
  COMMAND_VERSION: 1.0
  KIND: control
  CONTROL: BEGIN_REPEAT
  REPEAT_COUNT: 3
  PARAMETERS: count=3
  REQUIREMENT: REQ-105
  NOTES: Lecturas repetidas
  CODE:
    # CONTROL: BEGIN_REPEAT count=3
  END_STEP

STEP 10:
  COMMAND: WAIT
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: seconds=0.1
  REQUIREMENT: REQ-105
  CODE:
    from command_library.simulated import sleep_seconds
    sleep_seconds(0.1)
  END_STEP

STEP 11:
  COMMAND: READ_BPM
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: store_as='bpm_sample'
  REQUIREMENT: REQ-105
  NOTES: Sobrescribe en cada iter
  CODE:
    ctx.values['bpm_sample'] = ctx.dut.read_bpm()
  END_STEP

STEP 12:
  COMMAND: VERIFY_RANGE
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: value_name='bpm_sample', expected=75, tolerance=5
  REQUIREMENT: REQ-105
  CODE:
    _actual = ctx.values['bpm_sample']
    _delta = abs(_actual - 75)
    _passed = _delta <= 5
    ctx.results.append({'command': 'VERIFY_RANGE', 'value_name': 'bpm_sample', 'actual': _actual, 'expected': 75, 'tolerance': 5, 'delta': _delta, 'pass': _passed})
    assert _passed, f'VERIFY_RANGE failed: {_actual:.3f} not within 75 ± 5'
  END_STEP

STEP 13:
  COMMAND: END_REPEAT
  COMMAND_VERSION: 1.0
  KIND: control
  CONTROL: END_REPEAT
  PARAMETERS: -
  REQUIREMENT: REQ-105
  CODE:
    # CONTROL: END_REPEAT
  END_STEP

STEP 14:
  COMMAND: SET_ECG
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: bpm=120
  REQUIREMENT: REQ-104
  NOTES: Taquicardia
  CODE:
    ctx.ecg.set_rate(bpm=120)
  END_STEP

STEP 15:
  COMMAND: WAIT
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: seconds=0.2
  REQUIREMENT: REQ-104
  CODE:
    from command_library.simulated import sleep_seconds
    sleep_seconds(0.2)
  END_STEP

STEP 16:
  COMMAND: READ_BPM
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: store_as='bpm_tachy'
  REQUIREMENT: REQ-104
  CODE:
    ctx.values['bpm_tachy'] = ctx.dut.read_bpm()
  END_STEP

STEP 17:
  COMMAND: VERIFY_RANGE
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: value_name='bpm_tachy', expected=120, tolerance=5
  REQUIREMENT: REQ-104
  CODE:
    _actual = ctx.values['bpm_tachy']
    _delta = abs(_actual - 120)
    _passed = _delta <= 5
    ctx.results.append({'command': 'VERIFY_RANGE', 'value_name': 'bpm_tachy', 'actual': _actual, 'expected': 120, 'tolerance': 5, 'delta': _delta, 'pass': _passed})
    assert _passed, f'VERIFY_RANGE failed: {_actual:.3f} not within 120 ± 5'
  END_STEP

STEP 18:
  COMMAND: ECG_STOP
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: -
  REQUIREMENT: REQ-025
  CODE:
    ctx.ecg.stop()
  END_STEP

STEP 19:
  COMMAND: POWER_OFF
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: -
  REQUIREMENT: REQ-025
  NOTES: Fin de prueba
  CODE:
    ctx.psu.power_off()
  END_STEP

END_TEST

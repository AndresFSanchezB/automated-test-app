# ============================================================
# Test Program Set (.tps) — autogenerado, NO editar a mano
# ============================================================
TEST_ID: NEW_TEST
GENERATION_DATE: 2026-12-13T00:07:12Z
GENERATOR_VERSION: 1.0
DICTIONARY_VERSION: 1.0
SOURCE_EXCEL: NEW_TEST.hilproc.json
SOURCE_DICTIONARY: commands.json
REQUIREMENTS: -
STEP_COUNT: 1

BEGIN_TEST

STEP 1:
  COMMAND: DUT_POWER_FLAG
  COMMAND_VERSION: 1.0
  KIND: action
  PARAMETERS: powered=False
  CODE:
    ctx.dut.powered = False
  END_STEP

END_TEST

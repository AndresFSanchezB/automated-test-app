/*
 * PID_DUT — "Producto" con lógica propia que el framework HIL verifica.
 *
 * El Arduino NO es un intérprete de GPIO; implementa un controlador PID
 * cerrado alrededor de una planta térmica simulada internamente. Expone una
 * interfaz de dominio (SET_SETPOINT, START, GET_TEMP…) y emite eventos
 * de comportamiento (EVENT:SETTLED, EVENT:OVERSHOOT:<v>, EVENT:FAULT:<r>).
 *
 * Esta es la forma correcta de un DUT para HIL: tiene un product behavior
 * que la PC verifica desde afuera como si fuera el mundo real.
 *
 *   Interfaz de dominio (query/response — todas terminan en '\n'):
 *     HELLO                    → OK: PID_DUT v1.0 R4
 *     SET_SETPOINT <°C>        → OK                    (float)
 *     SET_GAINS <kp> <ki> <kd> → OK                    (3 floats)
 *     SET_AMBIENT <°C>         → OK   (perturbación)
 *     SET_SEED <n>             → OK   (reproducibilidad del ruido)
 *     START                    → OK
 *     STOP                     → OK
 *     RESET                    → OK   (vuelve a defaults)
 *     GET_TEMP                 → OK: <°C float>
 *     GET_SETPOINT             → OK: <°C float>
 *     GET_OUTPUT               → OK: <0..100 float>
 *     GET_ERROR                → OK: <°C float>
 *     GET_STATE                → OK: IDLE | RUNNING | FAULT
 *
 *   Eventos push (no se piden, llegan solos):
 *     EVENT:SETTLED
 *     EVENT:OVERSHOOT:<magnitud>
 *     EVENT:FAULT:<razón>
 *
 * Planta térmica simulada:
 *   dT/dt = (T_target - T) / tau
 *   con T_target = ambient + k_heater * output(%)
 *   tau pequeño para que el test corra en segundos, no minutos.
 *
 * El LED builtin brilla proporcional al duty del heater (PWM), así que
 * ves al PID "trabajar" físicamente mientras converge.
 */

#include <Arduino.h>
#include <math.h>

static const char *FW_ID = "PID_DUT v1.0 R4";

// --------------------------------------------------- estado del DUT
enum State { ST_IDLE, ST_RUNNING, ST_FAULT };
static State state = ST_IDLE;

// Parámetros del controlador (valores nominales — el test los puede cambiar)
static float kp = 8.0f, ki = 3.0f, kd = 0.5f;
static float setpoint = 25.0f;
static float ambient = 22.0f;

// Estado del controlador
static float temp = 22.0f;
static float output = 0.0f;         // duty 0..100
static float integral = 0.0f;
static float prev_error = 0.0f;

// Settling detection
static const float SETTLE_BAND_C      = 0.5f;
static const uint32_t SETTLE_SAMPLES  = 15;      // 1.5 s @ 10 Hz
static uint32_t settle_counter        = 0;
static bool reported_settled          = false;

// Overshoot (una sola emisión por corrida)
static const float OVERSHOOT_BAND_C   = 1.5f;
static float max_temp_seen            = 0.0f;
static bool reported_overshoot        = false;

// Timing del lazo
static const uint32_t TICK_MS = 100;
static uint32_t last_tick = 0;

// Telemetría push
static uint32_t stream_period_ms = 0;  // 0 = off
static uint32_t last_stream = 0;

// Ruido de la planta
static uint32_t rng_state = 0xC0FFEEu;

// --------------------------------------------------- I/O serial
static char lineBuf[96];
static uint8_t lineIdx = 0;

static void sendOK() { Serial.println("OK"); }
static void sendOKData(const String &s) { Serial.print("OK: "); Serial.println(s); }
static void sendErr(const char *why) { Serial.print("ERR: "); Serial.println(why); }

static char *nextToken(char *&cursor) {
  while (*cursor == ' ' || *cursor == '\t') ++cursor;
  if (*cursor == '\0') return nullptr;
  char *start = cursor;
  while (*cursor && *cursor != ' ' && *cursor != '\t') ++cursor;
  if (*cursor) { *cursor = '\0'; ++cursor; }
  return start;
}

static bool parseFloat(const char *s, float &out) {
  if (!s || !*s) return false;
  char *end;
  out = strtof(s, &end);
  return *end == '\0';
}

static bool parseLong(const char *s, long &out) {
  if (!s || !*s) return false;
  char *end;
  out = strtol(s, &end, 10);
  return *end == '\0';
}

// --------------------------------------------------- lazo PID + planta
// Retorna un float uniforme en [-1, 1]. PRNG xorshift para que sea reproducible
// con SET_SEED.
static float uniform_noise() {
  rng_state ^= rng_state << 13;
  rng_state ^= rng_state >> 17;
  rng_state ^= rng_state << 5;
  return ((rng_state & 0xFFFF) / 32767.5f) - 1.0f;
}

static const char *stateName(State s) {
  switch (s) {
    case ST_IDLE:    return "IDLE";
    case ST_RUNNING: return "RUNNING";
    case ST_FAULT:   return "FAULT";
  }
  return "UNKNOWN";
}

static void applyHeaterLed() {
  // output 0..100 → PWM 0..255
  int duty = (int)(output * 2.55f);
  if (duty < 0) duty = 0;
  if (duty > 255) duty = 255;
  analogWrite(LED_BUILTIN, duty);
}

static void resetController(bool keepSetpoint) {
  integral = 0.0f;
  prev_error = 0.0f;
  output = 0.0f;
  settle_counter = 0;
  reported_settled = false;
  reported_overshoot = false;
  max_temp_seen = temp;
  if (!keepSetpoint) setpoint = 25.0f;
  applyHeaterLed();
}

static void tick() {
  if (state != ST_RUNNING) return;

  // PID discreto a dt fijo
  float dt = TICK_MS / 1000.0f;
  float error = setpoint - temp;
  integral += error * dt;
  if (integral >  120.0f) integral =  120.0f;   // antiwindup
  if (integral < -120.0f) integral = -120.0f;
  float derivative = (error - prev_error) / dt;
  prev_error = error;

  output = kp * error + ki * integral + kd * derivative;
  if (output < 0.0f)   output = 0.0f;
  if (output > 100.0f) output = 100.0f;
  applyHeaterLed();

  // Planta de primer orden
  const float k_heater = 0.5f;  // °C por % de duty en estado estacionario
  const float tau      = 1.2f;  // constante de tiempo (s)
  float target = ambient + k_heater * output;
  temp += dt * (target - temp) / tau;
  temp += uniform_noise() * 0.08f;  // ruido chico

  if (temp > max_temp_seen) max_temp_seen = temp;

  // Overshoot
  if (!reported_overshoot && temp > setpoint + OVERSHOOT_BAND_C) {
    Serial.print("EVENT:OVERSHOOT:");
    Serial.println(temp - setpoint, 2);
    reported_overshoot = true;
  }

  // Settling
  if (fabsf(error) < SETTLE_BAND_C) {
    settle_counter++;
    if (settle_counter >= SETTLE_SAMPLES && !reported_settled) {
      Serial.println("EVENT:SETTLED");
      reported_settled = true;
    }
  } else {
    settle_counter = 0;
    if (reported_settled) {
      // Si veníamos "settled" y nos fuimos fuera de banda (ej. perturbación de
      // ambient), reseteamos el flag para que el próximo settle vuelva a
      // notificar.
      reported_settled = false;
    }
  }
}

// --------------------------------------------------- comandos
static void cmdSetSetpoint(char *&cur) {
  char *v = nextToken(cur);
  float f;
  if (!parseFloat(v, f)) { sendErr("setpoint"); return; }
  setpoint = f;
  reported_settled = false;
  reported_overshoot = false;
  max_temp_seen = temp;
  sendOK();
}

static void cmdSetGains(char *&cur) {
  float a, b, c;
  if (!parseFloat(nextToken(cur), a) ||
      !parseFloat(nextToken(cur), b) ||
      !parseFloat(nextToken(cur), c)) { sendErr("gains"); return; }
  kp = a; ki = b; kd = c;
  sendOK();
}

static void cmdSetAmbient(char *&cur) {
  float f;
  if (!parseFloat(nextToken(cur), f)) { sendErr("ambient"); return; }
  ambient = f;
  reported_settled = false;
  sendOK();
}

static void cmdSetSeed(char *&cur) {
  long n;
  if (!parseLong(nextToken(cur), n)) { sendErr("seed"); return; }
  rng_state = (uint32_t)(n ? n : 1);
  sendOK();
}

static void cmdStart() {
  if (state == ST_FAULT) { sendErr("cleared FAULT with RESET first"); return; }
  state = ST_RUNNING;
  resetController(true);  // mantiene el setpoint actual
  sendOK();
}

static void cmdStop() {
  state = ST_IDLE;
  output = 0.0f;
  applyHeaterLed();
  sendOK();
}

static void cmdReset() {
  state = ST_IDLE;
  temp = ambient;
  resetController(false);
  sendOK();
}

static void cmdStreamOn(char *&cur) {
  long n;
  if (!parseLong(nextToken(cur), n)) { sendErr("period"); return; }
  if (n < 20 || n > 5000) { sendErr("period 20..5000 ms"); return; }
  stream_period_ms = (uint32_t)n;
  last_stream = millis();
  sendOK();
}

static void cmdStreamOff() {
  stream_period_ms = 0;
  sendOK();
}

static void emitTelemetry() {
  Serial.print("TELEMETRY:t=");    Serial.print(millis());
  Serial.print(",temp=");          Serial.print(temp, 3);
  Serial.print(",out=");           Serial.print(output, 3);
  Serial.print(",sp=");            Serial.print(setpoint, 3);
  Serial.print(",state=");         Serial.println(stateName(state));
}

// --------------------------------------------------- dispatcher
static void process(char *line) {
  char *cur = line;
  char *cmd = nextToken(cur);
  if (!cmd) { sendErr("empty"); return; }

  if      (!strcasecmp(cmd, "HELLO"))        sendOKData(FW_ID);
  else if (!strcasecmp(cmd, "SET_SETPOINT")) cmdSetSetpoint(cur);
  else if (!strcasecmp(cmd, "SET_GAINS"))    cmdSetGains(cur);
  else if (!strcasecmp(cmd, "SET_AMBIENT"))  cmdSetAmbient(cur);
  else if (!strcasecmp(cmd, "SET_SEED"))     cmdSetSeed(cur);
  else if (!strcasecmp(cmd, "START"))        cmdStart();
  else if (!strcasecmp(cmd, "STOP"))         cmdStop();
  else if (!strcasecmp(cmd, "RESET"))        cmdReset();
  else if (!strcasecmp(cmd, "STREAM_ON"))    cmdStreamOn(cur);
  else if (!strcasecmp(cmd, "STREAM_OFF"))   cmdStreamOff();
  else if (!strcasecmp(cmd, "GET_TEMP"))     sendOKData(String(temp, 3));
  else if (!strcasecmp(cmd, "GET_SETPOINT")) sendOKData(String(setpoint, 3));
  else if (!strcasecmp(cmd, "GET_OUTPUT"))   sendOKData(String(output, 3));
  else if (!strcasecmp(cmd, "GET_ERROR"))    sendOKData(String(setpoint - temp, 3));
  else if (!strcasecmp(cmd, "GET_STATE"))    sendOKData(stateName(state));
  else if (!strcasecmp(cmd, "GET_AMBIENT"))  sendOKData(String(ambient, 3));
  else sendErr("unknown command");
}

// --------------------------------------------------- Arduino entrypoints
void setup() {
  Serial.begin(115200);
  pinMode(LED_BUILTIN, OUTPUT);
  analogWrite(LED_BUILTIN, 0);

  unsigned long t0 = millis();
  while (!Serial && (millis() - t0) < 3000) {}
  Serial.println("READY");
  last_tick = millis();
}

void loop() {
  // Lee comandos
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      lineBuf[lineIdx] = '\0';
      if (lineIdx > 0) process(lineBuf);
      lineIdx = 0;
    } else if (lineIdx < sizeof(lineBuf) - 1) {
      lineBuf[lineIdx++] = c;
    } else {
      lineIdx = 0;
      sendErr("line too long");
    }
  }

  // Lazo PID a 10 Hz
  uint32_t now = millis();
  if (now - last_tick >= TICK_MS) {
    last_tick = now;
    tick();
  }

  // Telemetría push a la cadencia configurada
  if (stream_period_ms > 0 && (now - last_stream) >= stream_period_ms) {
    last_stream = now;
    emitTelemetry();
  }
}

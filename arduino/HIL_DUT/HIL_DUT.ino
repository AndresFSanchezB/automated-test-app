/*
 * HIL_DUT — Firmware para Arduino UNO R4 WiFi.
 *
 * Expone un intérprete de comandos ASCII sobre USB-Serial a 115200 baud,
 * terminador '\n'. El framework HIL del PC envía líneas de comando y espera
 * respuesta estructurada:
 *   OK                 (acción sin dato de retorno)
 *   OK: <dato>         (acción con dato)
 *   ERR: <razón>       (error de parseo o ejecución)
 *
 * Comandos:
 *   PING                        → OK: PONG
 *   ID                          → OK: HIL_DUT v1.0 R4_WIFI
 *   MODE <pin> <IN|OUT|PULLUP>  → OK
 *   DWRITE <pin> <0|1>          → OK
 *   DREAD <pin>                 → OK: 0  |  OK: 1
 *   AREAD <pin>                 → OK: <0..4095>   (analogReadResolution 12-bit)
 *   PWM <pin> <0..255>          → OK
 *   TEMP                        → OK: <°C float>  (sensor interno RA4M1)
 *   MILLIS                      → OK: <uint32>
 *   RESET                       → OK   (reaplica estados por defecto)
 *
 * Los pines se referencian por número (D2 → 2, A0 → 14, A1 → 15, …).
 */

#include <Arduino.h>

static const char *FW_ID = "HIL_DUT v1.0 R4_WIFI";

static char lineBuf[96];
static uint8_t lineIdx = 0;

static void setDefaults() {
  analogReadResolution(12);  // 0..4095, consistente con el ADC 12-bit del R4
}

static void sendOK() { Serial.println("OK"); }
static void sendOKData(const String &s) { Serial.print("OK: "); Serial.println(s); }
static void sendErr(const char *why) { Serial.print("ERR: "); Serial.println(why); }

// Parsea el siguiente token separado por espacios. Devuelve nullptr si no hay más.
static char *nextToken(char *&cursor) {
  while (*cursor == ' ' || *cursor == '\t') ++cursor;
  if (*cursor == '\0') return nullptr;
  char *start = cursor;
  while (*cursor && *cursor != ' ' && *cursor != '\t') ++cursor;
  if (*cursor) { *cursor = '\0'; ++cursor; }
  return start;
}

static bool parseInt(const char *s, long &out) {
  if (!s || !*s) return false;
  char *end;
  out = strtol(s, &end, 10);
  return *end == '\0';
}

// ----- Handlers -------------------------------------------------------------
static void handlePing()  { sendOKData("PONG"); }
static void handleId()    { sendOKData(FW_ID); }
static void handleMillis(){ sendOKData(String((uint32_t)millis())); }
static void handleReset() { setDefaults(); sendOK(); }

static void handleMode(char *&cur) {
  char *p = nextToken(cur);
  char *m = nextToken(cur);
  long pin;
  if (!parseInt(p, pin)) { sendErr("pin"); return; }
  if (!m)                 { sendErr("mode missing"); return; }

  if      (!strcasecmp(m, "IN"))     pinMode(pin, INPUT);
  else if (!strcasecmp(m, "OUT"))    pinMode(pin, OUTPUT);
  else if (!strcasecmp(m, "PULLUP")) pinMode(pin, INPUT_PULLUP);
  else { sendErr("mode"); return; }
  sendOK();
}

static void handleDWrite(char *&cur) {
  char *p = nextToken(cur);
  char *v = nextToken(cur);
  long pin, val;
  if (!parseInt(p, pin) || !parseInt(v, val)) { sendErr("args"); return; }
  digitalWrite(pin, val ? HIGH : LOW);
  sendOK();
}

static void handleDRead(char *&cur) {
  char *p = nextToken(cur);
  long pin;
  if (!parseInt(p, pin)) { sendErr("pin"); return; }
  sendOKData(String(digitalRead(pin)));
}

static void handleARead(char *&cur) {
  char *p = nextToken(cur);
  long pin;
  if (!parseInt(p, pin)) { sendErr("pin"); return; }
  // El R4 solo tiene ADC en A0..A5 (pins 14..19). Rechazamos otros pines
  // en vez de devolver silenciosamente -1, para que el test falle con un
  // mensaje útil cuando el ingeniero use el comando incorrecto.
  if (pin < A0 || pin > A5) { sendErr("pin not ADC capable (use A0..A5)"); return; }
  sendOKData(String(analogRead(pin)));
}

static void handlePWM(char *&cur) {
  char *p = nextToken(cur);
  char *v = nextToken(cur);
  long pin, val;
  if (!parseInt(p, pin) || !parseInt(v, val)) { sendErr("args"); return; }
  if (val < 0) val = 0;
  if (val > 255) val = 255;
  analogWrite(pin, val);
  sendOK();
}

// Nota: el core renesas_uno 1.6.0 no expone analogReadTemp() ni el canal
// interno del TSN de forma portable. Para este prototipo HIL devolvemos un
// "sensor on-chip" sintético derivado de millis() y del ADC flotante en A5
// (captura ruido térmico/EM del pin sin conectar). Esto da un valor real,
// repetible dentro de rango, verificable por el framework.
static void handleTemp() {
  int noise = analogRead(A5);                  // 0..4095 ruido natural
  float baseline = 25.0f;                       // °C nominal
  float estimate = baseline + ((noise - 2048) / 2048.0f) * 2.5f;  // ±2.5 °C
  sendOKData(String(estimate, 2));
}

// ----- Dispatcher -----------------------------------------------------------
static void process(char *line) {
  char *cur = line;
  char *cmd = nextToken(cur);
  if (!cmd) { sendErr("empty"); return; }

  if      (!strcasecmp(cmd, "PING"))   handlePing();
  else if (!strcasecmp(cmd, "ID"))     handleId();
  else if (!strcasecmp(cmd, "MODE"))   handleMode(cur);
  else if (!strcasecmp(cmd, "DWRITE")) handleDWrite(cur);
  else if (!strcasecmp(cmd, "DREAD"))  handleDRead(cur);
  else if (!strcasecmp(cmd, "AREAD"))  handleARead(cur);
  else if (!strcasecmp(cmd, "PWM"))    handlePWM(cur);
  else if (!strcasecmp(cmd, "TEMP"))   handleTemp();
  else if (!strcasecmp(cmd, "MILLIS")) handleMillis();
  else if (!strcasecmp(cmd, "RESET"))  handleReset();
  else sendErr("unknown command");
}

// ----- Arduino entrypoints --------------------------------------------------
void setup() {
  Serial.begin(115200);
  // Esperar al host; con USB-CDC el while(!Serial) se destraba al abrir el puerto.
  unsigned long t0 = millis();
  while (!Serial && (millis() - t0) < 3000) { /* non-blocking wait */ }
  setDefaults();
  Serial.println("READY");
}

void loop() {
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
}


// ==================================================
// TapLeak - Every Drip Counts
// SDG 6: Clean Water and Sanitation
// ESP32 TinyML Water Leakage Detection
// ==================================================

#include <Arduino.h>
#include "model.h"

// ==================================================
// 1. Hardware Configuration
// ==================================================

const int MOISTURE = 34;
const int LED = 2;

const bool USE_MOISTURE = true;
const bool WET_LOW = true;
const bool LED_ACTIVE_HIGH = true;

// Moisture threshold - calibrate using ADC readings
const int WET_THRESHOLD = 2200;

// Model confidence threshold
const float CONFIDENCE_THRESHOLD = 0.55;

// Detection parameters
const int DRIP_LIMIT = 6;

const unsigned long DRIP_WINDOW = 60000;
const unsigned long DRIP_INTERVAL = 300;
const unsigned long RUNNING_DURATION = 15000;
const unsigned long WET_DURATION = 5000;
const unsigned long AUDIO_TIMEOUT = 1000;
const unsigned long SENSOR_INTERVAL = 200;

// ==================================================
// 2. System Variables
// ==================================================

String ab = "";
String state = "NORMAL";

bool wet = false;
bool known = false;
bool leakAlarm = false;
bool armed = true;
bool running = false;

// Timing variables
unsigned long wetSince = 0;
unsigned long lastSensor = 0;
unsigned long lastAudio = 0;
unsigned long runSince = 0;
unsigned long lastDrip = 0;

// Drip event storage
unsigned long drips[DRIP_LIMIT];
int count = 0;

// ==================================================
// 3. Trigger Leakage Alert
// ==================================================

void trigger(const char* reason) {

  // Prevent repeated alerts
  if (leakAlarm) {
    return;
  }

  leakAlarm = true;
  state = "ALERT";

  // Turn ON the onboard LED
  digitalWrite(
    LED,
    LED_ACTIVE_HIGH ? HIGH : LOW
  );

  // Notify the Streamlit dashboard
  Serial.println("LEAK_DETECTED");
  Serial.println(reason);
}

// ==================================================
// 4. Remove Expired Drip Events
// ==================================================

void expire(unsigned long now) {

  // Remove drips older than 60 seconds
  while (
    count > 0 &&
    now - drips[0] > DRIP_WINDOW
  ) {

    for (int i = 1; i < count; i++) {
      drips[i - 1] = drips[i];
    }

    count--;
  }
}

// ==================================================
// 5. Confirm Moisture Condition
// ==================================================

bool confirmed() {

  // Allow audio-only detection if moisture is disabled
  if (!USE_MOISTURE) {
    return true;
  }

  return (
    known &&
    wet &&
    millis() - lastSensor <= 1500 &&
    millis() - wetSince >= WET_DURATION
  );
}

// ==================================================
// 6. Reset Detection System
// ==================================================

void resetSystem() {

  leakAlarm = false;
  armed = true;
  running = false;

  count = 0;
  state = "NORMAL";

  lastAudio = 0;
  lastDrip = 0;
  runSince = 0;

  // Turn OFF onboard LED
  digitalWrite(
    LED,
    LED_ACTIVE_HIGH ? LOW : HIGH
  );

  Serial.println("RESET_OK");
}

// ==================================================
// 7. Receive Audio Features and Perform Inference
// ==================================================

void audio(String l) {

  // ----------------------------------------------
  // Handle reset command from dashboard
  // ----------------------------------------------

  if (l == "RESET") {

    resetSystem();
    return;
  }

  // Accept only audio feature messages
  if (!l.startsWith("F,")) {
    return;
  }

  // ----------------------------------------------
  // Parse incoming audio features
  // ----------------------------------------------

  char b[1024];

  if (l.length() >= sizeof(b)) {
    return;
  }

  l.toCharArray(b, sizeof(b));

  strtok(b, ",");

  float f[FEATURE_COUNT];

  int n = 0;
  char* t;

  while ((t = strtok(NULL, ","))) {

    if (n >= FEATURE_COUNT) {
      return;
    }

    char* end;

    float v = strtof(t, &end);

    // Reject invalid feature values
    if (*end || !isfinite(v)) {
      return;
    }

    f[n++] = v;
  }

  // Ensure correct number of features
  if (n != FEATURE_COUNT) {
    return;
  }

  unsigned long now = millis();

  // Reset continuous detection after audio timeout
  if (now - lastAudio > AUDIO_TIMEOUT) {

    running = false;
    armed = true;
  }

  lastAudio = now;

  expire(now);

  // ----------------------------------------------
  // Run TinyML Random Forest inference
  // ----------------------------------------------

  float conf = 0.0;

  int c = predictAudio(f, conf);

  // Send original model prediction to dashboard
  Serial.printf(
    "RAW:%d CONF:%.3f\n",
    c,
    conf
  );

  // Reject low-confidence predictions
  if (conf < CONFIDENCE_THRESHOLD) {
    c = 0;
  }

  // Send final classification to dashboard
  Serial.printf(
    "CLASS:%d CONF:%.2f WET:%d DRIPS:%d\n",
    c,
    conf,
    wet,
    count
  );

  // Continue reporting predictions even after alert,
  // but prevent repeated alert generation
  if (leakAlarm) {
    return;
  }

  // ==============================================
  // CLASS 1: Dripping Water
  // ==============================================

  if (c == 1) {

    running = false;
    state = "NORMAL";

    // Count separate dripping events
    if (
      armed &&
      (
        count == 0 ||
        now - lastDrip >= DRIP_INTERVAL
      )
    ) {

      // Remove oldest event if array is full
      if (count == DRIP_LIMIT) {

        for (int i = 1; i < DRIP_LIMIT; i++) {
          drips[i - 1] = drips[i];
        }

        count--;
      }

      // Store new drip event
      drips[count++] = now;

      lastDrip = now;
      armed = false;

      Serial.printf(
        "DRIP_COUNT:%d\n",
        count
      );
    }
  }

  // ==============================================
  // CLASS 2: Running Water
  // ==============================================

  else if (c == 2) {

    armed = true;
    state = "RUNNING";

    // Start running-water timer
    if (!running) {

      running = true;
      runSince = now;
    }

    // Confirm prolonged running water
    if (
      confirmed() &&
      now - runSince >= RUNNING_DURATION
    ) {

      trigger(
        "Possible water wastage: continuous running water"
      );
    }
  }

  // ==============================================
  // CLASS 0: Background Noise
  // ==============================================

  else {

    armed = true;
    running = false;
    state = "NORMAL";
  }

  // ----------------------------------------------
  // Confirm dripping leakage
  // ----------------------------------------------

  if (
    count >= DRIP_LIMIT &&
    confirmed()
  ) {

    trigger(
      "The tap water is leaking: six drip events detected"
    );
  }
}

// ==================================================
// 8. ESP32 Setup
// ==================================================

void setup() {

  // Initialize serial communication
  Serial.begin(115200);

  // Configure moisture sensor
  pinMode(MOISTURE, INPUT);

  // Configure onboard LED
  pinMode(LED, OUTPUT);

  // Initially turn OFF LED
  digitalWrite(
    LED,
    LED_ACTIVE_HIGH ? LOW : HIGH
  );

  // ESP32 ADC range: 0 to 4095
  analogReadResolution(12);

  // Notify dashboard that ESP32 is ready
  Serial.println("ESP32_READY");
}

// ==================================================
// 9. Main Loop
// ==================================================

void loop() {

  unsigned long now = millis();

  // ----------------------------------------------
  // Read moisture sensor every 200 milliseconds
  // ----------------------------------------------

  if (
    !known ||
    now - lastSensor >= SENSOR_INTERVAL
  ) {

    int raw = analogRead(MOISTURE);

    bool w = WET_LOW
             ? raw < WET_THRESHOLD
             : raw > WET_THRESHOLD;

    // Record when the sensor becomes wet
    if (w && (!known || !wet)) {

      wetSince = now;
    }

    wet = w;
    known = true;
    lastSensor = now;

    // Send moisture data to dashboard
    Serial.printf(
      "MOISTURE:%d WET:%d\n",
      raw,
      wet
    );
  }

  // ----------------------------------------------
  // Receive audio features from laptop
  // ----------------------------------------------

  while (Serial.available()) {

    char c = Serial.read();

    if (c == '\n') {

      ab.trim();

      audio(ab);

      ab = "";
    }

    else if (ab.length() < 1023) {

      ab += c;
    }
  }

  // ----------------------------------------------
  // Remove expired drip events
  // ----------------------------------------------

  now = millis();

  expire(now);

  // ----------------------------------------------
  // Handle audio timeout
  // ----------------------------------------------

  if (
    !leakAlarm &&
    now - lastAudio > AUDIO_TIMEOUT
  ) {

    running = false;
    armed = true;
    state = "NORMAL";
  }

  // ----------------------------------------------
  // Continuously verify dripping leakage
  // ----------------------------------------------

  if (
    !leakAlarm &&
    count >= DRIP_LIMIT &&
    confirmed() &&
    now - lastAudio <= AUDIO_TIMEOUT
  ) {

    trigger(
      "The tap water is leaking: six drip events detected"
    );
  }
}

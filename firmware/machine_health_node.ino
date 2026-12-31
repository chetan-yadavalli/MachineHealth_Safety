#include <Adafruit_MPU6050.h>
#include <Adafruit_Sensor.h>
#include <ESP32Servo.h>
#include <Wire.h>
#include <math.h>

Adafruit_MPU6050 mpu;
Servo safetyServo;

const int PIN_SDA = 8;
const int PIN_SCL = 9;
const int PIN_TRIG = 4;
const int PIN_ECHO = 5;
const int PIN_SERVO = 6;
const int WINDOW_SIZE = 5;

enum SystemState { NORMAL, WARNING, LOCKED };
SystemState currentState = NORMAL;
float accelHistory[WINDOW_SIZE] = {0};
int windowIdx = 0;
unsigned long servoTestUntil = 0;
bool sensorReady = false;

float readDistanceCm() {
  digitalWrite(PIN_TRIG, LOW);
  delayMicroseconds(2);
  digitalWrite(PIN_TRIG, HIGH);
  delayMicroseconds(10);
  digitalWrite(PIN_TRIG, LOW);
  const unsigned long duration = pulseIn(PIN_ECHO, HIGH, 30000);
  return duration == 0 ? 999.0f : (duration * 0.0343f) / 2.0f;
}

void handleCommand() {
  if (!Serial.available()) return;
  String command = Serial.readStringUntil('\n');
  command.trim();
  if (command == "RESET" && sensorReady) {
    currentState = NORMAL;
    servoTestUntil = 0;
    safetyServo.write(0);
  } else if (command == "SERVO:180" && currentState != LOCKED) {
    servoTestUntil = millis() + 1500;
    safetyServo.write(180);
  }
}

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(20);
  Wire.begin(PIN_SDA, PIN_SCL);
  pinMode(PIN_TRIG, OUTPUT);
  pinMode(PIN_ECHO, INPUT);
  safetyServo.setPeriodHertz(50);
  safetyServo.attach(PIN_SERVO, 500, 2400);
  safetyServo.write(0);
  sensorReady = mpu.begin();
  if (sensorReady) {
    mpu.setAccelerometerRange(MPU6050_RANGE_8_G);
    mpu.setFilterBandwidth(MPU6050_BAND_21_HZ);
  } else {
    currentState = LOCKED;
    safetyServo.write(90);
  }
}

void loop() {
  handleCommand();
  float distance = 999.0f;
  float averageShake = 0.0f;

  if (sensorReady) {
    sensors_event_t acceleration, gyroscope, temperature;
    mpu.getEvent(&acceleration, &gyroscope, &temperature);
    distance = readDistanceCm();
    const float totalAcceleration = sqrtf(
      sq(acceleration.acceleration.x) +
      sq(acceleration.acceleration.y) +
      sq(acceleration.acceleration.z)
    );
    const float netAcceleration = fabsf(totalAcceleration - 9.81f);
    accelHistory[windowIdx] = netAcceleration;
    windowIdx = (windowIdx + 1) % WINDOW_SIZE;
    for (int i = 0; i < WINDOW_SIZE; i++) averageShake += accelHistory[i];
    averageShake /= WINDOW_SIZE;

    if (distance < 10.0f || averageShake > 6.0f) {
      currentState = LOCKED;
    } else if (currentState != LOCKED) {
      currentState = (distance < 25.0f || averageShake > 2.5f) ? WARNING : NORMAL;
    }
  }

  if (currentState == LOCKED) {
    safetyServo.write(90);
  } else if (servoTestUntil != 0 && (long)(millis() - servoTestUntil) < 0) {
    // The brief actuator test never overrides a safety lock.
  } else {
    servoTestUntil = 0;
    safetyServo.write(0);
  }

  const char* stateLabels[] = {"NORMAL", "WARNING", "LOCKED"};
  Serial.printf(
    "{\"state\":\"%s\",\"shake\":%.2f,\"dist_cm\":%.1f}\n",
    stateLabels[currentState], averageShake, distance
  );
  delay(100);
}
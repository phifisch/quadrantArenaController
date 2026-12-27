/*
Software designed to run on the Seeduino Xiao RP2040
Controls the temperature/humidity sensor attached to the quadrant arena (4-way RGB olfactometer).

RESILIENCE UPGRADES:
1. Setup Retry Loop: Attempts to connect to sensors multiple times on boot.
2. Serial Timeout: Doesn't hang if USB isn't connected.
3. Thermal Fail-Safe: Turns OFF heaters immediately if sensor read fails.
*/

 /*
 If you send a manual getTH command over Serial, the main loop() will start talking to the I2C bus. 
 If the (4-second) thermostat timer fires at that exact millisecond, the callback will also try to talk to the I2C bus.
 Add our retries, delay() calls, and I2C re-initializations into the mix, and a collision is guaranteed. 
 This leads to the I2C bus locking up or an MCU crash. Quite likely, that's why I never managed to run the dual sensors with thermostat control in tests
 TO REMEDY:
 We'll remove the reading of the sensor, which takes a certain time and may even call delay(). 
 Instead set a flag and do the actual sensor reading in the main loop. 
 */

#define DEBUG  false

#define AHT21_TEMPERATURE_SENSOR    true
#define SHT41_TEMPERATURE_SENSOR    true

#define HEATER_ADDED  true
#define FAST_HEATER_MARGIN  0.8 
#define HEATER_ENABLE_PIN    D9

#define AIRFLOW_SENSOR_PIN  A3

// I2C Settings
#define I2C_RETRIES 10
#define I2C_RETRY_DELAY_MS 50

#include <Wire.h>
#include <Arduino.h>

#include <Adafruit_AHTX0.h>
#include <Adafruit_SHT4x.h>

const byte N_commands = 10;
const char* commandList[N_commands] = {"getTH", "goHot", "beCool", 
  "heatPeltier", "heatFast", "stopHeater", 
  "standbyPeltier", 
  "thermostat off / <target> <margin>",
  "listCommands", "help" };


enum SensorType
{
  SENSOR_AHT21 = 0,
  SENSOR_SHT41,
  SENSOR_NONE = -1
};

class DualSensor
{
  /*This class is a wrapper around the 2 (possibly extended in the future?) sensors
  that we may encounter in our setup. 
  It is backwards compatible with older client-side code
  that requests temperature reads. [cite: 8]
  If there is only one sensor, it will read from that. [cite: 9]
  It defaults to the AHT21 sensor if present*/
  private:
      Adafruit_AHTX0 sensor_AHT21;
      Adafruit_SHT4x sensor_SHT41;
      bool aht_found = false;
      bool sht_found = false;
      SensorType default_sensor_id = SENSOR_NONE;
      
      // MOVED: Now a class member so we can reset it during re-initialization
      bool _i2c_started = false;
      const int max_retries = 2; // Will attempt the read up to 3 times total

  public:
      // Initialize both sensors with retry logic capability 
      bool begin() {
        // explicitly start i2c bus
        if (!_i2c_started) {
          Wire.begin();
          delay(10);
          _i2c_started = true;
        }
        // Determine if we need to slow down clock for stability (Standard 100kHz)
        Wire.setClock(50000);

        // --- Try to start AHT ---
        if (!aht_found) {
             #if DEBUG
             Serial.println("Attempting AHT21 connection...");
             #endif
             aht_found = sensor_AHT21.begin(&Wire);
             if (aht_found) {
                #if DEBUG
                Serial.println("SUCCESS: AHT21 found.");
                #endif
                if (default_sensor_id == SENSOR_NONE) default_sensor_id = SENSOR_AHT21;
             }
        }

        // --- Try to start SHT ---
        if (!sht_found) {
            #if DEBUG
            Serial.println("Attempting SHT4x connection...");
            #endif
            sht_found = sensor_SHT41.begin(&Wire); 
            if (sht_found) {
                #if DEBUG
                Serial.println("SUCCESS: SHT41 found.");
                #endif
                if (default_sensor_id == SENSOR_NONE) {
                    Serial.println("--> Auto-switching default to SHT41.");
                    default_sensor_id = SENSOR_SHT41;
                }
            }
        }

        // Return true if AT LEAST one is found
        return (aht_found || sht_found);
      }
      
      // NEW: Forcefully kills the I2C bus and restarts it
      void reinitialize() {
          #if DEBUG
          Serial.println("WARNING: Sensor connection lost. Re-initializing I2C bus...");
          #endif
          Wire.end();       // Shut down the I2C hardware
          delay(50);        // Give the bus lines time to settle
          _i2c_started = false;
          aht_found = false;
          sht_found = false;
          begin();          // Try to power up and find sensors again
      }

      SensorType getDefaultID() {
        return default_sensor_id;
      }

      // Check if a specific sensor is currently marked as present
      bool isPresent(SensorType id) {
          if (id == SENSOR_AHT21) return aht_found;
          if (id == SENSOR_SHT41) return sht_found;
          return false;
      }

    // --- OVERLOAD 1: Legacy Support --- 
    bool getEvent(sensors_event_t* humidity, sensors_event_t* temp) {
      if (default_sensor_id == SENSOR_NONE)
        return false;
      return getEvent((int)default_sensor_id, humidity, temp);
    }

    // --- OVERLOAD 2: Specific Addressing WITH RETRIES ---
    bool getEvent(int index, sensors_event_t* humidity, sensors_event_t* temp) {
      // Cast integer index to Enum for internal clarity 
      SensorType id = (SensorType)index;
      bool success = false;

      // mitigation 1 against sensor problems: Retry Loop
      for (int attempt = 0; attempt <= max_retries; attempt++) {
          if(id == SENSOR_AHT21) {
            if(aht_found) 
              success = sensor_AHT21.getEvent(humidity, temp);
          }
          else if (id == SENSOR_SHT41) {
            if(sht_found) 
              success = sensor_SHT41.getEvent(humidity, temp);
          }
          // Break out early if successful
          if (success) return true; 
          
          if (attempt < max_retries) delay(20); // Wait briefly before trying again
      }

      // mitigation 2 against sensor problems: re-initialization fallback
      reinitialize();
      delay(10);

      // One final attempt post-reset
      if(id == SENSOR_AHT21 && aht_found) {
          success = sensor_AHT21.getEvent(humidity, temp);
      }
      else if (id == SENSOR_SHT41 && sht_found) {
          success = sensor_SHT41.getEvent(humidity, temp);
      }

      if (success) return true;

      // invalid ID or repeated failure
      temp->temperature = -273; 
      humidity->relative_humidity = 0;
      return false;
  }
};



DualSensor tempHumSensor;

// Pin Definitions
#define PELTIER_ENABLE_PIN  D0
#define PELTIER_FWD_REV_PIN D1
#define PELTIER_PWM_PIN   D2

// Thermostat State
struct repeating_timer thermoTimer; 
volatile bool run_thermostat_check = false; // flag signalling need to read sensor in main loop
// volatile keyword tells the compiler not to optimize this variable away, as it can change at any time via the timer interrupt
float thermostat_temperature = 25.0; // Set a safe default
float thermostat_margin = 0.5;
SensorType thermostat_sensor = SENSOR_NONE;
int thermostat_error_count = 0; // Resilience counter
const int MAX_THERMO_ERRORS = 3; // Max consecutive errors before giving up

float tempC; // To store the temperature in C
float humidity; // To store the humidity

String cmdString = ""; // a String to hold incoming data
volatile bool cmdComplete = false; // whether the string is complete

// Forward declarations
void cool_down();
void heat_up();
void peltier_standby();
void enable_thermostat();
bool stop_thermostat();
bool thermostat_timer_callback(struct repeating_timer *thermo);
#if HEATER_ADDED
void heat_fast();
void stop_fast_heater();
#endif
void heat_peltier();
void listCommands();
bool process_thermostat();
void get_airflow();



void setup() {
  Serial.begin(57600);
  
  // RESILIENCE FIX 1: Non-blocking Serial Wait
  // Wait for Serial to open, but max out at 3 seconds so code runs without USB
  unsigned long startWait = millis();
  while(!Serial && (millis() - startWait < 3000)); 

  Serial.println("boot: System Starting...");

  // RESILIENCE FIX 2: Sensor Initialization Retry Loop
  // Sometimes sensors need a moment to power up. We try multiple times.
  bool sensors_ready = false;
  for(int i = 0; i < I2C_RETRIES; i++) {
      if (tempHumSensor.begin()) {
          sensors_ready = true;
          break; // Found at least one!
      }
      Serial.print("Retry "); Serial.print(i+1); Serial.println("... Sensors not found. Waiting...");
      delay(I2C_RETRY_DELAY_MS);
  }

  if (!sensors_ready) {
    Serial.println("CRITICAL ERROR: No sensors detected after retries. Check Wiring.");
    // Blink LED to indicate fatal error?
  } else {
    Serial.println("System Initialized with Sensors.");
  }

  // Pin Setup
  pinMode(PELTIER_ENABLE_PIN, OUTPUT);
  digitalWrite(PELTIER_ENABLE_PIN, LOW);
  pinMode(PELTIER_FWD_REV_PIN, OUTPUT);
  pinMode(PELTIER_PWM_PIN, OUTPUT);
  digitalWrite(PELTIER_PWM_PIN, LOW);
  pinMode(HEATER_ENABLE_PIN, OUTPUT);
  digitalWrite(HEATER_ENABLE_PIN, LOW);
  // Ensure off at boot
  peltier_standby();
}

void loop() {
  // Check if the timer signaled us to run the thermostat logic
  if (run_thermostat_check) {
      run_thermostat_check = false; // Reset the flag immediately
      process_thermostat();         // all the talking to the I2C bus without interference
  }

  // check for commands
  if(cmdComplete) {
    // Process Command
    if(strncmp(cmdString.c_str(), "getTH", 5)==0) {
      int requested_index = SENSOR_NONE; 
      int args_parsed = sscanf(cmdString.c_str(), "getTH %d", &requested_index); 

      // Clean up string immediately
      cmdString = "";
      cmdComplete = false;

      sensors_event_t new_humidity, temp;
      bool success = false;

      if (args_parsed == 1 && requested_index >= 0) {
        success = tempHumSensor.getEvent(requested_index, &new_humidity, &temp);
      } else {
        success = tempHumSensor.getEvent(&new_humidity, &temp);
        requested_index = (int)tempHumSensor.getDefaultID();
      }

      if(success) {
        tempC = (temp.temperature);
        humidity = (new_humidity.relative_humidity);

        Serial.print("Temperature [degC] = ");
        Serial.print(tempC);
        Serial.print("\tHumidity [%] = ");
        Serial.print(humidity);
        Serial.print("\tSensor = ");
        switch(requested_index){
          case SENSOR_AHT21: Serial.print("AHT"); break;
          case SENSOR_SHT41: Serial.print("SHT"); break;
          default: Serial.print(requested_index);
        }
        Serial.print("\n");
      } else {
        Serial.print("Temperature [degC] = -273");
        Serial.print("\tHumidity [%] = -1");
        Serial.println("\tSensor = Failed to read sensor.");
      }
    }
    
    else if(strncmp(cmdString.c_str(), "beCool", 6) ==0 ) {
      cmdString = ""; cmdComplete = false;
      cool_down();
    }
    
    else if(strncmp(cmdString.c_str(), "goHot", 5) ==0 ) {
      cmdString = ""; cmdComplete = false;
      #if HEATER_ADDED
        heat_fast();
      #else
        heat_up();
      #endif
    }

    else if( strncmp(cmdString.c_str(), "heatPeltier", 11) == 0 ) {
      cmdString = ""; cmdComplete = false;
      heat_up();
    }

    #if HEATER_ADDED
    else if(strncmp(cmdString.c_str(), "heatFast", 8) == 0 ) {
      cmdString = ""; cmdComplete = false;
      heat_fast();
    }
    else if(strncmp(cmdString.c_str(), "stopHeater", 10) == 0 ){
      cmdString = ""; cmdComplete = false;
      stop_fast_heater();
    }
    #endif
    
    else if(strncmp(cmdString.c_str(), "standbyPeltier", 14) == 0) {
      cmdString = ""; cmdComplete = false;
      peltier_standby();
    }

    else if(strncmp(cmdString.c_str(), "thermostat", 10) == 0) {
      if(strncmp(cmdString.c_str(), "thermostat off", 14) == 0) {
        stop_thermostat();
        peltier_standby(); // Ensure we are actually off
      }
      else {
        char targetTemp_str[12] = {'\0'};
        char tempMargin_str[12] = {'\0'};
        int sensorIndex = (int)thermostat_sensor; 
        
        // Reset to default if not currently set
        if (sensorIndex < 0) sensorIndex = (int)tempHumSensor.getDefaultID();

        // Safe parsing
        int matched = sscanf(cmdString.c_str(), "thermostat %11s %11s %d", targetTemp_str, tempMargin_str, &sensorIndex);
        
        if(matched >= 1)   thermostat_temperature = (float)(atof(targetTemp_str));
        if(matched >= 2)   thermostat_margin = (float)(atof(tempMargin_str));        
        if(matched >= 3)   thermostat_sensor = (SensorType)sensorIndex;

        // Check if the sensor we want actually exists
        if (!tempHumSensor.isPresent(thermostat_sensor)) {
             Serial.println("Error: Cannot start thermostat. Requested sensor not present.");
        } else {
             enable_thermostat();
        }
      }
      cmdString = ""; cmdComplete = false;
    }
    else if(strncmp(cmdString.c_str(), "help", 4) == 0 || strncmp(cmdString.c_str(), "listCommands", 12) == 0 ) {
      cmdString = ""; cmdComplete = false;
      list_commands_to_serial();
    }
    else if (strncmp(cmdString.c_str(), "getFlow", 7) == 0) {
      cmdString = ""; cmdComplete = false;
      get_airflow();
    }
    else {
      // Ignore empty newlines
      if (cmdString.length() > 1) Serial.println("Unknown command");
      cmdString = "";
      cmdComplete = false;
    }
  }
}

void serialEvent() {
  while (Serial.available()) {
    // get the new byte:
    char inChar = (char)Serial.read();
    // add it to the command string:
    cmdString += inChar;
    // if the incoming character is a newline, set a flag so the main loop can
    // do something about it:
    if (inChar == '\n')
      cmdComplete = true;
  }
}

void get_airflow() {
  int val = analogRead(AIRFLOW_SENSOR_PIN);
  Serial.print("voltage_integer=");
  Serial.println(val);
}

void cool_down() {
  #if HEATER_ADDED
  stop_fast_heater();
  #endif
  digitalWrite(PELTIER_ENABLE_PIN, HIGH);
  digitalWrite(PELTIER_FWD_REV_PIN, HIGH);
  // analogWrite(PELTIER_PWM_PIN, 255);
  digitalWrite(PELTIER_PWM_PIN, HIGH);
}

void heat_up() {
  /* uses the peltier element for heating, so it heats rather slowly*/
  digitalWrite(PELTIER_ENABLE_PIN, HIGH);
  digitalWrite(PELTIER_FWD_REV_PIN, LOW);
  digitalWrite(PELTIER_PWM_PIN, HIGH);
}

void peltier_standby() {
  digitalWrite(PELTIER_ENABLE_PIN, LOW);
  digitalWrite(PELTIER_PWM_PIN, LOW);
  #if HEATER_ADDED
  stop_fast_heater();
  #endif
}

#if HEATER_ADDED
void heat_fast() {
  /* uses the extra (ceramic) heater element, so it heats faster (and no risk of breaking peltier)*/
  digitalWrite(HEATER_ENABLE_PIN, HIGH);
}

void stop_fast_heater() {
  digitalWrite(HEATER_ENABLE_PIN, LOW);
}
#endif

// ---------------- THERMOSTAT ----------------

void enable_thermostat() {
  cancel_repeating_timer(&thermoTimer); 
  
  if (thermostat_sensor == SENSOR_NONE) 
      thermostat_sensor = tempHumSensor.getDefaultID();

  if (thermostat_sensor == SENSOR_NONE) {
      Serial.println("Thermostat Error:\tNo Valid Sensor Selected");
      return;
  }
  
  thermostat_error_count = 0; // Reset error counter
  Serial.print("Thermostat status:\tThermostat ENABLED, Target= "); Serial.println(thermostat_temperature);
  
  add_repeating_timer_ms(-4000, thermostat_timer_callback, NULL, &thermoTimer);
}

bool stop_thermostat(){
  bool cancelled = cancel_repeating_timer(&thermoTimer);
  Serial.println("Thermostat status:\tThermostat DISABLED.");
  return cancelled;
}

// RESILIENCE FIX 3: Fail-safe Callback that does no i2c communication
bool thermostat_timer_callback(struct repeating_timer *thermo) {
  run_thermostat_check = true; // Signal the main loop to run the logic
  return true; // Keep the timer running
}


bool process_thermostat() {
  /*The system will aggressively try to recover itself, safely keep the heaters off while doing so, 
  and shut down the automated thermostat if the hardware is truly offline.
  */
  static sensors_event_t current_humidity, current_temp;
  bool success = false;
  
  // 1. attempt read
  if (thermostat_sensor >= 0)
    success = tempHumSensor.getEvent(thermostat_sensor, &current_humidity, &current_temp);
  else // this shouldn't actually happen because of extra line in enable_thermostat
    success = tempHumSensor.getEvent(&current_humidity, &current_temp); // populate temp and humidity objects with fresh data, legacy call

  // 2. handle failure
  if (!success) {
      thermostat_error_count++;
      
      // FAIL-SAFE ACTION: If we can't read temp, turn OFF heater immediately.
      // Do NOT leave previous state active.
      peltier_standby(); 
      
      Serial.print("Thermostat Warning:\tSensor Read Failed. (");
      Serial.print(thermostat_error_count);
      Serial.print("/"); Serial.print(MAX_THERMO_ERRORS); Serial.println(")");

      if (thermostat_error_count >= MAX_THERMO_ERRORS) {
          Serial.println("Thermostat ERROR:\tToo many errors. Stopping thermostat.");
          // but cancelling explicitly is safer.
          // return false; // Note: Returning false here usually stops the timer in RP2040 SDK
          // instead of returning false, we now need to cancel timer explicitly (becasue external function)
          cancel_repeating_timer(&thermoTimer); // Stop the timer
          return false ; // exit function, return false for "no success"
      }
      return false; // retry next cycle, return false for "no success"
  }

  // 3. Handle SUCCESS
  thermostat_error_count = 0; // Reset counter on success
  tempC = (current_temp.temperature);
  
  // Logic
  if(tempC < (thermostat_temperature - thermostat_margin)) {
    #if HEATER_ADDED 
      if(tempC < (thermostat_temperature - FAST_HEATER_MARGIN)) {
        heat_fast();
      }
      else {
        heat_up();
      }
    #else
      heat_up();
    #endif
  }
  else if(tempC > (thermostat_temperature + thermostat_margin)) {
    cool_down();
  }
  else {
    peltier_standby();
  }
  return true; // return true for "success"
}


void list_commands_to_serial() {
  Serial.println("Here are all the valid commands: ");
  for(byte i=0; i < N_commands; i++ ) {
    Serial.println(commandList[i]);
  }
}

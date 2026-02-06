/*

Software designed to run on the Seeduino Xiao RP2040

Controls the temperature/humpidity sensor attached to the quadrant arena (4-way RGB olfactometer).


*/

#define DEBUG false
#define HEATER_ADDED false
#define AHT21_TEMPERATURE_SENSOR true
#define SHT41_TEMPERATURE_SENSOR true
#define FAST_HEATER_MARGIN 0.8 // this is the margin outside of which the dedicated (non-peltier) heater is used for thermostat operation
#define HEATER_ENABLE_PIN D3
#include <Wire.h>
#include <Arduino.h>

#include <Adafruit_AHTX0.h>
#include <Adafruit_SHT4x.h>

enum SensorType
{
  SENSOR_AHT21 = 0,
  SENSOR_SHT41,
  SENSOR_NONE = -1
};

class DualSensor
{
  /*This class is a wrapper around the 2 (possibly extended in the future?) sensors
  that we may encounter in our setup. It is backwards compatible with older client-side code
  that requests temperature reads. If there is only one sensor, it will read from that.
  It defaults to the AHT21 sensor if present*/
private:
  Adafruit_AHTX0 sensor_AHT21;
  Adafruit_SHT4x sensor_SHT41;
  bool aht_found = false;
  bool sht_found = false;
  SensorType default_sensor_id = SENSOR_NONE;

public:
  // Adafruit_AHTX0 sensor_AHT21;
  // Adafruit_SHT4x sensor_SHT41;
  // Initialize both sensors

  bool begin()
  {
    // explicitly start i2c bus
    Wire.begin();
    // Try to start AHT

#if DEBUG
    Serial.println("init AHT21...");
#endif
    aht_found = sensor_AHT21.begin(&Wire);
    if (aht_found)
    {
      Serial.println("AHT21 found.");
      default_sensor_id = SENSOR_AHT21;
    }
    else
      Serial.println("Warning: AHT21 not found.");
    // Try to start SHT

#if DEBUG
    Serial.println("init SHT...");
#endif
    sht_found = sensor_SHT41.begin(&Wire);
    if (sht_found)
    {
      Serial.println("SHT41 found.");
      // If AHT was missing, make SHT the default automatically
      if (default_sensor_id == SENSOR_NONE)
      {
        Serial.println("--> Auto-switching default to SHT41.");
        default_sensor_id = SENSOR_SHT41;
      }
    }
    else
    {
      Serial.println("Warning: SHT41 not found.");
    } // Return true if AT LEAST one is found
    return (default_sensor_id != SENSOR_NONE);
  }

  SensorType getDefaultID()
  {
    return default_sensor_id;
  }

  /*bool getEvent(&sensors_event_t temperature, &sensors_event_t humidity) {
    bool outcome1 = sensor_AHT21.getEvent(temperature, humidity);
    bool outcome2 = sensor_SHT41.getEvent(temperature, humidity);
    return (outcome1 && outcome2)
  } */

  // --- OVERLOAD 1: Legacy Support with default selection ---
  // This matches the signature called by old code, using 'getTH'
  // We default this to Sensor 0 (AHT) to act as the primary control sensor.
  bool getEvent(sensors_event_t *humidity, sensors_event_t *temp)
  {
    if (default_sensor_id == SENSOR_NONE)
      return false;
    // return getEvent(0, humidity, temp);
    return getEvent((int)default_sensor_id, humidity, temp);
  }

  // --- OVERLOAD 2: Specific Addressing ---
  // Allows requesting a specific sensor index
  bool getEvent(int index, sensors_event_t *humidity, sensors_event_t *temp)
  {
    // Cast integer index to Enum for internal clarity
    SensorType id = (SensorType)index;
    // if (id == 0 && aht_found) {
    if (id == 0)
    {
      if (!aht_found)
      {
        Serial.println("requesting from AHT, but is not found!");
        return false;
      }
      return sensor_AHT21.getEvent(humidity, temp);
    }
    // else if (id == 1 && sht_found) {
    else if (id == 1)
    {
      if (!sht_found)
      {
        Serial.println("requesting from SHT, but is not found!");
        return false;
      }
      return sensor_SHT41.getEvent(humidity, temp);
    }
    // If requested sensor isn't valid/found, zero out data and return false
    temp->temperature = -273;
    humidity->relative_humidity = 0;
    return false;
  }
};

DualSensor tempHumSensor;
/*
#elif AHT21_TEMPERATURE_SENSOR
  #include <Adafruit_AHTX0.h>
  Adafruit_AHTX0 tempHumSensor;
#elif SHT41_TEMPERATURE_SENSOR
  #include <Adafruit_SHT4x.h>
  Adafruit_SHT4x tempHumSensor;
#endif
*/

// no imports needed for controlling Peltier with MikroE H-bridge 8 (direct digital out to board)
#define PELTIER_ENABLE_PIN D0
#define PELTIER_FWD_REV_PIN D1
#define PELTIER_PWM_PIN D2
struct repeating_timer thermoTimer; // a struct to hold the timer data for the thermostat
float thermostat_temperature = -273.;
float thermostat_margin = 0.5;
SensorType thermostat_sensor = SENSOR_NONE;
float tempC; // To store the temperature in C
float humidity; // To store the humidity
String cmdString = ""; // a String to hold incoming data
bool cmdComplete = false; // whether the string is complete

// Forward declarations
void cool_down();
void heat_up();
void peltier_standby();
void enable_thermostat();
bool stop_thermostat();
bool thermostat_timer_callback(struct repeating_timer *thermo);

void setup()
{
  // put your setup code here, to run once:
  Serial.begin(9600);
  while (!Serial)
    ; // wait until Serial is fully initialized
  // AHT20 start
  Serial.println("Initializing Dual Sensor Setup...");
  if (!tempHumSensor.begin())
  {
    Serial.println("Could not find any sensors? Check wiring");
  }
  else
  {
    Serial.println("Sensors initialized.");
  }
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

void loop()
{
  if (cmdComplete)
  {
    if (strncmp(cmdString.c_str(), "getTH", 5) == 0) // strcmp returns 0 when equal (can also be >0 or <0)
    {
      int requested_index = SENSOR_NONE; // Default to -1
      // Check if user sent "getTH 1" or just "getTH"
      int args_parsed = sscanf(cmdString.c_str(), "getTH %d", &requested_index); // sscanf returns the number of items successfully read
      // clear the string ASAP to prevent double processing
      cmdString = "";
      cmdComplete = false;
      sensors_event_t new_humidity, temp;
      bool success = false;
      // If user provided specific sensor index (0 or 1), use it.
      // If user typed simply "getTH", use the legacy overload.
      if (args_parsed == 1 && requested_index >= 0)
      {
        success = tempHumSensor.getEvent(requested_index, &new_humidity, &temp);
      }
      else
      {
        success = tempHumSensor.getEvent(&new_humidity, &temp);
        // For display purposes, grab the ID that was actually used
        requested_index = (int)tempHumSensor.getDefaultID();
      }

      // tempHumSensor.getEvent(&new_humidity, &temp);// populate temp and humidity objects with fresh data
      if (success)
      {
        tempC = (temp.temperature);
        humidity = (new_humidity.relative_humidity);
        // Serial.println( sprintf("Temperature [degC] = %f\tHumidity [%] = %f",tempC,humidity) ); //%f doesn't work in Arduino
        // pack results into multiple output operations
        Serial.print("Temperature [degC] = ");
        Serial.print(tempC);
        Serial.print("\tHumidity [%] = ");
        Serial.print(humidity);
        Serial.print("\tSensor = ");
        switch (requested_index)
        {
        case SENSOR_AHT21:
          Serial.print("AHT");
          break;
        case SENSOR_SHT41:
          Serial.print("SHT");
          break;
        default:
          Serial.print(requested_index);
        }

        // if(requested_index == SENSOR_AHT)    Serial.print("AHT");
        // else
        //   if(requested_index == SENSOR_SHT)   Serial.print("SHT");
        // else
        //   Serial.print(requested_index);
        Serial.print("\n");
      }
    }
    else if (strncmp(cmdString.c_str(), "beCool", 6) == 0)
    {
      // clear the string:
      cmdString = "";
      cmdComplete = false;
      // Serial.println("cooling down");
      cool_down();
    }
    else if (strncmp(cmdString.c_str(), "goHot", 5) == 0)
    {
      cmdString = "";
      cmdComplete = false;
      // Serial.println("heating up");
#if HEATER_ADDED
      heat_fast();
#else
      heat_up();
#endif
    }
#if HEATER_ADDED
    else if (strncmp(cmdString.c_str(), "heatFast", 8) == 0)
    {
      cmdString = "";
      cmdComplete = false;
      heat_fast();
    }
    else if (strncmp(cmdString.c_str(), "stopHeater", 10) == 0)
    {
      cmdString = "";
      cmdComplete = false;
      stop_fast_heater();
    }
#endif
    else if (strncmp(cmdString.c_str(), "standbyPeltier", 14) == 0)
    {
      cmdString = "";
      cmdComplete = false;
      peltier_standby();
    }
    else if (strncmp(cmdString.c_str(), "thermostat", 10) == 0)
    {
      if (strncmp(cmdString.c_str(), "thermostat off", 14) == 0)
      {
        stop_thermostat();
#if HEATER_ADDED
        stop_fast_heater();
#endif
      }
      else
      {
        // enable_thermostat()
        char targetTemp_str[12] = {'\0'};
        char tempMargin_str[12] = {'\0'};
        int sensorIndex = thermostat_sensor; //
        uint8_t matched = sscanf(cmdString.c_str(), "thermostat %s %s %d", &targetTemp_str, &tempMargin_str, &sensorIndex);
        if (matched >= 1)
          thermostat_temperature = (float)(atof(targetTemp_str));
        if (matched >= 2)
          thermostat_margin = (float)(atof(tempMargin_str));
        enable_thermostat();
      }
      cmdString = "";
      cmdComplete = false;
    }
    else
    {
      Serial.println("Unknown command");
      cmdString = "";
      cmdComplete = false;
    }
  }
}

void serialEvent()
{
  while (Serial.available())
  {
    // get the new byte:
    char inChar = (char)Serial.read();
    // add it to the command string:
    cmdString += inChar;
    // if the incoming character is a newline, set a flag so the main loop can
    // do something about it:
    if (inChar == '\n')
    {
      cmdComplete = true;
    }
  }
}

void cool_down()
{
#if HEATER_ADDED
  stop_fast_heater();
#endif
  digitalWrite(PELTIER_ENABLE_PIN, HIGH);
  digitalWrite(PELTIER_FWD_REV_PIN, HIGH);
  analogWrite(PELTIER_PWM_PIN, 255);
  // digitalWrite(PELTIER_PWM_PIN, HIGH);
}

void heat_up()
{
  /* uses the peltier element for heating, so it heats rather slowly*/
  digitalWrite(PELTIER_ENABLE_PIN, HIGH);
  digitalWrite(PELTIER_FWD_REV_PIN, LOW);
  // analogWrite(PWM_PIN, 255);
  digitalWrite(PELTIER_PWM_PIN, HIGH);
}

void peltier_standby()
{
  digitalWrite(PELTIER_ENABLE_PIN, LOW);
  digitalWrite(PELTIER_PWM_PIN, LOW);
#if HEATER_ADDED
  stop_fast_heater();
#endif
}

#if HEATER_ADDED
void heat_fast()
{
  /* uses the extra (ceramic) heater element, so it heats faster (and no risk of breaking peltier)*/
  digitalWrite(HEATER_ENABLE_PIN, HIGH);
}

void stop_fast_heater()
{
  digitalWrite(HEATER_ENABLE_PIN, LOW);
}
#endif

void enable_thermostat()
{
  cancel_repeating_timer(&thermoTimer); // cancel any existing timer to ward against errors
  if (thermostat_sensor == SENSOR_NONE)
    thermostat_sensor = tempHumSensor.getDefaultID();
  // Initialize the timer
  // Args: (delay in ms, callback function, user data, pointer to timer struct)
  // A negative delay (-4000) means the delay is between the *start* of one call
  // and the start of the next (precise frequency).
  add_repeating_timer_ms(-4000, thermostat_timer_callback, NULL, &thermoTimer);
}

bool stop_thermostat()
{
  bool cancelled = cancel_repeating_timer(&thermoTimer);
  return cancelled;
}

bool thermostat_timer_callback(struct repeating_timer *thermo)
{
  static sensors_event_t current_humidity, current_temp;
  bool success = false;
  if (thermostat_sensor >= 0)
    success = tempHumSensor.getEvent(thermostat_sensor, &current_humidity, &current_temp); // populate temp and humidity objects with fresh data, legacy call
  else // this shouldn't actually happen because of extra line in enable_thermostat
    success = tempHumSensor.getEvent(&current_humidity, &current_temp); // populate temp and humidity objects with fresh data, legacy call
  if (!success)
    return true; // need to abort here, making sure to run again
  tempC = (current_temp.temperature);
  if (tempC < (thermostat_temperature - thermostat_margin))
  {
#if HEATER_ADDED // enable this bit only when the heater is added to setup
    if (tempC < (thermostat_temperature - FAST_HEATER_MARGIN))
    {
      heat_fast();
    }
    else
    {
      heat_up();
    }
#else
    heat_up();
#endif
  }
  else if (tempC > (thermostat_temperature + thermostat_margin))
  {
    cool_down();
  }
  else
  {
    peltier_standby();
  }
  return true;
}
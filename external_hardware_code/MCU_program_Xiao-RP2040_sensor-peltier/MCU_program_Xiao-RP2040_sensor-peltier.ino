/*
Software designed to run on the Seeduino Xiao RP2040
Controls the temperature/humpidity sensor attached to the quadrant arena (4-way RGB olfactometer).

*/

#define AHT21_TEMPERATURE_SENSOR
#define SHT41_TEMPERATURE_SENSOR  


#include <Wire.h>
#include <Arduino.h>

#ifdef AHT21_TEMPERATURE_SENSOR
  #include <Adafruit_AHTX0.h>
  Adafruit_AHTX0 tempHumSensor;
#endif

#ifdef SHT41_TEMPERATURE_SENSOR
  #include <Adafruit_SHT4x.h>
  Adafruit_SHT4x tempHumSensor;
#endif


// no imports needed for controlling Peltier with MikroE H-bridge 8 (direct digital out to board)
#define PELTIER_ENABLE_PIN  D0
#define PELTIER_FWD_REV_PIN D1
#define PELTIER_PWM_PIN   D2
struct repeating_timer thermoTimer; // a struct to hold the timer data for the thermostat
float thermostat_temperature = -273.;
float thermostat_margin = 0.5;

float tempC; //To store the temperature in C
float humidity; //To store the humidity


String cmdString = "";      // a String to hold incoming data
bool cmdComplete = false;  // whether the string is complete

void setup() {
  // put your setup code here, to run once:
  Serial.begin(9600);
  // AHT20 start
  Serial.println("Adafruit AHT10/AHT20 demo!");
  if (! tempHumSensor.begin()) {
    Serial.println("Could not find AHT? Check wiring");
    // while (1) delay(10);
  }
  Serial.println("AHT10 or AHT20 found");

  pinMode(PELTIER_ENABLE_PIN, OUTPUT);
  pinMode(PELTIER_FWD_REV_PIN, OUTPUT);
  pinMode(PELTIER_PWM_PIN, OUTPUT);

}


void loop() {

  if(cmdComplete)
  {
    if(strncmp(cmdString.c_str(), "getTH", 5)==0) // strcmp returns 0 when equal (can also be >0 or <0)
    {
      // clear the string:
      cmdString = "";
      cmdComplete = false;

      sensors_event_t humidity1, temp;
      tempHumSensor.getEvent(&humidity1, &temp);// populate temp and humidity objects with fresh data
      tempC = (temp.temperature);
      humidity = (humidity1.relative_humidity);

      //pack results into single output operation
      // Serial.println( sprintf("Temperature [degC] = %f\tHumidity [%] = %f",tempC,humidity1) );
      Serial.print("Temperature [degC] = ");
      Serial.print(tempC);
      Serial.print("\tHumidity [%] = ");
      Serial.print(humidity);
      Serial.print("\n");
    }
    
    else if(strncmp(cmdString.c_str(), "beCool", 6) ==0 ) {
      // clear the string:
      cmdString = "";
      cmdComplete = false;
      // Serial.println("cooling down");
      cool_down();
    }
    
    else if(strncmp(cmdString.c_str(), "goHot", 5) ==0 ) {
      cmdString = "";
      cmdComplete = false;
      // Serial.println("heating up");
      heat_up();
    }
    
    else if(strncmp(cmdString.c_str(), "standbyPeltier", 14) == 0) {
      cmdString = "";
      cmdComplete = false;
      peltier_standby();
    }

    else if(strncmp(cmdString.c_str(), "thermostat", 10) == 0) {
      
      if(strncmp(cmdString.c_str(), "thermostat off", 14) == 0) {
        stop_thermostat();
      }
      else {
        // enable_thermostat()
        char targetTemp_str[12] = {'\0'};
        char tempMargin_str[12] = {'\0'};
        uint8_t matched = sscanf(cmdString.c_str(), "thermostat %s %s", &targetTemp_str, &tempMargin_str);
        if(matched == 1) {
          thermostat_temperature = (float)(atof(targetTemp_str));
        }
        else if(matched == 2) {
          thermostat_temperature = (float)(atof(targetTemp_str));
          thermostat_margin = (float)(atof(tempMargin_str));
        }

        enable_thermostat();
      }

      cmdString = "";
      cmdComplete = false;
    }
    else {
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
    if (inChar == '\n') {
      cmdComplete = true;
    }
  }
}

void cool_down() {
  digitalWrite(PELTIER_ENABLE_PIN, HIGH);
  digitalWrite(PELTIER_FWD_REV_PIN, HIGH);
  analogWrite(PELTIER_PWM_PIN, 255);
  // digitalWrite(PELTIER_PWM_PIN, HIGH);
}

void heat_up() {
  digitalWrite(PELTIER_ENABLE_PIN, HIGH);
  digitalWrite(PELTIER_FWD_REV_PIN, LOW);
  // analogWrite(PWM_PIN, 255);
  digitalWrite(PELTIER_PWM_PIN, HIGH);
}

void peltier_standby() {
  digitalWrite(PELTIER_ENABLE_PIN, LOW);
  digitalWrite(PELTIER_PWM_PIN, LOW);
}

void enable_thermostat() {
  // Initialize the timer
  // Args: (delay in ms, callback function, user data, pointer to timer struct)
  // A negative delay (-4000) means the delay is between the *start* of one call 
  // and the start of the next (precise frequency).
  add_repeating_timer_ms(-4000, thermostat_timer_callback, NULL, &thermoTimer);
}

bool stop_thermostat(){
  bool cancelled = cancel_repeating_timer(&thermoTimer);
  return cancelled;
}

bool thermostat_timer_callback(struct repeating_timer *thermo) {
  static sensors_event_t current_humidity, current_temp;
    //Tim had to change to humidity1
  tempHumSensor.getEvent(&current_humidity, &current_temp);// populate temp and humidity objects with fresh data
  tempC = (current_temp.temperature);
  if(tempC < (thermostat_temperature - thermostat_margin)){
    heat_up();
  }
  else if(tempC > (thermostat_temperature + thermostat_margin)) {
    cool_down();
  }
  return true;
}


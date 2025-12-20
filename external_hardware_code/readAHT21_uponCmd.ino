#include <Wire.h>
#include <Adafruit_AHTX0.h>

float tempC; //To store the temperature in C
float humidity; //To store the humidity

Adafruit_AHTX0 aht;

String cmdString = "";      // a String to hold incoming data
bool cmdComplete = false;  // whether the string is complete

void setup() {
  // put your setup code here, to run once:
  Serial.begin(9600);
  // AHT20 start
  Serial.println("Adafruit AHT10/AHT20 demo!");
  if (! aht.begin()) {
    Serial.println("Could not find AHT? Check wiring");
    // while (1) delay(10);
  }
  Serial.println("AHT10 or AHT20 found");
}

void loop() {
  // put your main code here, to run repeatedly:
  if(cmdComplete)
  {
    if(strcmp(cmdString.c_str(), "getTH\n")==0) // strcmp returns 0 when equal (can also be >0 or <0)
    {
      // clear the string:
      cmdString = "";
      cmdComplete = false;

      sensors_event_t humidity1, temp; //Tim had to change to humidity1
      aht.getEvent(&humidity1, &temp);// populate temp and humidity objects with fresh data

      tempC = (temp.temperature);
      humidity = (humidity1.relative_humidity);

      //pack results into single output operation
      Serial.println( sprintf("Temperature [degC] = %f\tHumidity [%] = %f",tempC,humidity1) );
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

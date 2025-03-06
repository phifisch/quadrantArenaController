# This is a version intended to run on Circuitpython
# get the proper circuitpython for your board
# this is NOT properly TESTED
import time
import board
import digitalio
#import adafruit_dht
from AHT21 import AHT21
import usb_cdc

# Set up USB serial communication
usb_serial = usb_cdc.data

# Initial the dht device, with data pin connected to:
# dhtDevice = adafruit_dht.DHT22(board.D3)

led = digitalio.DigitalInOut(board.LED)
led.direction = digitalio.Direction.OUTPUT
led.value = True


time.sleep(0.1) # the aht21 sensor needs 100ms after power-on, just make sure
i2c = board.I2C()
print(i2c.try_lock())
print('attempting address at 0x38:',i2c.probe(0x38)) #default address is 0x38
# res = bytearray(6)
# print(i2c.writeto_then_readfrom(0x38, [0x71], res))
# print(res)
sens = AHT10(i2c)
# print(sens.status)
# print(sens.temperature)
# print(sens.relative_humidity)

# i=0
while True:
    if usb_serial.in_waiting > 0:
        command_bytes = usb_serial.readline()
        command_string = command_bytes.decode("ascii").strip()
        if command_string == "getTH":
            temperature = sensor.temperature
            humidity = sensor.relative_humidity

            result_string = f"Temperature [degC] = {temperature:.2f}\tHumidity [%] = {humidity:.2f}"
            usb_serial.write(result_string.encode("ascii")+b'\r\n') # Encode string back to bytes
            # usb_serial.write(b"\r\n") # send a new line
        else:
            if command_string != "":
                usb_serial.write(b"Unknown command\r\n") # Send message if command is unknown.
    time.sleep(0.1) # Small delay
    
    # for i in range(20):
    print('status:',sens.status)
    print('temperature:',sens.temperature)
    print('humidity:',sens.relative_humidity)
    time.sleep(1)


"""
Usage example:
pc = PeltierController(25., 1.)

# check if it heats properly
pc.heat_up()
time.sleep(20)
pc.read_temperature()

# check if it cools properly
pc.cool_down()
time.sleep(30)
pc.read_temperature()

# operate as a thermostat, fixing temperature in a narrow range
# two options (both untested)
pc.start_thermostat() # works on the computer
pc.start_thermostat_MCU() # works on the microcontroller directly

time.sleep(180)
pc.stop_thermostat()

"""


import MCU_interface
import threading
import time
import queue



class PeltierController():
    def __init__(self, target_temperature: float, margin: float = 0.5, measurement_subscription: queue.Queue | None = None , sensorInterface: str = '', **MCU_kwargs):
        if measurement_subscription:
            self.temperature_readouts = measurement_subscription
        else:
            self.acquire_temperature_sensor(sensorInterface, **MCU_kwargs) #
        self.target_temperature = target_temperature
        self.margin = margin
        self.status = 0 # keeps track of whether we're heating (+1), cooling(-1) or inactive (0)
        # self.MCUlink = MCU_interface.get_MCU('XIAO_RP2040')
        self.MCUlink = MCU_interface.get_MCU(**MCU_kwargs)
        self._thermostatRunning = threading.Event()
        self._interval = 4.

    def acquire_temperature_sensor(self, sensorInterface, **MCU_kwargs):
        """acquires an interface to a temperature sensor.
        Takes a string that helps determining what kind of sensor to use. Tries to detect one if not hint provided. 
        Sets the self.temperature_readouts variable with the new interface"""
        self.temperature_readouts = Temperature_Sensor(sensorInterface, **MCU_kwargs)
    
    def cool_down(self):
        self.status = -1
        self.MCUlink.send_only(b'beCool\n')

    def heat_up(self):
        self.status = +1
        self.MCUlink.send_only(b'goHot\n')
    
    def stop_peltier(self):
        self.status = 0
        self.MCUlink.send_only(b'standbyPeltier\n')

    def read_temperature(self):
        temp, _ = self.temperature_readouts.get()
        return temp

    def start_thermostat(self) -> None :
        self._thermostatThread = threading.Thread(target=self._monitor_thermostat)
        self.loggerThread.daemon = True # this should be fine 
        self.loggerThread.start()
        return

    def _monitor_thermostat(self):
        while self._thermostatRunning.is_set():
            current_temp = self.read_temperature()
            if current_temp < self.target_temperature - self.margin:
                self.heat_up()
            elif current_temp > self.target_temperature + self.margin:
                self.cool_down()
            time.sleep(self._interval)
        return

    def set_thermostat(self, target_temperature: float, temperature_margin: float = 0.5) -> None :
        self.target_temperature = target_temperature
        self.margin = temperature_margin
        return
    
    def start_thermostat_MCU(self) -> None :
        self.MCUlink.send_only( f'thermostat {self.target_temperature} {self.margin}\n'.encode() )
        return
    
    def stop_thermostat(self) -> None :
        self.status = 0
        self._thermostatRunning.clear()
        self.MCUlink.send_only(b'thermostat off\n')
        return



class Temperature_Sensor:
    read_command: bytes = b'getTH\n' # the command that is sent to read from sensor
    def __init__(self, sensorInterface, **MCU_kwargs):
        # self.MCUobj = MCU_interface.get_MCU(MCUtype = 'XIAO_RP2040')
        self.MCUobj = MCU_interface.get_MCU(**MCU_kwargs)
        if sensorInterface == 'aht21' or sensorInterface=='sht41':
            self._convert = self._convert_readout_to_tuple_aht21
        return
    
    def _convert_readout_to_tuple_aht21(self, readout: bytes) -> tuple[float, float] :
        readout = readout.decode().strip()
        readout = readout.split('\t')
        temp = float(readout[0].split('=')[1])
        humid = float(readout[1].split('=')[1])
        return temp, humid

    def read(self) -> bytes :
        return self.MCUobj.ask_for(self.read_command)        
    
    def get(self) -> tuple[float,float] :
        return self._convert(self.read())
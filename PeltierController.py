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
from datetime import datetime
import traceback


class PeltierController():
    status_map = {0: 'standby', 1: 'heating', -1: 'cooling', 10: 'MCU-autonomous'}
    status_map = status_map | {v:k for k,v in status_map.items()}

    def __init__(self, target_temperature: float, margin: float = 0.5, measurement_subscription: queue.Queue | None = None , sensorInterface: str = '', **MCU_kwargs):
        if measurement_subscription:
            self.temperature_readouts = measurement_subscription
        else:
            self.acquire_temperature_sensor(sensorInterface, **MCU_kwargs) #
        self.target_temperature = target_temperature
        self.margin = margin
        self.status = 0 # keeps track of whether we're heating (+1), cooling(-1) or inactive (0), or directly MCU-operated (autonomous) (10)
        # self.MCUlink = MCU_interface.get_MCU('XIAO_RP2040')
        self.MCUlink = MCU_interface.get_MCU(**MCU_kwargs)
        self._thermostatRunning = threading.Event()
        self._interval = 4.
        self._logger = None
        # self._state = 'standby' # valid terms are 'MCU', 'heating','cooling','standby'

    def enable_logging(self, logger_object):
        self._logger = logger_object

    def disable_logging(self):
        self._logger = None

    def acquire_temperature_sensor(self, sensorInterface, **MCU_kwargs):
        """acquires an interface to a temperature sensor.
        Takes a string that helps determining what kind of sensor to use. Tries to detect one if not hint provided. 
        Sets the self.temperature_readouts variable with the new interface"""
        self.temperature_readouts = Temperature_Sensor(sensorInterface, **MCU_kwargs)
    
    def cool_down(self):
        self.status = self.status_map['cooling']
        self.MCUlink.send_only(b'beCool\n')
        if self._logger:
            self._logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=cooling')

    def heat_up(self):
        self.status = self.status_map['heating']
        self.MCUlink.send_only(b'goHot\n')
        if self._logger:
            self._logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=heating')
    
    def stop_peltier(self):
        self.status = self.status_map['standby']
        self.MCUlink.send_only(b'standbyPeltier\n')
        if self._logger:
            self._logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=idle')

    def read_temperature(self):
        temp, _ = self.temperature_readouts.get()
        return temp

    def start_thermostat(self) -> None :
        self._thermostatThread = threading.Thread(target=self._monitor_thermostat)
        self._thermostatThread.daemon = True # this should be fine 
        self._thermostatRunning.set()
        if self._logger:
            self._logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=thermostat-ON-{self.target_temperature}+-{self.margin}')
        self._thermostatThread.start()
        return

    def _monitor_thermostat(self):
        while self._thermostatRunning.is_set():
            try:
                current_temp = self.read_temperature()
                if current_temp < self.target_temperature - self.margin:
                    if self.status != self.status_map['heating']: #not heating yet
                        self.heat_up()
                elif current_temp > self.target_temperature + self.margin:
                    if self.status != self.status_map['cooling']: #not cooling yet
                        self.cool_down()
                # in a narrower range, turn it off
                elif (current_temp > self.target_temperature - self.margin/2) and (current_temp > self.target_temperature + self.margin/2):
                    if self.status != self.status_map['standby']:
                        self.stop_peltier()
            except Exception as e:
                print(f"Error in temperature logging thread: {e}")
                print(traceback.format_exc())
                if self._logger:
                    self._logger.error(f"Error in temperature logging thread: {e}")
            finally:
                time.sleep(self._interval)
        self.stop_peltier()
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
        self.MCUlink.send_only(b'thermostat OFF\n')
        if self._logger:
            self._logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=thermostat-OFF')
        return



class Temperature_Sensor:
    read_command: bytes = b'getTH\n' # the command that is sent to read from sensor
    def __init__(self, sensorInterface, **MCU_kwargs):
        # self.MCUobj = MCU_interface.get_MCU(MCUtype = 'XIAO_RP2040')
        self.MCUobj = MCU_interface.get_MCU(**MCU_kwargs)
        if sensorInterface == 'aht21' or sensorInterface=='sht41':
            self._convert = self._convert_readout_to_tuple_aht21
        else:
            self._convert = lambda readout: readout.decode()
        return
    
    def _convert_readout_to_tuple_aht21(self, readout: bytes) -> tuple[float, float] :
        readout = readout.decode().strip()
        readout = readout.split('\t')
        temp = float(readout[0].split('=')[1])
        humid = float(readout[1].split('=')[1])
        return temp, humid

    def read(self) -> bytes :
        return self.MCUobj.ask_for(self.read_command)        
    
    def get(self)-> tuple[float,float] :
        return self._convert(self.read())

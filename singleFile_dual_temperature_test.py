import time
# import os
from datetime import datetime
import logging
import os
import threading



# @dataclass(frozen=True)
class StimulationParams(dict): #instead of dataclass
    nRepeats: int
    intensities: list[float]
    pulseDuration: float
    pauseDuration: float
    orderingFunction: callable #function that arranges the intensities, called in each repeat
    backgroundIRintensity: int = 20
    # def __getitem__ (self, name):
    #     return getattr(self,name)
    def __getattr__(self,name):
        return self[name]
    def __setattr__(self, name, value):
        self[name] = value
    def __repr__(self):
        return ' '.join([f'{key}={value}' for key,value in self.items()])
    def estimate_duration(self):
        try:
            maxFactor = max(( len(var) for var in 
                            (self.intensities, self.pulseDuration, self.pauseDuration) 
                            if isinstance(var,(list,tuple)) ))
            pulseDur = sum(self.pulseDuration)/len(self.pulseDuration) if isinstance(self.pulseDuration, (list,tuple)) else self.pulseDuration
            pauseDur = sum(self.pauseDuration)/len(self.pauseDuration) if isinstance(self.pauseDuration, (list,tuple)) else self.pauseDuration
            # print (self.nRepeats, maxFactor, pulseDur, pauseDur)
            return self.nRepeats * maxFactor * (pulseDur+pauseDur)
        except KeyError:
            return 0.


class Inverter:
    def __init__(self, N):
        # self.N = N
        self._i = 0
        self._l = list(range(N))
    def __call__(self):
        self._i += 1
        if self._i % 2 == 1:
            return self._l
        else:
            return self._l[::-1]


class Shuffler:
    def __init__(self, size): #slighlty messy, could use randint
        self._l = list(range(size))
    def __call__(self):
        # while True:
        shuffle(self._l)
        return  self._l


class ExperimentController():
    def __init__(self, params, abort_flag: threading.Event = None , progress_queue: queue.Queue = None):
        if isinstance(params, dict):
            self.experParams = StimulationParams(params)
        else:
            self.experParams = params
        if not all([k in self.experParams for k in 
                    ['nRepeats', 'intensities', 'pulseDuration','pauseDuration'] ]):
            raise KeyError('some mandatory fields are empty')
        
        if (not 'orderingFunction' in self.experParams) or (self.experParams['orderingFunction'] is None): #a callable for shuffling or otherwise sorting
            size = max([ len(var) for var in self.experParams.values() 
                            if isinstance(var, Iterable)], 
                        default=1)
            def deco(size):
                def inner():
                    return list(range(size))
                return inner
            # self.experParams['orderingFunction'] = lambda : list(range(size)) # default to callable that returns the identity
            self.experParams['orderingFunction'] = deco(size) # default to callable that returns the identity
        
        self._construct_run_variables()

        self.ac = ArenaCommander()

        if progress_queue: # a sign that we're using the GUI
            self.progress_queue = progress_queue
            self.abort_flag = abort_flag
            print("initiated with threading and queue")
        else:
            self._send_update = lambda *args: None # dummy function
            self.abort_flag = threading.Event() # just make one that's never used


    def estimate_duration(self):
        """derive a function that extends the StimulationParams class, 
        because this class has more information about the actual experiment and its logic"""
        return self.experParams.estimate_duration * 2 + 60 # every stim runs twice (0101,1010) plus extra waiting

    def _construct_run_variables(self):
        """out of the given parameters, make some iterables to be used in run function"""
        # make iterables out of all the parameters to handle them uniformly in run
        ## need to know how long iterables should be when making them from e.g. int
        maxArgLen = max([ len(var) for var in self.experParams.values() 
                            if isinstance(var, Iterable)], 
                        default=1) # find out what is the longest list (or iterable) in the params
        self.iterLen = maxArgLen
        self._pulseDur = self._convert2iter(self.experParams['pulseDuration'], maxArgLen)
        self._pauseDur = self._convert2iter(self.experParams['pauseDuration'], maxArgLen)
        self._pauseDur = self._convert2iter(self.experParams['pauseDuration'], maxArgLen)
        self._intensities = self._convert2iter(self.experParams['intensities'], maxArgLen)
        self._orderFunc = self.experParams['orderingFunction']
    
    def _convert2iter(self, val, iterLen):
        if isinstance(val,Number): #convert these into 
            return (val for i in range(iterLen)) # generator expression
        # elif isinstance(val, Iterable):
        #     # need to prolong the sequence by doubling (probaly not very relevant use case)
        #     if len(val) < iterLen: 
        #         return 
        # omitted because it is 
        # (a) not very relevant for experiment and 
        # (b) could hide mistakes that should raise errors
        else:
            return val

    def _log_beginning(self):
        paramStr = str(self.experParams) #custom string representation of dict        
        # paramStr = paramStr.split('(')[1] # throw out name of class
        # paramStr = paramStr[:-1].replace(',','') #remove trailing )
        logging.info('FullParams\t'+paramStr)
        # logging.info(f'{nRepeats=}')
        # logging.info(f'{pulseDuration=}')
        # logging.info(f'{pauseDuration=}')
        # logging.info(f'{intensities=}')
    
    def _send_update(self, msg_type: str, value: any):
        """Helper to put a structured message on the queue."""
        self.progress_queue.put({'type': msg_type, 'value': value})

    def run(self):
        ac = self.ac
        try:

            with self.ac as ac: #__enter__ returns self
                ac.reset()
                ac.ir(self.experParams.backgroundIRintensity)
                ac.red_all(0)
                # ac.on()
                # use on() and off() in loop instead of setting 0 intensity 
                # --> makes signal LED turn on/off as it should
                self._log_beginning()
                #make sure these are indexable sequences, because of re-shuffling
                intensities_ori = list(self._intensities)
                pulseDur_ori = list(self._pulseDur)
                pauseDur_ori = list(self._pauseDur)
                self._send_update('status', 'running')
                time.sleep(60.)
                if self.abort_flag.is_set():   raise AbortedExperiment_Exception
                for rep in range(self.experParams['nRepeats']):
                    self._send_update('repeat', str(rep+1))
                    sorting = self._orderFunc() # this needs work
                    # intensities = intensities_ori.copy()
                    # pulseDur = pulseDur_ori.copy()
                    # pauseDur = pauseDur_ori.copy()
                    # intensities = [intensities[ix] for ix in sorting] #so does this
                    # pulseDur = [pulseDur[ix] for ix in sorting] #and here
                    # pauseDur = [pauseDur[ix] for ix in sorting] # and here
                    intensities = [intensities_ori[ix] for ix in sorting] #so does this
                    pulseDur = [pulseDur_ori[ix] for ix in sorting] #and here
                    pauseDur = [pauseDur_ori[ix] for ix in sorting] # and here
                    
                    logging.info(f'repeatParams\trepeat={rep} intensities')
                    # for i in range(self.iterLen):
                    for intens, pulse, pause in zip(intensities, pulseDur, pauseDur):
                        self._send_update('intensity', str(intens))
                        self._send_update('pulse', str(pulse))
                        self._send_update('pause', str(pause))
                        time.sleep(pause)
                        if self.abort_flag.is_set():   raise AbortedExperiment_Exception

                        # print(f'timestamp\t{datetime.now().strftime('%H:%M:%S.%f')}\tintensity={intens}')
                        print(f"{datetime.now().strftime('%H:%M:%S.%f')} intensity={intens} pattern=1010")
                        logging.info(f"lightCmd\ttime={datetime.now().strftime('%H:%M:%S.%f')} intensity={intens} pattern=1010")
                        self._send_update('light', 'ON at 1010')
                        ac.red_target(intens, '1010')
                        ac.on()
                        time.sleep(pulse)
                        if self.abort_flag.is_set():   raise AbortedExperiment_Exception
                        ac.off()
                        ac.red_all(0)
                        # logging.info(f'{datetime.now()}\tintensity=0')
                        logging.info(f"lightCmd\ttime={datetime.now().strftime('%H:%M:%S.%f')} intensity=0, pattern=1010")
                        self._send_update('light', 'light OFF')

                        if self.abort_flag.is_set():   raise AbortedExperiment_Exception
                        time.sleep(pause)
                        if self.abort_flag.is_set():   raise AbortedExperiment_Exception
                        # print(f'{datetime.now()}\tintensity={intens}')
                        print(f"{datetime.now().strftime('%H:%M:%S.%f')} intensity={intens} pattern=0101")
                        logging.info(f"lightCmd\ttime={datetime.now().strftime('%H:%M:%S.%f')} intensity={intens} pattern=0101")
                        self._send_update('light', 'ON at 0101')
                        ac.red_target(intens, '0101')
                        ac.on()
                        if self.abort_flag.is_set():   raise AbortedExperiment_Exception
                        time.sleep(pulse)
                        ac.off()
                        ac.red_all(0)
                        if self.abort_flag.is_set():   raise AbortedExperiment_Exception
                        logging.info(f"lightCmd\ttime={datetime.now().strftime('%H:%M:%S.%f')} intensity=0 pattern=0101")
                        self._send_update('light', 'light OFF')
            
        except AbortedExperiment_Exception: # this is just to get out of inner loop
            logging.info("status\taborted by user")
            self._send_update('status', 'aborted') # signal to GUI controller in case
        except Exception as e: # report everythin else
            logging.info(f"status\taborted by error <{str(e)}>")
            self._send_update('status', 'aborted') 
        else:
            self._send_update('status', 'finished')

        # ac.ir(0)
        # ac.off()
        # ac.close() # obsolete because context manager


class AbortedExperiment_Exception(Exception):
    pass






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
    





logging.basicConfig(filename='/home/linlab/Documents/quadrantArena/test_temperature_inside-and-outside-chamber__withPeltier-thermostat-13V_withLights_withAirflow_withChamberLid_closedEnclosure_05-01-2025.log', 
                    level=logging.INFO)


# setup experiment parameters
intensities_log2 = list(range(0,7,1))
intensities = [2**it for it in intensities_log2]
intensities.append(100)
# intensities = [4, 16,100]

experParams = StimulationParams(
    nRepeats=8,
    intensities=intensities,
    pulseDuration=30,
    pauseDuration=30,
    # orderingFunction = Shuffler(len(intensities)),
    orderingFunction = Inverter(len(intensities)) ,
                    )
# experParams = StimulationParams(
#     nRepeats=1,
#     intensities=[1,5],
#     pulseDuration=3,
#     pauseDuration=6,
#     # orderingFunction = Shuffler(len(intensities)),
#     orderingFunction = Inverter(2) ,
#                     )

dualSensors = {'AHT21': Temperature_Sensor('aht21', MCU_type='XIAO_RP2040') , # ouside of chamber, enclosure temperature
               'SHT41': Temperature_Sensor('sht41', MCU_type='XIAO_RP2040')   # inside chamber, exposed to airflow
               }
# modify commands to use both sensors at the same time
dualSensors['AHT21'].read_command = b'getTH 0\n'
dualSensors['AHT21'].read_command = b'getTH 1\n'

# sensor_aht21 =  Temperature_Sensor('aht21', MCU_type='XIAO_RP2040')# ouside of chamber, enclosure temperature
# sensor_sht41 = Temperature_Sensor(MCU_type='XIAO_RP2040') # inside chamber, exposed to airflow


def logTempHumid(sensor_outside: Temperature_Sensor, sensor_inside: Temperature_Sensor, interval: float, isStopped: threading.Event) -> None :
    while not isStopped.is_set():
        try:
            temp, humid = sensor_outside.get()
            # print(temp,humid)
            logging.info(f"environment\ttime={datetime.now().strftime('%H:%M:%S')} temperature={temp} humidity={humid} where=enclosure") #temperature in degC, humidity in %
            temp, humid = sensor_inside.get()
            logging.info(f"environment\ttime={datetime.now().strftime('%H:%M:%S')} temperature={temp} humidity={humid} where=chamber") #temperature in degC, humidity in %
            time.sleep(interval)
        except:
            pass
    print('stopped logging')
    logging.info('stopped logging')


stopMeasuring = threading.Event()
stopMeasuring.clear()

loggerThread = threading.Thread(target=logTempHumid, args=[dualSensors['AHT21'], dualSensors['SHT41'], 4., stopMeasuring])
# loggerThread.daemon = True

loggerThread.start()


# powered at 13V
peco = PeltierController(25, margin=0.25, sensorInterface='aht21', MCU_type='XIAO_RP2040')
peltier_logger = logging.getLogger()
peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=acquired')

# peco.heat_up()
# peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=heating')
# time.sleep(30*60) #sleep 30 minutes
# peco.stop_peltier()
# peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=idle')
# time.sleep(30*60) #sleep 30 minutes
# peco.cool_down()
# peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=cooling')
# time.sleep(30*60) #sleep 30 minutes
# peco.stop_peltier()
# peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=idle')

peco.start_thermostat_MCU()
peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=thermostat-ON-{peco.target_temperature}+-{peco.margin}')

time.sleep(60*40)

expC = ExperimentController(experParams)
expC.run()

time.sleep(60*20)
print("stoppping the measuring")
stopMeasuring.set()

peco.stop_thermostat()
peco.stop_peltier()
loggerThread.join()


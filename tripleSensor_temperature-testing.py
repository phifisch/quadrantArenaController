import time
# import os
from datetime import datetime
import logging
from ExperimentController import StimulationParams, ExperimentController, Inverter, Shuffler
from PeltierController import Temperature_Sensor, PeltierController
import MCU_interface
from math import exp,sqrt
import os
import threading
import traceback
from datetime import datetime
from serial.serialutil import SerialException


# logging.basicConfig(filename=f'/home/linlab/Documents/quadrantArena/test_temperature_outside-chamber-inside-spiralHeater__simpleHeater_no-thermostat_withoutLights_withChamberLid_closedEnclosure_{datetime.today().strftime("%Y-%m-%d")}.log', 
# logging.basicConfig(filename=f'/home/linlab/Documents/quadrantArena/test_temperature_outside-chamber-inside-spiralHeater__simpleHeater_no-thermostat_withoutLights_withChamberLid_openEnclosure_{datetime.today().strftime("%Y-%m-%d")}.log', 
#logging.basicConfig(filename=f'/home/linlab/Documents/quadrantArena/test_temperature_outside-chamber-inside-chamber-inside-spiralHeater_airflow-midHigh__simpleHeater_no-thermostat_withoutLights_withChamberLid_openEnclosure_{datetime.today().strftime("%Y-%m-%d")}.log', 
logging.basicConfig(filename=f'/home/linlab/Documents/quadrantArena/test_temperature_outside-chamber-inside-chamber-inside-spiralHeater_airflow-midHigh__simpleHeater_WITH-thermostat-27deg_withoutLights_withChamberLid_closedEnclosure_{datetime.today().strftime("%Y-%m-%d")}.log',
# logging.basicConfig(filename=f'/home/linlab/Documents/quadrantArena/test_temperature_outside-chamber-inside-chamber-inside-spiralHeater_airflow-midHigh__simpleHeater_WITH-thermostat-25deg_withoutLights_withChamberLid_closedEnclosure_{datetime.today().strftime("%Y-%m-%d")}.log',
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
               'SHT41': Temperature_Sensor('sht41', MCU_type='XIAO_RP2040')  , # inside chamber, exposed to airflow
               'exchanger': Temperature_Sensor('aht21', MCU_type='ARDUINO_MEGA')
               }

# modify commands to use both sensors at the same time
dualSensors['AHT21'].read_command = b'getTH 0\n'
dualSensors['SHT41'].read_command = b'getTH 1\n'

# sensor_aht21 =  Temperature_Sensor('aht21', MCU_type='XIAO_RP2040')# ouside of chamber, enclosure temperature
# sensor_sht41 = Temperature_Sensor(MCU_type='XIAO_RP2040') # inside chamber, exposed to airflow



class AirflowMeter:
    read_command = b'getFlow\n'
    adc_bit_depth = 10
    def __init__(self, MCUobj: MCU_interface.Generic_MCU, conversion_func_volt_flow: [callable,None] = None):
        self.MCUobj = MCUobj
        self.MCUobj._wait_interval = 0.025
        if conversion_func_volt_flow:
            self.conversion_func_volt_flow = conversion_func_volt_flow
        else:
            conversion_func_volt_flow = lambda x: -1

    def read(self) -> bytes :
        try:
            return self.MCUobj.ask_for(self.read_command)
        except SerialException:
            # often this happens, where the MCU writes the answer too late or gets distracted by another write?
            if self.MCUobj._leftover_bits: # this is the stuff that MCU writes without being properly read
                return self.MCUobj._leftover_bits

    def get(self) -> tuple[float,float] :
        ADCread = self.read()
        ADCread = ADCread.decode().strip()
        ADCread = float(ADCread.split('=')[1])
        ADCread = ADCread / 2**self.adc_bit_depth * 5.
        flowread = self.conversion_func_volt_flow(ADCread)
        return ADCread, flowread
    
# conv_func = lambda x: (11.75-sqrt(168.0625-30*x)) / 15. # voltage to airflow, as inferred by gemini on 11/03/2026
conv_func = lambda x: 0.142 * exp(0.318*x) - 0.195 # voltage to airflow, as inferred by gemini on 11/03/2026
airflowMeter = AirflowMeter(MCU_interface.get_MCU('ARDUINO_MEGA'), conv_func)



def logTempHumid(sensor_outside: [Temperature_Sensor, None] = None,
                                sensor_inside: [Temperature_Sensor, None] = None,
                                sensor_heatExchanger: [Temperature_Sensor, None] = None, 
                                *_,
                                interval: float, isStopped: threading.Event) -> None :
    while not isStopped.is_set():
        try:
            if sensor_outside:
                temp, humid = sensor_outside.get()
                # print(temp,humid)
                logging.info(f"environment\ttime={datetime.now().strftime('%H:%M:%S')} temperature={temp} humidity={humid} where=enclosure") #temperature in degC, humidity in %
            if sensor_inside:
                temp, humid = sensor_inside.get()
                logging.info(f"environment\ttime={datetime.now().strftime('%H:%M:%S')} temperature={temp} humidity={humid} where=chamber") #temperature in degC, humidity in %
            if sensor_heatExchanger:
                temp, humid = sensor_heatExchanger.get()
                logging.info(f"environment\ttime={datetime.now().strftime('%H:%M:%S')} temperature={temp} humidity={humid} where=exchanger-buffer") #temperature in degC, humidity in %
        except Exception as e:
            print(f"Error in temperature logging thread: {e}")
            logging.error(f"Error in temperature logging thread: {e}")
            print(traceback.format_exc())
        finally:
            time.sleep(interval)
    print('stopped logging')
    logging.info('\tstopped logging')
    

def log_airflow(sensor, stopLogging, interval):
    while not stopLogging.is_set():
        try:
            volt, flow = sensor.get()
            logging.info(f"airflow\tvoltage={volt} flow={flow}")
        except Exception as e:
            print(f"Error in airflow logging thread: {e}")
            logging.error(f"Error in airflow logging thread: {e}")
            print(traceback.format_exc())
        finally:
            time.sleep(interval)
    print('stopped airflow logging')



stopMeasuring = threading.Event()
stopMeasuring.clear()

# loggerThread = threading.Thread(target=logTempHumid, args=[dualSensors['AHT21'], dualSensors['SHT41'], None], 
#                                 kwargs={"interval": 4., "isStopped": stopMeasuring} )
# loggerThread = threading.Thread(target=logTempHumid, args=[dualSensors['AHT21'], None, dualSensors['exchanger']], 
loggerThread = threading.Thread(target=logTempHumid, args=[dualSensors['AHT21'], dualSensors['SHT41'], dualSensors['exchanger']], 
                                kwargs={"interval": 4., "isStopped": stopMeasuring} )
# loggerThread.daemon = True
loggerThread.start()


time.sleep(0.8) #make some interval to avoid collisions with temp logging
airflowLoggerThread = threading.Thread(target=log_airflow, args=[airflowMeter, stopMeasuring, 4.] )
airflowLoggerThread.start()

# powered at 13V
peco = PeltierController(27., margin=0.25, sensorInterface='aht21', MCU_type='XIAO_RP2040')
peco.temperature_readouts = dualSensors['exchanger'] # replace the sensor in enclosure (hooked up to Xiao RP2040 like the heater), byt the heat-exchange-buffer sensor
peltier_logger = logging.getLogger()
peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=acquired')
peco.enable_logging(peltier_logger)

#time.sleep(5*60)
#peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=idle')

time.sleep(5*60)
#peco.start_thermostat_MCU()
peco.start_thermostat()
#peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=thermostat-ON-{peco.target_temperature}+-{peco.margin}')
time.sleep(60*60)
peco.stop_thermostat()
#peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=thermostat-OFF')
time.sleep(20*60)
peco.stop_peltier()
peco.disable_logging()
time.sleep(1*60)
"""
peco.heat_up()
peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=heating')
time.sleep(30*60) #sleep 30 minutes
peco.stop_peltier()
peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=idle')
time.sleep(30*60) #sleep X minutes
"""
# peco.cool_down()
# peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=cooling')
# time.sleep(15*60) #sleep 15 minutes
# peco.stop_peltier()
# peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=idle')

# time.sleep(5*60)


# peco.start_thermostat_MCU()
# peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=thermostat-ON-{peco.target_temperature}+-{peco.margin}')

# time.sleep(60*40)

# expC = ExperimentController(experParams)baudrate=baud,
# expC.run()
# time.sleep(5*60)

# time.sleep(60*20)
# print("stoppping the measuring")
stopMeasuring.set()
# time.sleep(2*60)
loggerThread.join()

# peco.stop_thermostat()
# peco.stop_peltier()
# loggerThread.join()


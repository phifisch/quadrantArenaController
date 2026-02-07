import time
# import os
from datetime import datetime
import logging
from ExperimentController import StimulationParams, ExperimentController, Inverter, Shuffler
from PeltierController import Temperature_Sensor
import os
import threading


logging.basicConfig('/home/linlab/Documents/quadrantArena/test_temperature_inside-and-outside-chamber__withoutPeltier_withLights_withAirflow.log', level=logging.INFO)


# setup experiment parameters
intensities_log2 = list(range(0,7,1))
intensities = [2**it for it in intensities_log2]
intensities.append(100)
# intensities = [4, 16,100]

experParams = StimulationParams(
    nRepeats=6,
    intensities=intensities,
    pulseDuration=30,
    pauseDuration=30,
    # orderingFunction = Shuffler(len(intensities)),
    orderingFunction = Inverter(len(intensities)) ,
                    )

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
        temp, humid = sensor_outside.get()
        logging.info(f"environment\ttime={datetime.now().strftime('%H:%M:%S')} temperature={temp} humidity={humid} where=enclosure") #temperature in degC, humidity in %
        temp, humid = sensor_inside.get()
        logging.info(f"environment\ttime={datetime.now().strftime('%H:%M:%S')} temperature={temp} humidity={humid} where=chamber") #temperature in degC, humidity in %
        time.sleep(interval)
    print('stopped logging')


stopMeasuring = threading.Event()

loggerThread = threading.Thread(target=logTempHumid, args=[dualSensors['AHT21'], dualSensors['SHT41'], 4., stopMeasuring])
loggerThread.start()

expC = ExperimentController(experParams)

expC.run()

time.sleep(120)
stopMeasuring.set()



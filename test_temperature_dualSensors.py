import time
# import os
from datetime import datetime
import logging
from ExperimentController import StimulationParams, ExperimentController, Inverter, Shuffler
from PeltierController import Temperature_Sensor, PeltierController
import os
import threading
import traceback


logging.basicConfig(filename='/home/linlab/Documents/quadrantArena/test_temperature_inside-and-outside-chamber__dualHeater_thermostat-25deg_withoutLights_withoutAirflow_withChamberLid_closedEnclosure_05-02-2026.log', 
# logging.basicConfig(filename='/home/linlab/Documents/quadrantArena/geminiFix-2_test_temperature_inside-and-outside-chamber__withPeltier-thermostat-13V_withLights_withAirflow_withChamberLid_closedEnclosure.log', 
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
dualSensors['SHT41'].read_command = b'getTH 1\n'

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
        except Exception as e:
            print(f"Error in temperature logging thread: {e}")
            logging.error(f"Error in temperature logging thread: {e}")
            logging.error(traceback.format_exc())
        finally:
            time.sleep(interval)
    print('stopped logging')
    logging.info('\tstopped logging')


stopMeasuring = threading.Event()
stopMeasuring.clear()

loggerThread = threading.Thread(target=logTempHumid, args=[dualSensors['AHT21'], dualSensors['SHT41'], 4., stopMeasuring])
# loggerThread.daemon = True

loggerThread.start()


# powered at 13V
peco = PeltierController(25., margin=0.25, sensorInterface='aht21', MCU_type='XIAO_RP2040')
peltier_logger = logging.getLogger()
peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=acquired')

time.sleep(5*60)
peco.start_thermostat_MCU()
peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=thermostat-ON-{peco.target_temperature}+-{peco.margin}')
time.sleep(45*60)
peco.stop_thermostat()
peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=thermostat-OFF')
peco.stop_peltier()

# peco.heat_up()
# peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=heating')
# time.sleep(30*60) #sleep 30 minutes
# peco.stop_peltier()
# peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=idle')
# time.sleep(10*60) #sleep X minutes
# peco.cool_down()
# peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=cooling')
# time.sleep(15*60) #sleep 15 minutes
# peco.stop_peltier()
# peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=idle')

# time.sleep(5*60)


# peco.start_thermostat_MCU()
# peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=thermostat-ON-{peco.target_temperature}+-{peco.margin}')

# time.sleep(60*40)

# expC = ExperimentController(experParams)
# expC.run()

# time.sleep(60*20)
# print("stoppping the measuring")
stopMeasuring.set()

# peco.stop_thermostat()
# peco.stop_peltier()
# loggerThread.join()


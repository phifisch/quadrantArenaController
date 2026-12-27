import logging
import TempHumidLogger as thl
import PeltierController as pc
import time
from datetime import datetime

logging.basicConfig(filename=f'/home/linlab/Documents/quadrantArena/test_Peltier-heating-idle-cooling_withoutLights_withAirflow_withLid_{datetime.today().strftime("%Y-%m-%d")}.log', level=logging.INFO)

envLogger = thl.TempHumidLogger(MCU_type='XIAO_RP2040')
envLogger.startLogging()

# powered at 13V
peco = pc.PeltierController(25, sensorInterface='aht21', MCU_type='XIAO_RP2040')
peltier_logger = logging.getLogger()
peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=acquired')

time.sleep(10*60) #sleep 10 minutes

peco.heat_up()
peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=heating')

time.sleep(20*60) #sleep 30 minutes

peco.stop_peltier()
peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=idle')

time.sleep(20*60) #sleep 30 minutes

peco.cool_down()
peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=cooling')

time.sleep(10*60) #sleep 30 minutes

peco.stop_peltier()
peltier_logger.info(f'peltier\ttime={datetime.now().strftime("%H:%M:%S")} status=idle')

time.sleep(20*60) #sleep 30 minutes

envLogger.stopLogging()

time.sleep(120)

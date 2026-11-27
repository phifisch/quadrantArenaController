import time
# import os
from datetime import datetime
from cameraStreamer import *
import logging
from ArenaCommander import ArenaCommander
from ExperimentController import StimulationParams, ExperimentController, Inverter, Shuffler
from TempHumidLogger import TempHumidLogger
import os



# setup experiment parameters
intensities_log2 = list(range(0,7,1))
intensities = [2**it for it in intensities_log2]
intensities.append(100)
# intensities = [4, 16,100]

# def inverter(size):
#     """returns a list of numbers 0-<size>, first in order, then revrsing order every time"""
#     l = list(range(size))
#     while True:
#         yield l
#         yield l[::-1]

experParams = StimulationParams(
    nRepeats=10,
    intensities=intensities,
    pulseDuration=30,
    pauseDuration=30,
    # orderingFunction = Shuffler(len(intensities)),
    orderingFunction = Inverter(len(intensities)) ,
                    )




logging.basicConfig(filename='/home/linlab/Documents/quadrantArena/test_insideChamber_withoutPeltier_withLights_withAirflow.log', level=logging.INFO)

envLogger = TempHumidLogger(MCU_type='XIAO_RP2040')
envLogger.startLogging()

expC = ExperimentController(experParams)


expC.run()


time.sleep(2)

envLogger.stopLogging()

time.sleep(10)

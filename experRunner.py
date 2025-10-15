import time
# import os
from datetime import datetime
from cameraStreamer import *
from random import shuffle
import logging
from ArenaCommander import ArenaCommander
from ExperimentController import StimulationParams, ExperimentController
from TempHumidLogger import TempHumidLogger
import os

# recordings_dir = '/run/media/dataDrive/quadrantArena/data' # on Manjaro
recordings_dir = '/media/linlab/dataDrive/quadrantArena/data'
change_camera_recordings_dir(recordings_dir)



# setup experiment parameters
intensities_log2 = list(range(0,7,1))
intensities = [2**it for it in intensities_log2]
intensities.append(100)
# intensities = [4, 16,100]

class Shuffler:
    def __init__(self, size): #slighlty messy, could use randint
        self._l = list(range(size))
    def __call__(self):
        # while True:
        shuffle(self._l)
        return  self._l

# def inverter(size):
#     """returns a list of numbers 0-<size>, first in order, then revrsing order every time"""
#     l = list(range(size))
#     while True:
#         yield l
#         yield l[::-1]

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
        

experParams = StimulationParams(
    nRepeats=6,
    intensities=intensities,
    pulseDuration=30,
    pauseDuration=30,
    # orderingFunction = Shuffler(len(intensities)),
    orderingFunction = Inverter(len(intensities)) ,
                    )

"""
durations=[5,10,15,30,60, 120]
durations = durations[::-1]
experParams = StimulationParams(
    nRepeats=4,
    intensities=32,
    pulseDuration=durations,
    pauseDuration=30,
    # orderingFunction = lambda : next(shuffler(len(durations)) )
    orderingFunction = lambda : next(inverter(len(durations)) )
                    )
"""

# time.sleep(60*6)


vrc = VideoRecorder(exposure=1500., gamma=1.0)

logging.basicConfig(filename=os.path.splitext(vrc.out_filename)[0]+'.log', level=logging.INFO)
vrc.enable_logging()

envLogger = TempHumidLogger()
envLogger.startLogging()

expC = ExperimentController(experParams)

vrc.start_recording()

expC.run()


time.sleep(2)

envLogger.stopLogging()

vrc.stop_recording()

# runExp()

# because python needs sudo rights when using the FLIR camera, should change ownership at the end
os.chown(vrc.out_filename, 1000, 1000)
os.chown(os.path.splitext(vrc.out_filename)[0]+'.log', 1000, 1000)




"""
experParams = StimulationParams(
    nRepeats=6,
    intensities=intensities,
    pulseDuration=30,
    pauseDuration=30,
    # orderingFunction = Shuffler(len(intensities)),
    orderingFunction = Inverter(len(intensities)) ,
                    )

vrc = VideoRecorder(exposure=1500., gamma=1.0)

logger = logging.getLogger()
origFormatter = logger.handlers[0].formatter
logger.handlers[0].stream.close()
logger.removeHandler(logger.handlers[0])

file_handler = logging.FileHandler(os.path.splitext(vrc.out_filename)[0]+'.log')
file_handler.setLevel(logging.INFO)
file_handler.setFormatter(origFormatter)
logger.addHandler(file_handler)

vrc.enable_logging()
vrc.start_recording()
envLogger = TempHumidLogger()
envLogger.startLogging()
expC = ExperimentController(experParams)
expC.run()
time.sleep(2)
envLogger.stopLogging()
vrc.stop_recording()
# because python needs sudo rights when using the FLIR camera, should change ownership at the end
os.chown(vrc.out_filename, 1000, 1000)
os.chown(os.path.splitext(vrc.out_filename)[0]+'.log', 1000, 1000)

"""
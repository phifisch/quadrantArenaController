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
intensities_log2 = list(range(0,7,2))
intensities = [2**it for it in intensities_log2]
intensities.append(100)

def shuffler(size): #slighlty messy, could use randint
    l = list(range(size))
    while True:
        shuffle(l)
        yield l

def inverter(size):
    """returns a list of numbers 0-<size>, first in order, then revrsing order every time"""
    l = list(range(size))
    while True:
        yield l
        yield l[::-1]


experParams = StimulationParams(
    nRepeats=10,
    intensities=intensities,
    pulseDuration=30,
    pauseDuration=30,
    # orderingFunction = lambda : next(shuffler(len(intensities)) )
    orderingFunction = lambda : next(inverter(len(intensities)) ),
                    )

"""
durations=[5,10,15,30,60, 120]
experParams = StimulationParams(
    nRepeats=4,
    intensities=32,
    pulseDuration=durations,
    pauseDuration=30,
    # orderingFunction = lambda : next(shuffler(len(intensities)) )
    orderingFunction = lambda : next(shuffler(len(durations)) )
    # orderingFunction = lambda : next(inverter(len(intensities)) )
                    )
"""


vrc = VideoRecorder()

logging.basicConfig(filename=os.path.splitext(vrc.out_filename)[0]+'.log', level=logging.INFO)


envLogger = TempHumidLogger()
envLogger.startLogging()


vrc.start_recording()
vrc.enable_logging()


expC = ExperimentController(experParams)
expC.run()
time.sleep(2)

envLogger.stopLogging()

vrc.stop_recording()

# runExp()



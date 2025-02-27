import time
# import os
from datetime import datetime
from cameraStreamer import *
from random import shuffle
import logging
from ArenaCommander import ArenaCommander
from ExperimentController import StimulationParams, ExperimentController
from TempHumidLogger import TempHumidLogger

recordings_dir = '/run/media/dataDrive/quadrantArena/data'
change_camera_recordings_dir(recordings_dir)



# setup experiment parameters
intensities_log2 = list(range(0,7))
intensities = [2**it for it in intensities_log2]
intensities.append(100)

def shuffler(size): #slighlty messy, could use randint
    l = list(range(size))
    while True:
        shuffle(l)
        yield l
experParams = StimulationParams(
    nRepeats=10,
    intensities=intensities,
    pulseDuration=30,
    pauseDuration=30,
    orderingFunction = lambda : next(shuffler(len(intensities)) )
                    )




vrc = VideoRecorder()

logging.basicConfig(filename=os.path.splitext(vrc.out_filename)[0]+'.log', level=logging.INFO)


envLogger = TempHumidLogger()
envLogger.startLogging()


vrc.start_recording()
vrc.enable_logging()


expC = ExperimentController(experParams)
expC.run()
time.sleep(2)

vrc.stop_recording()

# runExp()



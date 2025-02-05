import time
# import os
from datetime import datetime
from cameraStreamer import *
from random import shuffle
import logging
from ArenaCommander import ArenaCommander
from ExperimentController import StimulationParams, ExperimentController

# setup experiment parameters
intensities_log2 = list(range(0,7))
intensities = [2**it for it in intensities_log2]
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

logging.basicConfig(filename=vrc.out_filename+'.log', level=logging.INFO)

vrc.start_recording()
vrc.enable_logging()

time.sleep(2)

vrc.stop_recording()

runExp()



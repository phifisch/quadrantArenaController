# run a dumb experiment chain
# -> actually significantly smarter now with threading
from experiment1 import ArenaCommander
import time
import serial
import os
from datetime import datetime
import threading
from cameraStreamer import *
from random import shuffle
import logging

# recordings_dir = '/home/linlab/Documents/quadrantArena/data'


def diagonal_experiment(nRepeats, pulseDuration, pauseDuration, intensities):
    fullPulseDuration = pulseDuration + pauseDuration

    # setup experiment on Teensy
    # ac = ArenaCommander()
    try:
        ac = ArenaCommander('/dev/ttyACM0')
        ac.open()
    except FileNotFoundError as e:
        print(str(e))
        print('trying  port ttyACM1...')
        try:
            ac = ArenaCommander('/dev/ttyACM1')
            ac.open()
        except FileNotFoundError as e:
            raise e
    try:

        ac.reset()
        ac.ir(40)
        # ac.write(b'reset\r')
        ac.on()
        time.sleep(3)
        for rep in range(nRepeats):
            for intens in intensities:
                print(f'{datetime.now()}\tintensity={intens}')
                time.sleep(pauseDuration)
                ac.ir(60) #dumb way to keep track of stimulus pending a proper sigal LED
                ac.red_target(intens, '1010')
                time.sleep(pulseDuration)
                ac.red_all(0)
                ac.ir(40) #dumb way to keep track of stimulus pending a proper sigal LED
                time.sleep(pauseDuration)
                ac.ir(60) #dumb way to keep track of stimulus pending a proper sigal LED
                ac.red_target(intens, '0101')
                time.sleep(pulseDuration)
                ac.red_all(0)
                ac.ir(40) #dumb way to keep track of stimulus pending a proper sigal LED
    finally:
        ac.off()
        ac.ir(0)
        ac.close()

# def experiment_decorator(expFun, args):
    # expFun = lambda

# test experiment
# diagonal_experiment(2,1,3)

# intensities
def runExp():
    intensities_log2 = list(range(0,7))
    intensities = [2**it for it in intensities_log2]
    shuffle(intensities)
    with open(os.path.join(recordings_dir, datetime.now().strftime("%Y%m%d_%H%M%S")+'__intensities.txt'), 'w') as intensFile:
        intensFile.write('\t'.join([str(i) for i in intensities]))
    nRepeats = 10
    time.sleep(10)
    diagonal_experiment(nRepeats, 30,30,intensities)



## first way to run the experiment
"""
# initiate camera and record 
# cap = initCamera()
experThread = threading.Timer(5, target=runExp)
# experThread.daemon = True #actually no, not when the experiment is run in child thread
experThread.start()
# daemon would be useful to run as the recording thread
start_recording(cap)
"""

vrc = VideoRecorder()
vrc.start_recording()

time.sleep(2)

vrc.stop_recording()

runExp()



# run a dumb experiment chain
# -> actually significantly smarter now with threading
from ArenaCommander import ArenaCommander
import time
import serial
import os
from datetime import datetime
import threading
from cameraStreamer import *
from random import shuffle
import logging
from TempHumidLogger import TempHumidLogger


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

def test_exp_with_logging(comm):
    nRepeats = 3
    intensities = [0.8, 1.5]
    comm.reset()
    comm.on()
    comm.ir(50)
    for rep in range(nRepeats):
        shuffle(intensities)
        for intens in intensities:
            time.sleep(4)
            t = datetime.now()
            logging.info(f'{t} - intensity={intens}')
            comm.red_target(intens, '1010')
            time.sleep(1)
            comm.red_all(0)
            logging.info(f'{datetime.now()} - intensity=off')
            time.sleep(4)
            logging.info(f'{datetime.now()} - intensity={intens}')
            comm.red_target(intens, '0101')
            time.sleep(1)
            logging.info(f'{datetime.now()} - intensity=off')
    comm.off()
    return

def run(exp_fun: callable):
    """try:
        ac = ArenaCommander('/dev/ttyACM0')
        ac.open()
        # ac.close()
    except FileNotFoundError as e:
        print(str(e))
        print('trying  port ttyACM1...')
        try:
            ac = ArenaCommander('/dev/ttyACM1')
            ac.open()
            # ac.close()
        except FileNotFoundError as e:
            raise e"""
    ac = ArenaCommander()
    ac.open()
    exp_fun(ac)
    ac.close()
    return



def diagonal_experiment_with_logging(ac, nRepeats, pulseDuration, pauseDuration, intensities):
    fullPulseDuration = pulseDuration + pauseDuration
    logging.info(f'{nRepeats=}')
    logging.info(f'{pulseDuration=}')
    logging.info(f'{pauseDuration=}')
    logging.info(f'{intensities=}')
    ac.reset()
    # ac.write(b'reset\r')
    ac.on()
    ac.ir(70)
    time.sleep(pauseDuration)
    for rep in range(nRepeats):
        # shuffle(intensities)
        shuffle(intensities)
        logging.info(f'repeat={rep}\tintensities={intensities}')
        for intens in intensities:


            time.sleep(pauseDuration)
            print(f'{datetime.now()}\tintensity={intens}')
            logging.info(f'{datetime.now()}\tintensity={intens}')
            ac.red_target(intens, '1010')
            time.sleep(pulseDuration)
            ac.red_all(0)
            logging.info(f'{datetime.now()}\tintensity=off')

            time.sleep(pauseDuration)
            print(f'{datetime.now()}\tintensity={intens}')
            logging.info(f'{datetime.now()}\tintensity={intens}')
            ac.red_target(intens, '0101')
            time.sleep(pulseDuration)
            ac.red_all(0)
            logging.info(f'{datetime.now()}\tintensity=off')

        # intensities = intensities[::-1]
    
    ac.ir(0)
    ac.off()
    ac.close()



# recordings_dir = '/home/linlab/Documents/quadrantArena/data'
recordings_dir = '/run/media/dataDrive/quadrantArena/data'

change_camera_recordings_dir(recordings_dir)

vrc = VideoRecorder()

logging.basicConfig(filename=os.path.join(recordings_dir, os.path.splitext(vrc.out_filename)[0]+'.log'),
        level=logging.INFO)
vrc.enable_logging()

vrc.start_recording()

# runExp()

# run(test_exp_with_logging)

envLogger = TempHumidLogger()
envLogger.startLogging()

intensities_log2 = list(range(0,7,2))
intensities = [2**it for it in intensities_log2]
intensities.append(100)
nRepeats = 10
pulseDuration = 30
pauseDuration = 30

run(lambda comm: diagonal_experiment_with_logging(comm, nRepeats, 
                            pulseDuration, pauseDuration, intensities))


time.sleep(5)

vrc.stop_recording()


# Prepares, coordinates and runs experiments

from experiment1 import Experiment_csChrimson_Shuffled_Intensities
from cameraStreamer import *
import time
import threading
from serial import SerialException

# setup experiment on Teensy
try:
    exp = Experiment_csChrimson_Shuffled_Intensities([0,2],1, port='/dev/ttyACM0')
except SerialException as e:
    print(str(e))
    print('trying  port ttyACM1...')
try:
    exp = Experiment_csChrimson_Shuffled_Intensities([0,2],1, port='/dev/ttyACM1')
except SerialException as e:
    raise e

exp.setup_experiment()

totalDuration = exp.get_total_duration()

# initiate camera and record 
cap = initCamera()
# start_recording(cap)
recThread = threading.Thread(target=start_recording, args=(cap,))

# run
recThread.start()
time.sleep(5)
exp.run_programmed()
time.sleep(totalDuration)
time.sleep(5)


# end orderly
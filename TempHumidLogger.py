import logging
import threading
from datetime import datetime
import time
import queue # only imported for type hint
import MCU_interface
import traceback



class TempHumidLogger():
    # make this behave as a singleton
    
    def __init__(self, logging_interval: float = 5., messaging_queue: queue.Queue|None = None, **MCU_kwargs):
        """MCU_kwargs can be address and MCU_type"""
        self.interval = logging_interval
        self.MCUlink = MCU_interface.get_MCU(**MCU_kwargs)
        self.logger = logging.getLogger()
        self.logger.setLevel(logging.INFO)
        self.isStopped = threading.Event()
        self.messaging_queue = messaging_queue


    def startLogging(self):
        self.loggerThread = threading.Thread(target=self.logTempHumid)
        self.isStopped.clear()
        self.loggerThread.daemon = True # this should be fine 
        self.loggerThread.start()
        
    def logTempHumid(self):
        while not self.isStopped.is_set():
        # while not self.isStopped.wait(5): # update every 5s, instead of time.sleep
            #get latest status only, timestamping won't be
            self.serob.write(b'getTH\n') # this is the new command as of 21/02/2025 to trigger output
            # time.sleep(0.2)
            # while self.serob.inWaiting(): # should be only one line now
            serin = self.serob.readline().decode().strip()
            serin = serin.split('\t')
            temp = float(serin[0].split('=')[1])
            humid = float(serin[1].split('=')[1])
            # print(f'environment\ttime={datetime.now().strftime('%H:%M:%S')} temperature={temp} humidity={humid}') #temperature in degC, humidity in %)
            self.logger.info(f'environment\ttime={datetime.now().strftime('%H:%M:%S')} temperature={temp} humidity={humid}') #temperature in degC, humidity in %
            time.sleep(5) # update every 5s
    
    def stopLogging(self): # save the amazon ;)
        self.isStopped.set()
        
    def logTempHumid(self) -> None :
        try:
            while not self.isStopped.is_set():
                temp, humid = self.get_temp_humid()
                self.logger.info(f"environment\ttime={datetime.now().strftime('%H:%M:%S')} temperature={temp} humidity={humid}") #temperature in degC, humidity in %
                if self.messaging_queue:
                    self.messaging_queue.put({'type': 'temperature', 'value': (temp, humid)})
                time.sleep(self.interval)
        except Exception as e:
            # print(f"Error in temperature logging thread: {e}")
            logging.error(f"Error in temperature logging thread: {e}")
            logging.error(traceback.format_exc())

    def get_temp_humid(self) -> tuple[float, float] :
        serin = self.MCUlink.ask_for(b'getTH\n')
        serin = serin.decode().strip()
        serin = serin.split('\t')
        print(serin)
        temp = float(serin[0].split('=')[1])
        humid = float(serin[1].split('=')[1])
        return temp,humid



if __name__=='__main__':
    thl = TempHumidLogger()
    thl.startLogging()
    time.sleep(15)
    thl.stopLogging()
    time.sleep(2)
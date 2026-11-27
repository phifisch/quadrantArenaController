import logging
import threading
from datetime import datetime
import time
import queue # only imported for type hint
import MCU_interface
import traceback



class TempHumidLogger():
    # make this behave as a singleton
    read_command = b'getTH\n'
    
    def __init__(self, logging_interval: float = 5., messaging_queue: queue.Queue|None = None, **MCU_kwargs):
        """MCU_kwargs can be address and MCU_type"""
        self.interval = logging_interval
        self.MCUlink = MCU_interface.get_MCU(**MCU_kwargs)
        self.logger = logging.getLogger()
        # self.logger.setLevel(logging.INFO)
        self.isStopped = threading.Event()
        self.messaging_queue = messaging_queue

    def add_messaging_queue(self, queue: queue.Queue):
        self.messaging_queue = queue

    def startLogging(self):
        self.logger = logging.getLogger()
        self.loggerThread = threading.Thread(target=self.logTempHumid)
        self.isStopped.clear()
        self.loggerThread.daemon = True # this should be fine 
        self.loggerThread.start()
    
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
            logging.error(f"status\tError in temperature logging thread: {e}")
            # logging.error("error\t"+traceback.format_exc())


    def get_temp_humid(self) -> tuple[float, float] :
        serin: bytes = self.MCUlink.ask_for(self.read_command)
        if not serin.endswith(b'\n'): # serin returned empty e.g. from timeout
            return (-273., -100.)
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

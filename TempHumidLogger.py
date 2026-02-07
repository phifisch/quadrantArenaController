import serial
import serial.tools.list_ports #needs separate, full import
import logging
import threading
from datetime import datetime
import time
import queue # only imported for type hint
from MCU_interface import NotConnectedException
import traceback



class TempHumidLogger():
    def __init__(self, address=None):
        if address is None:
            try:
                address = self._detect_Xiao_port()
                self.serob = serial.Serial(address)
            except serial.serialutil.SerialException:
                raise NotConnectedException('No valid address found')
        else:
            self.serob = serial.Serial(address)
        self.logger = logging.getLogger()
        self.logger.setLevel(logging.INFO)
        self.isStopped = threading.Event()

    def _detect_Xiao_port(self):
        po = serial.tools.list_ports.comports()
        # xiaoP = filter(lambda p: p.product=='XIAO RP2040', po)
        xiaoP = [p for p in po if p.product=='XIAO RP2040']
        return xiaoP[0].device

    def startLogging(self):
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
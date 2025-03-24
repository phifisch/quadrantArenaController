import serial
import serial.tools.list_ports #needs separate, full import
import logging
import threading
from datetime import datetime
import time

class NotConnectedException(Exception):
    pass

class TempHumidLogger():
    # make this behave as a singleton
    _instance = None
    def __new__(cls):
        if cls._instance is None:
            print('Creating the object')
            cls._instance = super(TempHumidLogger, cls).__new__(cls)
            # Put any initialization here.
        return cls._instance
    
    def __init__(self, address=None):
        if address is None:
            try:
                address = self._detect_Xiao_port()
                self.serob = serial.Serial(address)
                self.serob.close()
                self.address = address
            except serial.serialutil.SerialException:
                raise NotConnectedException('No valid address found')
        else:
            self.serob = serial.Serial(address)
            self.serob.close()
            self.address = address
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
        
    def logTempHumid(self):
        try:
            self.serob.open()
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
        finally:
            self.serob.close()
    
    def stopLogging(self): # save the amazon ;)
        self.isStopped.set()

    def __enter__(self):
        if not self.serob.is_open:
            # self.serob = serial.Serial(address)
            self.serob.open()
            # self.on()
        # else:
        #     return self
        return self
    def __exit__(self, type, value, traceback):
        self.serob.close()

    def get_temp_humid(self):
        with self:
            self.serob.write(b'getTH\n')
            serin = self.serob.readline().decode().strip()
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
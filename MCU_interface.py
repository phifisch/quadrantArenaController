import serial
import serial.tools.list_ports #needs separate, full import
import time


VALID_MCU_TYPES = ['XIAO_RP2040', 'ARDUINO_MEGA', 'ARDUINO_UNO']


def get_MCU(MCU_type: str = '', address: str = ''):
    """Provides an interface to an MCU. Uses the provided (optional) arguments MCUtype and address to figure out what kind of interface to return.
    If arguments aren't provided it's going to try and find something, returning the first MCU it finds.
    """
    if MCU_type:
        if MCU_type not in VALID_MCU_TYPES:
            raise NotImplementedError(f"currently valid options are {VALID_MCU_TYPES}")
        if MCU_type == 'XIAO_RP2040':
            return Seeduino_Xiao_RP2040_MCU(address)
        elif MCU_type in ('ARDUINO_MEGA', 'ARDUINO_UNO') :
            return Arduino_MCU(address)
    elif address:
        try:
            return Generic_MCU(address)
        except NotConnectedException:
            print('No success when trying Seeduino Xiao RP2040')
            # pass # try another one
    else:
        raise NotImplementedError(f"currently needs at least one of 'MCU_type' or address 'arguments': valid options for MCU_type are {VALID_MCU_TYPES}")



class NotConnectedException(Exception):
    pass


class Generic_MCU:
    def __init__(self, address: str):
        try:
            self.serob = serial.Serial(address)
            self.serob.close()
            self.address = address
        except serial.serialutil.SerialException:
            raise NotConnectedException('Invalid address')
        self._wait_interval = 0.003 # 3ms wait after opening the connection
        self.serob.timeout = 1.
        # self.timeout_interal = 1.

    def update_timeout_interval(self, timeout:float):
        self.serob.timeout = timeout
    
    def get_timeout_interval(self) -> float :
        return self.serob.timeout

    def send_only(self, command_bytes) -> None:
        with self:
            self.serob.write(command_bytes)

    def read_only(self) -> bytes:
        with self:
            return self.serob.readline()
    
    def ask_for(self, out_bytes: bytes) -> bytes :
        with self:
            self.serob.write(out_bytes)
            time.sleep(self._wait_interval * 4)
            serin = self.serob.readline()
        return serin

    def __enter__(self) -> serial.Serial:
        if not self.serob.is_open:
            self.serob.open()
            time.sleep(self._wait_interval)
            # print(self.serob.read_all()) # there could be pending "unknown command" responses or the like
        return self.serob
    
    def __exit__(self, *args) -> None:
        time.sleep(0.005)
        if self.serob.in_waiting:
            print(b'in __exit__, read remaining buffer: '+ self.serob.read_all())
        self.serob.close()



class Seeduino_Xiao_RP2040_MCU(Generic_MCU):
    def __init__(self, address: str = ''):
        if not address:
            try:
                address = self._detect_Xiao_port()
                self.serob = serial.Serial(address, baudrate=57600)
                self.serob.close()
                self.address = address
            except serial.serialutil.SerialException:
                raise NotConnectedException('No valid address found')
        else:
            self.serob = serial.Serial(address)
            self.serob.close()
            self.address = address
        self._wait_interval = 0.002 # 2ms wait after opening the connection
        self.serob.timeout = 1.

    def _detect_Xiao_port(self) -> str :
        po = serial.tools.list_ports.comports()
        # xiaoP = filter(lambda p: p.product=='XIAO RP2040', po)
        xiaoP = [p for p in po if p.product=='XIAO RP2040']
        return xiaoP[0].device




class Arduino_MCU(Generic_MCU):
    def __init__(self, address=None, timeout_s=1.5, baud=57600):
        if not address:
            address = self._guess_Arduino_port()
        try:
            self.serob = serial.Serial(address, baudrate=baud, timeout=timeout_s, dsrdtr=True)
            # self.serob.close() # keep open when not using context manager
            time.sleep(0.4)
            self.serob.read_all()
            self.serob.close()
        except serial.SerialException:
            raise NotConnectedException('incorrect or occupied port provided')
        self._initialized = True
        self.defined_sets = {}
        self._wait_interval = 0.01 # 10ms wait after opening the connection

    def _guess_Arduino_port(self) -> str :
        po = serial.tools.list_ports.comports()
        arduport = tuple(filter(lambda p: (p.manufacturer) and (p.manufacturer.startswith('Arduino')) , po))
        if len(arduport) == 0:
            raise NotConnectedException('no Arduino detected')
        return arduport[0].device

    # context manager causes problems because opening connection sends 0xfe,0xfe bytes that Arduino doesn't handle
    # def __enter__(self):
    #     if not self.serob.is_open:
    #         self.serob.open()
    #         time.sleep(0.002)
    #         # time.sleep(0.05)
    #         # print(self.serob.read_all()) # there could be pending "unknown command" responses or the like
    #     return self.serob
    
    def __exit__(self,*args):
        time.sleep(0.05)
        if self.serob.in_waiting:
            self._leftover_bits = self.serob.read_all()
            print(b'in __exit__: '+ self._leftover_bits)
        else:
            self._leftover_bits = b''
        self.serob.close()




class Dummy_MCU(Generic_MCU):
    def _init__(self, *args):
        pass

    def send_only(self, bytes) -> None:
        pass
    
    def read_only(self, response) -> bytes :
        if response:
            return response
        else:
            return b'important data read'
    
    def ask_for(self, out_bytes: bytes) -> bytes :
        return b'send command and received important data'
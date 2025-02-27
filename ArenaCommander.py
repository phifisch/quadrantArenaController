import serial
import serial.tools.list_ports #needs separate, full import


class NotConnectedException(Exception):
    pass

class ArenaCommander():
    # make this behave as a singleton
    _instance = None
    def __new__(cls):
        if cls._instance is None:
            print('Creating the object')
            cls._instance = super(ArenaCommander, cls).__new__(cls)
            # Put any initialization here.
        return cls._instance

    def __init__(self, address=None):
        if address is None:
            try:
                address = self._detect_Teensyduino_port()
                self.serob = serial.Serial(address)
                self.serob.close()
            except serial.serialutil.SerialException:
                raise NotConnectedException('No valid address found for Teensyduino')
        else:
            try:
                self.serob = serial.Serial(address)
                self.serob.close()
            except serial.serialutil.SerialException:
                raise NotConnectedException('Invalid address given')
        self.address = address
        self.serob = None
        #self.serob = serial.Serial(address)
    
    def _detect_Teensyduino_port(self):
        po = serial.tools.list_ports.comports()
        teensyP = [p for p in po if p.manufacturer=='Teensyduino']
        return teensyP[0].device

    def ir(self, val):
        self._validateSerOb()
        self.serob.write(f'ir {val}\r'.encode())
    def red_all(self, val):
        self._validateSerOb()
        self.serob.write(f'red {val}\r'.encode())
    def red_target(self,val,quadrants):
        self._validateSerOb()
        self.serob.write(f'red {val} 0 {quadrants}\r'.encode())
    def blue_all(self, val):
        self._validateSerOb()
        self.serob.write(f'blu {val}\r'.encode())
    def blue_target(self,val,quadrants):
        self._validateSerOb()
        self.serob.write(f'blu {val} 0 {quadrants}\r'.encode())
    def green_all(self, val):
        self._validateSerOb()
        self.serob.write(f'grn {val}\r'.encode())
    def green_target(self,val,quadrants):
        self._validateSerOb()
        self.serob.write(f'grn {val} 0 {quadrants}\r'.encode())
    def pulse(self, *args):
        """PULSE width, period, number, off, wait, iterations, color """
        # self.serob.write(b'pulse '+b' '.join(args)+b'\r')
        self._validateSerOb()
        self.serob.write(('pulse '+' '.join([str(a) for a in args])+'\r').encode())
    def on(self):
        self._validateSerOb()
        self.serob.write(b'on\r')
    def off(self):
        self._validateSerOb()
        self.serob.write(b'off\r')
    def reset(self):
        self._validateSerOb()
        self.serob.write(b'reset\r')
    def open(self):
        self.serob = serial.Serial(self.address)
    def _validateSerOb(self):
        if self.serob is None:
            raise NotConnectedException('connection has not been opened. Call .open() or use with()')
    def __enter__(self):
        if self.serob is None:
            # self.serob = serial.Serial(address)
            self.open()
            # self.on()
        else:
            return self
        return self
    def __exit__(self, type, value, traceback):
        self.off()
        self.ir(0)
        self.close()
    def close(self):
        self.serob.close()
        self.serob = None
    def write(self, cmd):
        if not cmd[-1]==b'\r':
            cmd = cmd+b'\r'
        return self.serob.write(cmd)


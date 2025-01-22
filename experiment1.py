import serial

so = serial.Serial('/dev/ttyACM0')

class NotConnectedException(Exception):
    pass

class ArenaCommander():
    def __init__(self, address='/dev/ttyACM0'):
        self.address = address
        self.serob = None
        #self.serob = serial.Serial(address)
    
    def red_all(self, val):
        self.serob(bf'red {val}\r')
    def red_target(self,val,quadrants):
        self.serob(bf'red {val} 0 {quadrants}\r')
    def blue_all(self, val):
        self.serob(bf'blu {val}\r')
    def blue_target(self,val,quadrants):
        self.serob(bf'blu {val} 0 {quadrants}\r')
    def green_all(self, val):
        self.serob(bf'grn {val}\r')
    def green_target(self,val,quadrants):
        self.serob(bf'grn {val} 0 {quadrants}\r')
    def pulse(self, *args):
        """PULSE width, period, number, off, wait, iterations, color """
        self.serob(b'pulse '+b' '.join(args)+b'\r')
    def on(self):
        self.serob(b'on\r')
    def reset(self):
        self.serob(b'reset\r')
    def open(self):
        self.serob = serial.Serial(address)
    def _validateSerOb(self):
        if self.serob is None:
            raise NotConnectedException('connection has not been opened. Call .open() or use with()')
    def __enter__(self):
        if self.serob is not None:
            # self.serob = serial.Serial(address)
            self.open()
        return self
    def __exit__(self):
        self.serob.close()
        self.serob = None


class Experiment_csChrimson_Shuffled_Intensities():
    def __init__(self, intensities_log2, nRepeats):
        self.intensities = [2**x for x in [intensities_log2]]
    def run(self):
        self.comm = ArenaCommander()
        try:
            self.comm.reset()
            self.comm.red_all(0)
            self.comm.on()
            for intens in self.intensities:
                self.comm.red_target(intens, '1010')
                self.comm.pulse(30000, 30000, 30000, 30, 1, 'r')
                self.comm.red_target(intens, '0101')
                self.comm.pulse(30000, 30000, 30000, 30, 1, 'r')
        finally:
            self.comm.close()
    
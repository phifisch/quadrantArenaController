import serial
import time


class NotConnectedException(Exception):
    pass

class ArenaCommander():
    def __init__(self, address='/dev/ttyACM0'):
        self.address = address
        self.serob = None
        #self.serob = serial.Serial(address)
    
    def ir(self, val):
        self.serob.write(f'ir {val}\r'.encode())
    def red_all(self, val):
        self.serob.write(f'red {val}\r'.encode())
    def red_target(self,val,quadrants):
        self.serob.write(f'red {val} 0 {quadrants}\r'.encode())
    def blue_all(self, val):
        self.serob.write(f'blu {val}\r'.encode())
    def blue_target(self,val,quadrants):
        self.serob.write(f'blu {val} 0 {quadrants}\r'.encode())
    def green_all(self, val):
        self.serob.write(f'grn {val}\r'.encode())
    def green_target(self,val,quadrants):
        self.serob.write(f'grn {val} 0 {quadrants}\r'.encode())
    def pulse(self, *args):
        """PULSE width, period, number, off, wait, iterations, color """
        # self.serob.write(b'pulse '+b' '.join(args)+b'\r')
        self.serob.write(('pulse '+' '.join([str(a) for a in args])+'\r').encode())
    def on(self):
        self.serob.write(b'on\r')
    def off(self):
        self.serob.write(b'off\r')
    def reset(self):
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
        return self
    def __exit__(self, type, value, traceback):
        self.off()
        self.serob.close()
        self.serob = None
    def close(self):
        self.serob.close()
    def write(self, cmd):
        if not cmd[-1]==b'\r':
            cmd = cmd+b'\r'
        return self.serob.write(cmd)



class Experiment_csChrimson_Shuffled_Intensities():
    def __init__(self, intensities_log2, nRepeats, *_,**kwargs):
        self.intensities = [2**x for x in intensities_log2]
        self.teensyport = kwargs.get('port','/dev/ttyACM0')
        self.nRepeats = nRepeats
        self.totalDuration = 0
    # def run(self):
    #     with ArenaCommander(self.teensyport) as comm:
    #         comm.reset()
    #         comm.red_all(0)
    #         comm.on()
    #         comm.ir(40)
    #         for rep in range(self.nRepeats):
    #             for intens in self.intensities:
    #                 comm.red_target(intens, '1010')
    #                 comm.pulse(3000, 3000, 3000, 30, 1, 'r')
    #                 time.sleep(30)
    #                 comm.red_target(intens, '0101')
    #                 comm.pulse(1000, 1000, 1000, 30, 1, 'r')
    #                 time.sleep(30)
    def get_total_duration(self):
        if self.totalDuration == 0:
            print('total length not yet calculated!')
        return self.totalDuration

    def setup_experiment(self):
        pulseDuration = 3_000
        pauseDuration = 5
        fullPulseDuration = pulseDuration + pauseDuration
        # command1 = lambda stepNo, intens: f'addOneStep {stepNo} {intens} {pulseDuration} {pulseDuration} 1 0 1   0 0 0 1 0 1   0 0 0 1 0 1   {0b1010}\r'.encode()
        command1 = lambda stepNo, intens: f'addOneStep {stepNo} {intens} {pulseDuration} {pulseDuration} 1 0 1   0 0 0 1 0 1   0 0 0 1 0 1   {pauseDuration} {fullPulseDuration}\r'.encode()
        command2 = lambda stepNo, intens: f'addOneStep {stepNo} 0 0 0 1 0 1    0 0 0 1 0 1   {intens} {pulseDuration} {pulseDuration} 1 0 1  {pauseDuration} {fullPulseDuration}\r'.encode()
        with ArenaCommander(self.teensyport) as comm:
            comm.reset()
            comm.red_all(0)
            comm.ir(30)
            # comm.on()
            j = 1
            for rep in range(self.nRepeats):
                for intens in self.intensities:
                    comm.write(command1(j, intens))
                    j += 1
                    comm.write(command2(j, intens))
                    j += 1
                    self.totalDuration += fullPulseDuration
    def run_programmed(self):
        with ArenaCommander(self.teensyport) as comm:
            comm.write(b'runExperiment\r')




if __name__=='__main__':
    # intensities_log2 = range(0,7)
    # intensities_log2 = [0, 2]
    # intensities.append(100)
    # exp = Experiment_csChrimson_Shuffled_Intensities([1,3],1)
    exp = Experiment_csChrimson_Shuffled_Intensities([0,1],2, port='/dev/ttyACM0')
    exp.setup_experiment()
    # exp.run()
    exp.run_programmed()




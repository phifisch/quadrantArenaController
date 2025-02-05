import time
from ArenaCommander import ArenaCommander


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




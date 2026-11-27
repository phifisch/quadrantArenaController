# from dataclasses import dataclass
from collections.abc import Iterable
from numbers import Number
import logging
import time
from datetime import datetime
from ArenaCommander import ArenaCommander
import threading
import queue
from random import shuffle
import os
import traceback

__all__ = ['StimulationParams', 'Inverter', 'Shuffler', 'ExperimentController', 'setup_logging']


def setup_logging(logfile_path: str) -> None:
    """
    Configures the root logger to send output to a new, unique file.
    This function removes any existing FileHandlers to prevent logging to old files.
    """
    # get the root logger
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    # remove any existing FileHandlers to stop logging to old files
    for handler in logger.handlers[:]: # Iterate over a copy of the list
        if isinstance(handler, logging.FileHandler):
            handler.close() # Close the file
            logger.removeHandler(handler) # Remove the handler
            
    # Create and add the new FileHandler
    file_handler = logging.FileHandler(logfile_path, mode='w') # 'w' = write (clobber)
    # better be explicit about format to avoid later trouble
    formatter = logging.Formatter('%(levelname)s:%(name)s:%(message)s') # not a nice format, but keep old default for consistency
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)
    
    # OPTIONAL: Also add a console logger for debugging
    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.DEBUG) # Or logging.DEBUG
    # console_handler.setFormatter(formatter)
    # Only add console handler if one doesn't already exist
    if not any((isinstance(h, logging.StreamHandler) for h in logger.handlers)):
        logger.addHandler(console_handler)



# @dataclass(frozen=True)
class StimulationParams(dict): #instead of dataclass
    nRepeats: int
    intensities: list[float]
    pulseDuration: float
    pauseDuration: float
    orderingFunction: callable #function that arranges the intensities, called in each repeat
    backgroundIRintensity: int = 20
    quadrant_patterns: tuple[str] = ('1010', '0101')
    # def __getitem__ (self, name):
    #     return getattr(self,name)
    def __getattr__(self,name):
        return self[name]
    def __setattr__(self, name, value):
        # self[name] = value
        self[name] = value
    def __repr__(self):
        return ' '.join([f'{key}={value}' for key,value in self.items()])
    def estimate_duration(self):
        try:
            maxFactor = max(( len(var) for var in 
                            (self.intensities, self.pulseDuration, self.pauseDuration) 
                            if isinstance(var,(list,tuple)) ))
            pulseDur = sum(self.pulseDuration)/len(self.pulseDuration) if isinstance(self.pulseDuration, (list,tuple)) else self.pulseDuration
            pauseDur = sum(self.pauseDuration)/len(self.pauseDuration) if isinstance(self.pauseDuration, (list,tuple)) else self.pauseDuration
            # logging.debug (self.nRepeats, maxFactor, pulseDur, pauseDur)
            return self.nRepeats * maxFactor * (pulseDur+pauseDur) * len(self.quadrant_patterns)
        except KeyError:
            return 0.
    def get_num_conditions(self) -> int :
        """returns the number of conditions, assuming that only set of parameters has a set of values, apart from the quadrant pattern list"""
        size = max([ len(var) for attrib, var in self.items()
                            if isinstance(var, Iterable) and attrib!="quadrant_patterns" ], 
                    default=1)
        return size


class Inverter:
    def __init__(self, N):
        # self.N = N
        self._i = 0
        self._l = list(range(N))
    def __call__(self) -> list :
        self._i += 1
        if self._i % 2 == 1:
            return self._l
        else:
            return self._l[::-1]


class Shuffler:
    def __init__(self, size): #slighlty messy, could use randint
        self._l = list(range(size))
    def __call__(self) -> list :
        # while True:
        shuffle(self._l)
        return  self._l


class VerbatimOrder:
    def __init__(self, N):
        self._i = 0
        self._l = list(range(N))
    def __call__(self) -> list :
        return self._l

    

class ExperimentController():
    def __init__(self, params: dict|StimulationParams, abort_flag: threading.Event = None , progress_queue: queue.Queue = None):
        if isinstance(params, dict):
            self.experParams = StimulationParams(params)
        else:
            self.experParams = params
        if not all([k in self.experParams for k in 
                    ['nRepeats', 'intensities', 'pulseDuration','pauseDuration'] ]):
            raise KeyError('some mandatory fields are empty')
        
        if (not 'orderingFunction' in self.experParams) or (self.experParams['orderingFunction'] is None): #a callable for shuffling or otherwise sorting
            size = self.experParams.get_num_conditions()
            def deco(size):
                def inner():
                    return list(range(size))
                return inner
            # self.experParams['orderingFunction'] = lambda : list(range(size)) # default to callable that returns the identity
            self.experParams['orderingFunction'] = deco(size) # default to callable that returns the identity
        
        self._construct_run_variables()

        self.ac = ArenaCommander()

        if progress_queue: # a sign that we're using the GUI
            self.progress_queue = progress_queue
            self.abort_flag = abort_flag
            logging.debug("initiated with threading and queue")
        else:
            self._send_update = lambda *args: None # dummy function
            self.abort_flag = threading.Event() # just make one that's never used


    def estimate_duration(self):
        """derive a function that extends the StimulationParams class, 
        because this class has more information about the actual experiment and its logic"""
        return self.experParams.estimate_duration * 2 + 60 # every stim runs twice (0101,1010) plus extra waiting

    def _construct_run_variables(self):
        """out of the given parameters, make some iterables to be used in run function"""
        # make iterables out of all the parameters to handle them uniformly in run
        ## need to know how long iterables should be when making them from e.g. int
        maxArgLen = max([ len(var) for var in self.experParams.values() 
                            if isinstance(var, Iterable)], 
                        default=1) # find out what is the longest list (or iterable) in the params
        self.iterLen = maxArgLen
        self._pulseDur = self._convert2iter(self.experParams['pulseDuration'], maxArgLen)
        self._pauseDur = self._convert2iter(self.experParams['pauseDuration'], maxArgLen)
        self._pauseDur = self._convert2iter(self.experParams['pauseDuration'], maxArgLen)
        self._intensities = self._convert2iter(self.experParams['intensities'], maxArgLen)
        self._orderFunc = self.experParams['orderingFunction']
    
    def _convert2iter(self, val, iterLen):
        if isinstance(val,Number): #convert these into 
            return (val for i in range(iterLen)) # generator expression
        # elif isinstance(val, Iterable):
        #     # need to prolong the sequence by doubling (probaly not very relevant use case)
        #     if len(val) < iterLen: 
        #         return 
        # omitted because it is 
        # (a) not very relevant for experiment and 
        # (b) could hide mistakes that should raise errors
        else:
            return val

    def _log_beginning(self):
        paramStr = str(self.experParams) #custom string representation of dict        
        # paramStr = paramStr.split('(')[1] # throw out name of class
        # paramStr = paramStr[:-1].replace(',','') #remove trailing )
        logging.info('FullParams\t'+paramStr)
        # logging.info(f'{nRepeats=}')
        # logging.info(f'{pulseDuration=}')
        # logging.info(f'{pauseDuration=}')
        # logging.info(f'{intensities=}')
    
    def _send_update(self, msg_type: str, value: any):
        """Helper to put a structured message on the queue."""
        self.progress_queue.put({'type': msg_type, 'value': value})

    def run(self):
        ac = self.ac
        try:

            with self.ac as ac: #__enter__ returns self
                ac.reset()
                ac.ir(self.experParams.backgroundIRintensity)
                ac.red_all(0)
                # ac.on()
                # use on() and off() in loop instead of setting 0 intensity 
                # --> makes signal LED turn on/off as it should
                self._log_beginning()
                #make sure these are indexable sequences, because of re-shuffling
                intensities_ori = list(self._intensities)
                pulseDur_ori = list(self._pulseDur)
                pauseDur_ori = list(self._pauseDur)
                self._send_update('status', 'running')
                time.sleep(60.)
                if self.abort_flag.is_set():   raise AbortedExperiment_Exception
                for rep in range(self.experParams['nRepeats']):
                    self._send_update('repeat', str(rep+1))
                    #  DEBUG let me see what's wrong here
                    print('orderfunc:', self._orderFunc)
                    sorting = self._orderFunc() # this needs work
                    print('sorting:', sorting)
                    # intensities = intensities_ori.copy()
                    # pulseDur = pulseDur_ori.copy()
                    # pauseDur = pauseDur_ori.copy()
                    # intensities = [intensities[ix] for ix in sorting] #so does this
                    # pulseDur = [pulseDur[ix] for ix in sorting] #and here
                    # pauseDur = [pauseDur[ix] for ix in sorting] # and here
                    intensities = [intensities_ori[ix] for ix in sorting] #so does this
                    pulseDur = [pulseDur_ori[ix] for ix in sorting] #and here
                    pauseDur = [pauseDur_ori[ix] for ix in sorting] # and here
                    
                    logging.info(f'repeatParams\trepeat={rep} intensities')
                    # for i in range(self.iterLen):
                    for intens, pulse, pause in zip(intensities, pulseDur, pauseDur):
                        self._send_update('intensity', str(intens))
                        self._send_update('pulse', str(pulse))
                        self._send_update('pause', str(pause))
                        if self.abort_flag.is_set():   raise AbortedExperiment_Exception

                        for current_pattern in self.experParams['quadrant_patterns']:

                            time.sleep(pause)
                            if self.abort_flag.is_set():   raise AbortedExperiment_Exception
                            # logging.debug(f'timestamp\t{datetime.now().strftime('%H:%M:%S.%f')}\tintensity={intens}')
                            logging.debug(f"{datetime.now().strftime('%H:%M:%S.%f')} intensity={intens} pattern={current_pattern}")
                            logging.info(f"lightCmd\ttime={datetime.now().strftime('%H:%M:%S.%f')} intensity={intens} pattern={current_pattern}")
                            self._send_update('light', f'ON at {current_pattern}')
                            ac.red_target(intens, current_pattern)
                            ac.on()
                            time.sleep(pulse)
                            if self.abort_flag.is_set():   raise AbortedExperiment_Exception
                            ac.off()
                            ac.red_all(0)
                            # logging.info(f'{datetime.now()}\tintensity=0')
                            logging.info(f"lightCmd\ttime={datetime.now().strftime('%H:%M:%S.%f')} intensity=0, pattern={current_pattern}")
                            self._send_update('light', 'light OFF')

                        # if self.abort_flag.is_set():   raise AbortedExperiment_Exception
                        # time.sleep(pause)
                        # if self.abort_flag.is_set():   raise AbortedExperiment_Exception
                        # # logging.debug(f'{datetime.now()}\tintensity={intens}')
                        # logging.debug(f"{datetime.now().strftime('%H:%M:%S.%f')} intensity={intens} pattern=0101")
                        # logging.info(f"lightCmd\ttime={datetime.now().strftime('%H:%M:%S.%f')} intensity={intens} pattern=0101")
                        # self._send_update('light', 'ON at 0101')
                        # ac.red_target(intens, '0101')
                        # ac.on()
                        # if self.abort_flag.is_set():   raise AbortedExperiment_Exception
                        # time.sleep(pulse)
                        # ac.off()
                        # ac.red_all(0)
                        # if self.abort_flag.is_set():   raise AbortedExperiment_Exception
                        # logging.info(f"lightCmd\ttime={datetime.now().strftime('%H:%M:%S.%f')} intensity=0 pattern=0101")
                        # self._send_update('light', 'light OFF')
            
        except AbortedExperiment_Exception: # this is just to get out of inner loop
            logging.info("status\taborted by user")
            self._send_update('status', 'aborted') # signal to GUI controller in case
        except Exception as e: # report everythin else
            logging.info(f"status\taborted by error in ExperimentController: <{str(e)}>")
            logging.error("error\t"+traceback.format_exc())
            self._send_update('status', 'aborted') 
        else:
            self._send_update('status', 'finished')

        # ac.ir(0)
        # ac.off()
        # ac.close() # obsolete because context manager


class AbortedExperiment_Exception(Exception):
    pass
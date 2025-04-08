import cv2
# import matplotlib.pyplot as plt
import platform
from datetime import datetime
import os

import threading
from queue import Queue # thread-safe data structure for frame buffer 
import signal # for exiting threads cleanly after keyboard interrupts
import logging


__all__ = ['initCamera', 'start_recording', 'VideoRecorder', 'get__camera_recordings_dir', 'change_camera_recordings_dir']

recordings_dir = '/home/linlab/Documents/quadrantArena/data'

def change_camera_recordings_dir(newpath):
    global recordings_dir
    recordings_dir = newpath

def get__camera_recordings_dir(newpath):
    global recordings_dir
    return recordings_dir


def _INTERRUPT(signum, frame): # a module level handler to end all threads upon interrupt
    # for vrc in VideoRecorder.__instances__: #static class variable
    vrc = VideoRecorder._instance
    vrc.stop_recording()
    # raise KeyboardInterrupt
    signal.default_int_handler(signum, frame)

signal.signal(signal.SIGINT, _INTERRUPT)


# def initCamera(*_, **kwargs):
def initCamera():
    if platform.system()=='Linux':
        # cameraNo = kwargs.get('cameraNo',0)
        cameraNo = 0 # setting for lab computer
        cap = cv2.VideoCapture(cameraNo)
    else:
        cameraNo = 1 #just guess the number for now, on my computer it is 1 (because 0 is webcam)
        cap = cv2.VideoCapture(cameraNo, cv2.CAP_DSHOW) #directShow backend needed instead of default
    if not cap.isOpened():
        print("Error opening camera. Check camera connection and port (e.g. by dmesg | tail).")
        raise ValueError(
            f"Error opening camera channel {cameraNo}. Check camera connection and port.")
    return cap


def start_recording(cap: cv2.VideoCapture):
    # create a VideoWriter object (out) to save the video.
    # We specify the output file path, the codec to use (mp4v),
    # the frames per second, and the frame size (both obtained from the video capture object).
    out = cv2.VideoWriter(
        _get_output_filename(),
        cv2.VideoWriter_fourcc(*'mp4v'), int(cap.get(cv2.CAP_PROP_FPS)), (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))))

    stream_video(cap, out)

def stream_video(cap: cv2.VideoCapture, out: cv2.VideoWriter ):
    try:
        font = cv2.FONT_HERSHEY_PLAIN 
        while True:
            ret, frame = cap.read()
            # add a time stamp into the frame
            cv2.putText(frame, str(datetime.now())[11:], (20, 40), 
                font, 1, (255, 255, 255), 1, cv2.LINE_AA) 
            out.write(frame)
            cv2.imshow("Webcam - Press 'q' key to quit.", frame)
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
    except Exception as e:
        print(f"Error in stream_video: {e}")
    # After recording is complete we ensure release our video capture, writer, and destroy our window.
    finally:
        cap.release()
        out.release()
        cv2.destroyAllWindows()


def _get_output_filename():
    # global recordings_dir
    # print(recordings_dir)
    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
    return os.path.join(recordings_dir, f'{timestamp}_ELPcam_arena_recording')


class VideoRecorder():
    # make this behave as a singleton
    _instance = None
    def __new__(cls, **kwargs):
        if cls._instance is None:
            print('Creating the object')
            cls._instance = super(VideoRecorder, cls).__new__(cls)
            # Put any initialization here.
        return cls._instance

    def __init__(self, **kwargs):
        if platform.system()=='Linux':
            # cameraNo = kwargs.get('cameraNo',0)
            self.cameraNo = kwargs.get('cameraNo',0) # setting for lab computer
            self.cap = cv2.VideoCapture(self.cameraNo)
        else:
            self.cameraNo = kwargs.get('cameraNo',1) #just guess the number for now, on my computer it is 1 (because 0 is webcam)
            self.cap = cv2.VideoCapture(self.cameraNo, cv2.CAP_DSHOW) #directShow backend needed instead of default
        if not self.cap.isOpened():
            print("Error opening camera. Check camera connection and port (e.g. by dmesg | tail).")
            raise ValueError(
                f"Error opening camera channel {self.cameraNo}. Check camera connection and port.")
        # reading a single frame from vcap stream for initializing 
        self.videoformat = kwargs.get('fileformat', 'avi')
        match self.videoformat:
            case 'avi':
                self.fourcc = 'MJPG'
            case 'mp4':
                self.fourcc = 'mp4v'
        grabbed,frame = self.cap.read()
        self.trimXsymmetric = kwargs.get('trimXsymmetric',0)
        self.writer = None
        
        self.out_filename = _get_output_filename() + '.' + self.videoformat
        self._create_updated_writer()
        # self.set_camera_resolution(640, 360) # default, stated for reference, gives 260 fps
        # self.set_camera_resolution(1280, 720) # gives 120 fps
        self.set_camera_resolution(1920, 1280) # 60? fps

        self._logging_enabled = False

        self.buffer = Queue()

        # self.streamThread.daemon = True # non-daemonic thread for better cleanup, using threading.Event
        # self.writerThread.daemon = True # non-daemonic thread necessary for releasing, using threading.Event

        # self.isRunning = False
        self.isStopped = threading.Event() #initiate already although no thread are defined yet, to block some functions
        # signal.signal(signal.SIGINT, self._handle_kb_interrupt)
        return
    
    def _create_updated_writer(self):
        if self.writer:
            self.writer.release()
        # keep the same old name or we create a disjoint from the log file name
        self.writer = cv2.VideoWriter(
            self.out_filename,
            cv2.VideoWriter_fourcc(*self.fourcc), 
            int(self.cap.get(cv2.CAP_PROP_FPS)), (int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)) - 2*self.trimXsymmetric, 
            int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))), 
            0 ) #0 for grayscale video
    
    def get_camera_settings(self):
        h = self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
        w = self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)
        fps = self.cap.get(cv2.CAP_PROP_FPS)
        return {'height':h, 'width':w, 'fps':fps}

    def set_camera_resolution(self, w,h):
        w = self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
        h = self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
        if not (w and h):
            errStr = 'no success in setting acquisition parameters, maybe invalid settings?'
            print(errStr)
            if self._logging_enabled:
                self.logger.warning(errStr)
        else:
            self._create_updated_writer()
        return (w and h)

    def enable_logging(self):
        self._logging_enabled = True
        self.logger = logging.getLogger()
        self.logger.setLevel(logging.INFO)
        return
    def disable_logging(self):
        self._logging_enabled = False

    def set_recordings_dir(self, newdir):
        global recordings_dir
        recordings_dir = newdir
        return
    def get_recordings_dir(self):
        global recordings_dir # explicit scope for ease of reading
        return recordings_dir

    def fetch_frame(self):
        # while self.isRunning:
        trimX = self.trimXsymmetric
        while True:
            if self.isStopped.is_set():     break
            ret, frame = self.cap.read()
            if self.trimXsymmetric:
                frame = frame[:, trimX:-trimX]
            self.buffer.put((datetime.now(), cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)))
        print("in fetch, joining writer thread")
        self.writerThread.join()
        print("in fetch, writer thread joined")
        return
    
    def record_video(self):
        font = cv2.FONT_HERSHEY_PLAIN 
        writer = self.writer # reassign for slight performance gain
        buffer = self.buffer # reassign for slight performance gain
        # while self.isRunning:
        fontsize = int( self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT)/720 *10) /10.
        while True:
            if self.isStopped.is_set():     break
            stamp, frame = buffer.get()
            # add the time stamp into the frame
            cv2.putText(frame, str(stamp)[11:], (20, 40), 
                font, fontsize, (255, 255, 255), 1, cv2.LINE_AA) 
            writer.write(frame)
            buffer.task_done()
            if self._logging_enabled:
                self.logger.info(f'timestamp\t{stamp.strftime('%H:%M:%S.%f')}')
        # finish writing buffer after stopping
        print("emptying buffer at stopping")
        print(f'buffer lenght {buffer.qsize()}')
        while not buffer.empty(): # works only assuming no other thread can empty queue
            stamp, frame = buffer.get(block=False) # to be safe, would raise Empty (and at least exit)
            # add the time stamp into the frame
            cv2.putText(frame, str(stamp)[11:], (20, 40), 
                font, 1, (255, 255, 255), 1, cv2.LINE_AA) 
            writer.write(frame)
            print('frame written, remaining',buffer.qsize())
            buffer.task_done()
        return
    
    def start_recording(self):
        self.streamThread = threading.Thread(target=self.fetch_frame)
        self.writerThread = threading.Thread(target=self.record_video)
        # self.isRunning = True
        self.isStopped.clear()
        self.streamThread.start()
        self.writerThread.start()
        return

    def stop_recording(self):
        # self.isRunning = False
        if self.isStopped.is_set():
            return
        self.isStopped.set()
        print("in Stop, joining threads")
        self.streamThread.join()
        print("in stop, stream thread joined")
        self.writerThread.join()
        print("in stop, writer thread joined")
        self._cleanup()
        return

    def _cleanup(self):
        self.cap.release()
        self.writer.release()
        return
    
    # def _handle_kb_interrupt(self, sig, _):
    #     self.stop_recording()
    #     return


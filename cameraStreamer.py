import cv2
import PySpin
# import matplotlib.pyplot as plt
import platform
from datetime import datetime
from typing import Tuple
import os

import threading
from queue import Queue # thread-safe data structure for frame buffer
import signal # for exiting threads cleanly after keyboard interrupts
import logging
import time


__all__ = ['initCamera', 'start_recording', 'VideoRecorder', 'get__camera_recordings_dir', 'change_camera_recordings_dir']

recordings_dir = '/home/linlab/Documents/quadrantArena/data'

def change_camera_recordings_dir(newpath):
    global recordings_dir
    recordings_dir = newpath

def get__camera_recordings_dir(newpath):
    global recordings_dir
    return recordings_dir


def _INTERRUPT(signum, frame): # a module level handler to end all threads upon interrupt
    # vrc = VideoRecorder._instances
    for vrc in VideoRecorder._instances:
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
    return os.path.join(recordings_dir, f'{timestamp}_FLIRcam_arena_recording')



class VideoRecorder:
    _instances = []
    def __init__(self, **kwargs):
        self.cam = self._init_camera_backend(**kwargs)
        VideoRecorder._instances.append(self)
        # reading a single frame from vcap stream for initializing
        self.videoformat = kwargs.get('fileformat', 'avi')
        match self.videoformat:
            case 'avi':
                self.fourcc = 'MJPG'
            case 'mp4':
                self.fourcc = 'mp4v'
        self.writer = None

        self.streamThread = None
        self.writerThread = None
        self.relay_frames = False

        self.out_filename = _get_output_filename() + '.' + self.videoformat
        self._create_updated_writer()
        self._logging_enabled = False

        self.buffer = Queue()

        # self.streamThread.daemon = True # non-daemonic thread for better cleanup, using threading.Event
        # self.writerThread.daemon = True # non-daemonic thread necessary for releasing, using threading.Event

        # self.isRunning = False
        self.isStopped = threading.Event() #initiate already although no thread are defined yet, to block some functions
        # signal.signal(signal.SIGINT, self._handle_kb_interrupt)
        return

    # def __new__(cls, **kwargs):
    def _init_camera_backend(self, **kwargs):
        backend = kwargs.get("backend", 'FLIR')
        if backend == 'openCV': # for using typical webcam, choose openCV as backend
            return VideoRecorder_openCV(**kwargs)
        elif backend == 'FLIR': # for using Teledyne FLIR camera
            return VideoRecorder_FLIR(**kwargs)
        else:
            raise NotImplementedError('unknown backend. Choose "FLIR/openCV"')

    def _create_updated_writer(self):
        if self.writer:
            self.writer.release()
        cameraSettings = self.get_camera_settings()
        # keep the same old name or we create a disjoint from the log file name
        self.writer = cv2.VideoWriter(
            self.out_filename,
            cv2.VideoWriter_fourcc(*self.fourcc),
            int(cameraSettings['fps']/5)*5, (int(cameraSettings['width']), # - 2*self.trimXsymmetric,
            int(cameraSettings['height'])),
            0 ) #0 for grayscale video

    def get_camera_settings(self):
        return self.cam.get_camera_width_height_fps()

    def set_camera_resolution(self, w,h):
        res = self.cam.set_camera_resolution(w,h)
        if not res:
            errStr = 'no success in setting acquisition parameters, maybe invalid settings?'
            print(errStr)
            if self._logging_enabled:
                self.logger.warning(errStr)
        else:
            self._create_updated_writer()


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

    def enable_relaying_frames(self, relay_buffer: Queue, reductionFactor: int) -> None :
        self.relay_frames = True
        self.relay_buffer = relay_buffer
        self.relaying_reductionFactor = reductionFactor
        return

    def disable_relaying_frames(self) -> None :
        self.relay_frames = False
        self.relay_buffer = None
        return

    def fetch_frames(self):
        # while self.isRunning:
        fetch_frame = self.cam.fetch_frame
        # print("fetch_frames")
        while True:
            if self.isStopped.is_set():     break
            ret, frame = self.cam.fetch_frame()
            self.buffer.put((datetime.now(), frame))
        print("in fetch, joining writer thread")
        self.writerThread.join()
        print("in fetch, writer thread joined")
        return

    def record_video(self):
        font = cv2.FONT_HERSHEY_PLAIN
        writer = self.writer # reassign for slight performance gain
        buffer = self.buffer # reassign for slight performance gain
        # while self.isRunning:
        imgSize = self.get_camera_settings()
        fontsize = int( imgSize['height']/720 *10) /10.
        counter = 0
        while True:
            if self.isStopped.is_set():     break
            stamp, frame = buffer.get()
            # add the time stamp into the frame
            cv2.putText(frame, str(stamp)[11:], (20, 40),
                font, fontsize, (255, 255, 255), 1, cv2.LINE_AA)
            writer.write(frame)
            buffer.task_done()
            if self._logging_enabled:
                self.logger.info(f"timestamp\t{stamp.strftime('%H:%M:%S.%f')}")
            if self.relay_frames:
                # print('relaying frame')
                if counter % self.relaying_reductionFactor == 0:
                    self.relay_buffer.put_nowait(frame)
                counter += 1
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
        self.cam.startCam()
        if self.streamThread: # tie up loose ends
            if not self.isStopped.is_set():
                self.isStopped.set()
            self.streamThread.join()
            self.writerThread.join()
        self.streamThread = threading.Thread(target=self.fetch_frames)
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
        # if hasattr(self, 'relay_buffer'):
        #     with self.relay_buffer.mutex:
        #         self.relay_buffer.shutdown() # wrong attribute ?!
        print("in Stop, joining threads")
        # if self.streamThread: 
        if self.streamThread and self.streamThread.is_alive(): # could have somehow stopped before it got started (e.g. Camera errors)
            self.streamThread.join()
        print("in stop, stream thread joined")
        if self.writerThread and self.writerThread.is_alive(): # if somehow stopped before it got started
            self.writerThread.join()
        print("in stop, writer thread joined")
        self._cleanup()
        return

    def _cleanup(self):
        self.streamThread = None
        self.writerThread = None
        self.cam.release()
        self.writer.release()
        return




class VideoRecorder_FLIR():
    # _instance = []
    # def __new__(cls, **kwargs):
    #     print('Creating the object')
    #     # cls._instance = super(VideoRecorder_FLIR, cls).__new__(cls)
    #     # Put any initialization here.

    #     cls._instance.append
    #     return cls._instance[-1]

    def __init__(self, **kwargs):
        self.camSystem = PySpin.System.GetInstance() # returns a singleton instance
        # Get current library version
        version = self.camSystem.GetLibraryVersion()
        print('Library version: %d.%d.%d.%d' % (version.major, version.minor, version.type, version.build))
        
        # Retrieve list of cameras from the system
        cam_list = self.camSystem.GetCameras()
        num_cameras = cam_list.GetSize()

        if num_cameras == 0:
            raise Exception("No camera found by Spinnaker!")

        # Optional: Pass a specific serial number via kwargs (e.g., serial_number="24236399")
        target_serial = kwargs.get('serial_number', None)
        target_model = kwargs.get('camera_model', 'Firefly') # default to a Firefly camera
        self.cam = None

        try:
            if num_cameras == 1:
                # If only one camera is plugged in, use it directly
                self.cam = cam_list.GetByIndex(0)
            else:
                print(f"Multiple cameras detected ({num_cameras}). Inspecting devices:")
                for i in range(num_cameras):
                    cam_candidate = cam_list.GetByIndex(i)
                    nodemap = cam_candidate.GetTLDeviceNodeMap()
                    
                    # Retrieve serial number and model name safely
                    serial_node = PySpin.CStringPtr(nodemap.GetNode("DeviceSerialNumber"))
                    serial = serial_node.GetValue() if PySpin.IsAvailable(serial_node) and PySpin.IsReadable(serial_node) else "Unknown"
                    
                    model_node = PySpin.CStringPtr(nodemap.GetNode("DeviceModelName"))
                    model = model_node.GetValue() if PySpin.IsAvailable(model_node) and PySpin.IsReadable(model_node) else "Unknown"
                    
                    print(f"  [{i}] Model: {model}, Serial: {serial}")
                    
                    # Match logic: 
                    # 1. Match explicit target serial if provided
                    # 2. Automatically fallback to picking the 'Firefly' if no serial was specified
                    if target_serial and str(serial) == str(target_serial):
                        self.cam = cam_candidate
                        break
                    elif (not target_serial) and (target_model in model):
                        self.cam = cam_candidate
                        break

                if self.cam is None:
                    raise ValueError(
                        f"Multiple cameras detected, but none matched the target serial '{target_serial}' "
                        f"or automatically matched 'Firefly'. Please pass a valid 'serial_number' argument."
                )

            # Initialize camera
            self.cam.Init()

            self.exposure_us = kwargs.get('exposure', 1450.)
            self.gamma = kwargs.get('gamma', 1.)

        finally:
            cam_list.Clear()
        
        return


    def get_camera_width_height_fps(self):
        w = self.cam.Width()
        h = self.cam.Height()
        fps = self.cam.AcquisitionFrameRate()
        return {'height':h, 'width':w, 'fps':fps}

    def set_camera_resolution(self, w, h):
        self.cam.Width.SetValue(int(w))
        self.cam.Height.SetValue(int(h))
        return True

    def set_ROI(self, ROI_x: Tuple[int,int], ROI_y: Tuple[int,int]):
        raise NotImplementedError("didn't get round to this yet")

    def _configure(self):
        # de-initialize first so we can set some settings
        # self.cam.DeInit()
        self.cam.Init()
        # change settings
        self.cam.AcquisitionMode.SetValue(PySpin.AcquisitionMode_Continuous)
        # self.cam.PixelFormat.SetValue(PySpin.PixelFormat_BayerRG8) # not a valid parameter for this camera, not important
        self.cam.BinningHorizontal.SetValue(1)
        self.cam.BinningVertical.SetValue(1)
        # self.cam.Width.SetValue(1920)
        # self.cam.Height.SetValue(1080)
        self.cam.AcquisitionFrameRateEnable.SetValue(True)
        self.cam.AcquisitionFrameRate.SetValue(60)
        self.cam.TLStream.StreamBufferCountMode.SetValue(
            PySpin.StreamBufferCountMode_Manual)
        self.cam.TLStream.StreamBufferCountManual.SetValue(5)
        self.cam.TLStream.StreamBufferHandlingMode.SetValue(
            PySpin.StreamBufferHandlingMode_NewestOnly)
        # Turn off auto exposure
        self.cam.ExposureAuto.SetValue(PySpin.ExposureAuto_Off)
        # Set exposure time in microseconds
        self.cam.ExposureTime.SetValue(self.exposure_us)
        # Turn off auto gain
        #self.cam.GainAuto.SetValue(PySpin.GainAuto_Off)
        # Make sure gamma is enabled and set value
        self.cam.GammaEnable.SetValue(True)
        self.cam.Gamma.SetValue(self.gamma)


    def startCam(self):
        if not self.cam.IsInitialized():
            self.cam.Init()
            # self._configure()
        else:
            print("camera was already initialised")
        self._configure()
        self.cam.BeginAcquisition()

    def stop(self):
        if self.cam.IsStreaming():
            self.cam.EndAcquisition()
        self.cam.DeInit()

    # def __del__(self):
    #     if len(self._instance)==0:
    #         # Release system instance
    #         self.camSystem.ReleaseInstance()

    def fetch_frame(self):
        image_result = self.cam.GetNextImage(1000)
        if image_result.IsIncomplete():
            logging.warning('Image incomplete (%d)', image_result.GetImageStatus())
        res = image_result.IsValid()
        imData = image_result.GetNDArray()
        image_result.Release()
        imData.flags.writeable = True
        return res, imData


    def release(self):
        self.stop()
        del self.cam
        # at least in interactive cli, I needed to clear/release this to release system
        interfacelist = self.camSystem.GetInterfaces()
        interfacelist.Clear()
        del interfacelist
        # now release it all
        time.sleep(1)
        self.camSystem.ReleaseInstance()





class VideoRecorder_openCV():
    # _instance = None
    # def __new__(cls, **kwargs):
    #     if cls._instance is None:
    #         print('Creating the object')
    #         cls._instance = super(VideoRecorder_openCV, cls).__new__(cls)
    #         # Put any initialization here.
    #     return cls._instance

    def __init(self, **kwargs):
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
        grabbed,frame = self.cap.read()

        # self.set_camera_resolution(640, 360) # default, stated for reference, gives 260 fps
        # self.set_camera_resolution(1280, 720) # gives 120 fps
        self.set_camera_resolution(1920, 1280) # 60? fps

        if 'trimXsymmetric' in kwargs:
            self.ROI_x = [ kwargs['trimXsymmetric'] ,
                          self.cap.get(cv2.CAP_PROP_FRAME_WIDTH) - kwargs['trimXsymmetric'] ]
        else:
            self.ROI_x = [0, self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)]
        self.ROI_y = (0, self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) # don't bother implementing an actual y ROI
        self.ROI = [self.ROI_x, self.ROI_y]


    def get_camera_width_height_fps(self):
        # h = self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
        h = self.ROI_y[1]-self.ROI_y[0]
        # w = self.cap.get(cv2.CAP_PROP_FRAME_WIDTH)
        w = self.ROI_x[1]-self.ROI_x[0]
        fps = self.cap.get(cv2.CAP_PROP_FPS)
        return {'height':h, 'width':w, 'fps':fps}

    def set_camera_resolution(self, w, h):
        w = self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
        h = self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
        return (w and h)

    def set_ROI(self, ROI_x: Tuple[int,int], ROIexposure_y: Tuple[int,int]):
        raise NotImplementedError("didn't get round to this")

    def fetch_frame(self):
        frame = self.cap.read()
        if self.ROI_x:
            frame = frame[:, self.ROI_x[0]:self.ROI_x[1]]
        return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    def startCam(self):
        if not self.cap.isOpened():
            raise IOError("camera is not open. Create new camera instance to re-init")

    def stop(self):
        pass #openCV VideoRecorder doesn't need extra steps apart from release
    def release(self):
        self.cap.release()


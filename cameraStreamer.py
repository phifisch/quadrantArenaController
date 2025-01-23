import cv2
# import matplotlib.pyplot as plt
import platform
from datetime import datetime
import os

__all__ = ['initCamera', 'start_recording']

recordings_dir = '/home/linlab/Documents/quadrantArena/data'

# def initCamera(*_, **kwargs):
def initCamera():
    if platform.system()=='Linux':
        # cameraNo = kwargs.get('cameraNo',0)
        cameraNo = 0 # setting for lab computer
        cap = cv2.VideoCapture(cameraNo)
    else:
        cameraNo = kwargs.get('cameraNo',1) #just guess the number for now, on my computer it is 1 (because 0 is webcam)
        cap = cv2.VideoCapture(cameraNo, cv2.CAP_DSHOW) #directShow backend needed instead of default
    if not cap.isOpened():
        print("Error opening camera. Check camera connection and port (e.g. by dmesg | tail).")
        raise ValueError(
            f"Error opening camera channel {cameraNo}. Check camera connection and port.")
    return cap


def start_recording(cap: cv2.VideoCapture):
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    # cap = initCamera()

    # create a VideoWriter object (out) to save the video.
    # We specify the output file path, the codec to use (mp4v),
    # the frames per second, and the frame size (both obtained from the video capture object).
    out = cv2.VideoWriter(
        os.path.join(recordings_dir, f'{timestamp}_ELPcam_arena_recording.mp4'),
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


if __name__=='__main__':
    cap = initCamera()
    start_recording(cap)
import cv2
import matplotlib.pyplot as plt
import platform

if platform.system()=='Linux':
    cameraNo = 0
    cap = cv2.VideoCapture(cameraNo)
else:
    cameraNo = 1 #just guess the number for now, on my computer it is 1 (because 0 is webcam)
    cap = cv2.VideoCapture(cameraNo, cv2.CAP_DSHOW) #directShow backend needed instead of default

# little test
ret,frame = cap.read()
f,ax=plt.subplots()
if ret:
	ax.imshow(frame)
else:
    cap.release()
    raise Exception('no frame read from camera')

while cap.isOpened():
    # read and show
    ret,frame = cap.read()
    cv2.imshow('ELPcam', frame)
    
    if cv2.waitKey(1) & 0xFF == ord('q'): #checks whether q has been hit
        break
cap.release()
cv2.destroyAllWindows()

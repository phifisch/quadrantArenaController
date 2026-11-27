#!/home/linlab/pyEnvs/rgbArena/bin/python

import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
# from dataclasses import dataclass, field
import threading
import time
from datetime import datetime
from cameraStreamer import *
from random import shuffle
import logging
from ArenaCommander import ArenaCommander
from ExperimentController import *
from TempHumidLogger import TempHumidLogger
from PeltierController import PeltierController
import os
import queue # Import the queue module
import traceback
from PIL import Image, ImageTk
from numpy import zeros
from numpy import random



class ExperimentApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Experiment Control")

        # --- New: Create Menu Bar ---
        self.menubar = tk.Menu(self.root)
        self.root.config(menu=self.menubar)        
        file_menu = tk.Menu(self.menubar, tearoff=0)
        self.menubar.add_cascade(label="File", menu=file_menu)
        file_menu.add_command(label="Set Storage Location...", command=self._browse_directory)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.root.quit)

        extra_menu = tk.Menu(self.menubar, tearoff=0)
        self.menubar.add_cascade(label="Extras", menu=extra_menu)
        extra_menu.add_command(label="Watch camera feed", command=self._begin_camera_feed)
        extra_menu.add_command(label="set/monitor temperature", command=self._begin_temperature_control)
        extra_menu.add_command(label="select camera by serial number", command=self._set_camera_serialno)
        # extra_menu.add_separator()
        # --- End of Menu Bar ---

        self.experiment_thread = None
        self.abort_flag = threading.Event() # Used to signal the experiment thread to stop
        self.progress_queue = None # Will be created in _start_experiment
        self._enable_camera_stream = False
        self._experiment_running = False
        self._error_happened = False # not important, but makes user dialogs more precise

        # --- Style for Validation ---
        # Configure a new style "Error.TEntry" that has a light red background
        self.style = ttk.Style()
        self.style.configure("Error.TEntry", fieldbackground="#FFCCCC")

        # --- Tkinter String Variables ---
        # These will be linked to the entry widgets
        self.n_repeats_var = tk.StringVar(value="1")
        self.intensities_var = tk.StringVar(value="0.0")
        self.pulse_durations_var = tk.StringVar(value="30.0")
        self.pause_durations_var = tk.StringVar(value="30.0")
        self.arena_patterns_var = tk.StringVar(value="1010, 0101")
        self.background_ir_var = tk.StringVar(value="20.")
        self.total_time_var = tk.StringVar(value="Total Est. Time: 00:00:00")
        self.exposure_us_var = tk.StringVar(value="1450.")
        self.camera_gamma_var = tk.StringVar(value="1.")

        # Add traces: self._on_param_change will be called on any "write" operation
        self.n_repeats_var.trace_add("write", self._on_param_change)
        self.intensities_var.trace_add("write", self._on_param_change)
        self.pulse_durations_var.trace_add("write", self._on_param_change)
        self.pause_durations_var.trace_add("write", self._on_param_change)
        self.arena_patterns_var.trace_add("write", self._on_param_change)
        self.reorder_method_var = tk.StringVar(value="None")
        self.background_ir_var.trace_add("write", self._on_param_change) # Also validate this one
        self.exposure_us_var.trace_add("write", self._on_param_change) # Also validate this one
        self.camera_gamma_var.trace_add("write", self._on_param_change) # Also validate this one

        self.storage_location_var = tk.StringVar(value="/media/linlab/dataDrive/quadrantArena/data")

        self._create_main_widgets()
        self._layout_main_widgets()

        self.experiment_parameters = StimulationParams() # initiate empty
        self.cameraParams = {} # this one empty too, to allow default arguments in camera class when left empty

        # Run the validation/calculation once at startup
        self._on_param_change()

    def _create_main_widgets(self):
        # --- Left Panel: Settings ---
        self.settings_frame = ttk.LabelFrame(self.root, text="Experiment Settings")

        # N repeats
        ttk.Label(self.settings_frame, text="N repeats:").grid(row=0, column=0, sticky="w", padx=5, pady=2)
        self.n_repeats_entry = ttk.Entry(self.settings_frame, textvariable=self.n_repeats_var)

        # Intensities
        ttk.Label(self.settings_frame, text="Intensities (comma-separated):").grid(row=1, column=0, sticky="w", padx=5, pady=2)
        self.intensities_entry = ttk.Entry(self.settings_frame, textvariable=self.intensities_var)

        # Pulse durations
        ttk.Label(self.settings_frame, text="Pulse durations:").grid(row=2, column=0, sticky="w", padx=5, pady=2)
        self.pulse_durations_entry = ttk.Entry(self.settings_frame, textvariable=self.pulse_durations_var)

        # Pause durations
        ttk.Label(self.settings_frame, text="Pause durations:").grid(row=3, column=0, sticky="w", padx=5, pady=2)
        self.pause_durations_entry = ttk.Entry(self.settings_frame, textvariable=self.pause_durations_var)

        # --- New: Reorder method ---
        ttk.Label(self.settings_frame, text="Reorder method:").grid(row=4, column=0, sticky="w", padx=5, pady=2)
        self.reorder_method_var = tk.StringVar(value="None")
        self.reorder_method_combo = ttk.Combobox(
            self.settings_frame,
            textvariable=self.reorder_method_var,
            values=["None (as listed)", "Invert (Up-Down)", "Shuffle"],
            state="readonly"  # User can't type a custom value
        )

        # --- add: arena patterns
        ttk.Label(self.settings_frame, text="arena patterns (e.g. 1010) (comma-separated):").grid(row=5, column=0, sticky="w", padx=5, pady=2)
        self.patterns_entry = ttk.Entry(self.settings_frame, textvariable=self.arena_patterns_var)


        # Background IR %
        ttk.Label(self.settings_frame, text="Background IR %:").grid(row=6, column=0, sticky="w", padx=5, pady=2)
        self.background_ir_entry = ttk.Entry(self.settings_frame, textvariable=self.background_ir_var)

        # --- Total Time Label ---
        self.total_time_label = ttk.Label(self.settings_frame, textvariable=self.total_time_var,
                                          font=('TkDefaultFont', 9, 'italic'), foreground="blue").grid(row=7, column=0, sticky="w", padx=5, pady=4)
        # button for setting IR live        
        self.update_IR_button = ttk.Button(self.settings_frame, text='set IR now', command=self._set_IR_intensity)
        # Camera exposure in micorseconds
        ttk.Label(self.settings_frame, text="camera exposure [µs]: ").grid(row=8, column=0, sticky="w", padx=5, pady=2)
        self.exposure_us_entry = ttk.Entry(self.settings_frame, textvariable=self.exposure_us_var)
        # camera acquisition gamma value
        ttk.Label(self.settings_frame, text="camera gamma: ").grid(row=9, column=0, sticky="w", padx=5, pady=2)
        self.camera_gamma_entry = ttk.Entry(self.settings_frame, textvariable=self.camera_gamma_var)

        # --- Right Panel: Progress ---
        self.progress_frame = ttk.LabelFrame(self.root, text="Progress Status")
        self.progress_var = tk.StringVar(value="Progress: N/A")
        self.time_var = tk.StringVar(value="Time: 00:00:00")
        self._start_time = datetime.now()
        self.repeat_no_var = tk.StringVar(value="Repeat no: 0/0")
        self.light_intensity_var = tk.StringVar(value="light intensity: N/A")
        self.pulse_dur_var = tk.StringVar(value="pulse duration: N/A")
        self.pause_dur_var = tk.StringVar(value="pause duration: N/A")
        self.lightStatus_var = tk.StringVar(value="light stimulus pending")

        ttk.Label(self.progress_frame, textvariable=self.progress_var).grid(row=0, column=0, sticky="w", padx=5, pady=2)
        ttk.Label(self.progress_frame, textvariable=self.time_var).grid(row=1, column=0, sticky="w", padx=5, pady=2)
        ttk.Label(self.progress_frame, textvariable=self.repeat_no_var).grid(row=2, column=0, sticky="w", padx=5, pady=2)
        ttk.Label(self.progress_frame, textvariable=self.light_intensity_var).grid(row=3, column=0, sticky="w", padx=5, pady=2)
        ttk.Label(self.progress_frame, textvariable=self.pulse_dur_var).grid(row=4, column=0, sticky="w", padx=5, pady=2)
        ttk.Label(self.progress_frame, textvariable=self.pause_dur_var).grid(row=5, column=0, sticky="w", padx=5, pady=2)
        ttk.Label(self.progress_frame, textvariable=self.lightStatus_var).grid(row=6, column=0, sticky="w", padx=5, pady=2)

        # --- Control Buttons ---
        self.start_button = ttk.Button(self.root, text="Start", command=self._start_experiment)
        self.abort_button = ttk.Button(self.root, text="Abort", command=self._abort_experiment, state=tk.DISABLED)


    def _layout_main_widgets(self):
        self.settings_frame.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
        for i, widget in enumerate([self.n_repeats_entry, self.intensities_entry,
                                    self.pulse_durations_entry, self.pause_durations_entry,
                                    self.reorder_method_combo, self.patterns_entry, self.background_ir_entry ]):
            widget.grid(row=i, column=1, sticky="ew", padx=5, pady=2)
        self.update_IR_button.grid(row=i+1, column=1, sticky = 'w', padx=40, pady=2)
        self.exposure_us_entry.grid(row=i+2, column=1, sticky="ew", padx=5, pady=2)
        self.camera_gamma_entry.grid(row=i+3, column=1, sticky="ew", padx=5, pady=2)

        self.settings_frame.columnconfigure(1, weight=1) # Make entry fields expand

        self.progress_frame.grid(row=0, column=1, padx=10, pady=10, sticky="nsew")
        self.progress_frame.columnconfigure(0, weight=1) # Make progress labels expand

        self.start_button.grid(row=1, column=0, padx=10, pady=10)
        self.abort_button.grid(row=1, column=1, padx=10, pady=10)

        self.root.columnconfigure(0, weight=1)
        self.root.columnconfigure(1, weight=1)
        self.root.rowconfigure(0, weight=1)

    def _verify_str_is_valid_list(self, paramstr: str) -> True:
        return (not bool(len(paramstr.strip(' 0123456789.,[]'))))

    def _verify_arena_pattern_str_list(self, paramstr: str) -> True :
        return (not bool(len(paramstr.strip(' 01,[]'))))
    
    def _format_seconds_to_hms(self, total_seconds):
        """Helper to format seconds into HH:MM:SS string."""
        h = int(total_seconds // 3600)
        m = int((total_seconds % 3600) // 60)
        s = int(total_seconds % 60)
        return f"{h:02}:{m:02}:{s:02}"

    def _on_param_change(self, *args):
        """Called every time a character is typed in the traced entry fields."""
        all_valid = True
        
        # --- Validate N repeats ---
        try:
            n_repeats = int(self.n_repeats_var.get())
            if n_repeats <= 0: raise ValueError("Must be > 0")
            self.n_repeats_entry.config(style="TEntry") # Reset to default style
        except (ValueError, TypeError):
            self.n_repeats_entry.config(style="Error.TEntry") # Apply error style
            all_valid = False
            n_repeats = 0
        except Exception as e:
            self.catch_report_all_exceptions(e)

        # --- Validate Intensities ---
        try:
            intensities_str = self.intensities_var.get()
            if not self._verify_str_is_valid_list(intensities_str):
                raise ValueError('Intensities have wrong format! Use only numbers (w/wo decimal point) and commas')
            intensities = [float(x.strip()) for x in intensities_str.split(',') if x.strip()]
            if not intensities: 
                raise ValueError('Intensities can not be empty')
            else: 
                n_intensities = len(intensities)
            if any([i < 0 for i in intensities]): 
                raise ValueError("Negative values not allowed")
            self.intensities_entry.config(style="TEntry")
        except (ValueError, TypeError):
            self.intensities_entry.config(style="Error.TEntry")
            all_valid = False
            n_intensities = 0
        except Exception as e:
            self.catch_report_all_exceptions(e)

        # --- Validate Pulse durations ---
        try:
            pulse_durations = self.pulse_durations_var.get()
            if not self._verify_str_is_valid_list(pulse_durations):
                raise ValueError('Puase durations have wrong format! Use only numbers (w/wo decimal point) and commas')
            pulse_durations = [float(x.strip()) for x in pulse_durations.split(',') if x.strip()]
            if not pulse_durations: 
                raise ValueError('Pulse duration can not be empty')
            if any([i < 0 for i in pulse_durations]): 
                raise ValueError("Negative values not allowed")
            self.pulse_durations_entry.config(style="TEntry")
        except (ValueError, TypeError):
            self.pulse_durations_entry.config(style="Error.TEntry")
            all_valid = False
            pulse_dur = 0.0
        except Exception as e:
            self.catch_report_all_exceptions(e)

        # --- Validate Pause durations ---
        try:
            pause_durations = self.pause_durations_var.get()
            if not self._verify_str_is_valid_list(pause_durations):
                raise ValueError('Pauses have wrong format! Use only numbers (w/wo decimal point) and commas')
            pause_durations = [float(x.strip()) for x in pause_durations.split(',') if x.strip()]
            if not pause_durations: 
                raise ValueError('Pauses can not be empty')
            if any([i < 0 for i in pause_durations]): 
                raise ValueError("Negative values not allowed")
            self.pause_durations_entry.config(style="TEntry")
        except (ValueError, TypeError):
            self.pause_durations_entry.config(style="Error.TEntry")
            all_valid = False
            pause_dur = 0.0
        except Exception as e:
            self.catch_report_all_exceptions(e)

        # --- validate arena patterns
        try:
            patterns_str = self.arena_patterns_var.get()
            if not self._verify_arena_pattern_str_list(patterns_str):
                raise ValueError('Arena patterns have wrong format! Use only 1s, 0s and commas')
            patterns = [x.strip() for x in patterns_str.split(',') if x.strip(' []')]
            if not patterns:
                raise ValueError('Quadrant patterns can not be empty')
            elif any([len(p)!=4 for p in patterns]):
                raise ValueError('All patterns should be 4 characters long')
            self.patterns_entry.config(style="TEntry")
        except (ValueError, TypeError):
            self.patterns_entry.config(style="Error.TEntry")
            all_valid = False
        except Exception as e:
            self.catch_report_all_exceptions(e)

        # --- Validate Background IR % ---
        try:
            bg_ir = float(self.background_ir_var.get())
            if not (0 <= bg_ir <= 100): raise ValueError("Must be 0-100")
            self.background_ir_entry.config(style="TEntry")
        except (ValueError, TypeError):
            self.background_ir_entry.config(style="Error.TEntry")
            all_valid = False
        except Exception as e:
            self.catch_report_all_exceptions(e)

        # --- Update Time Label and Start Button State ---
        if not all_valid:
            self.total_time_var.set("Total Est. Time: Invalid Input")
            self.start_button.config(state=tk.DISABLED)
            return

        # validate camera exposure
        try:
            exp_us = float(self.exposure_us_var.get())
            if exp_us <= 0.:   raise ValueError('exposure must be >0')
            self.exposure_us_entry.config(style="TEntry")
            self.cameraParams['exposure'] = exp_us
        except (ValueError, TypeError):
            self.exposure_us_entry.config(style="Error.TEntry")
            # all_valid = False  # allow starting without this, so it takes the defalt value
            del self.cameraParams['exposure'] # when entry is missing, default is used in camera class
        except Exception as e:
            self.catch_report_all_exceptions(e)
        
        #vallidate camera gamma value
        try:
            cam_gam = float(self.camera_gamma_var.get())
            if cam_gam <= 0.:   raise ValueError('gamma must be >0')
            self.camera_gamma_entry.config(style="TEntry")
            self.cameraParams['gamma'] = cam_gam
        except (ValueError, TypeError):
            self.camera_gamma_entry.config(style="Error.TEntry") 
            # all_valid = False # allow starting without this, so it takes the defalt value
            del self.cameraParams['gamma'] # when entry is missing, default is used in camera class
        except Exception as e:
            self.catch_report_all_exceptions(e)
        
        reorder_method = self.reorder_method_var.get()
        if reorder_method.startswith('None'):
            reorder_method = None
        elif reorder_method.lower().startswith('invert'):
            reorder_method = Inverter(len(intensities))
        elif reorder_method.lower().startswith('shuffle'):
            reorder_method = Shuffler(len(intensities))

        # If we get here, all inputs are valid
        if not self._experiment_running:
            self.start_button.config(state=tk.NORMAL)
        self.experiment_parameters.nRepeats = n_repeats
        self.experiment_parameters.intensities = intensities
        self.experiment_parameters.pulseDuration = pulse_durations if len(pulse_durations)>1 else pulse_durations[0]
        self.experiment_parameters.pauseDuration = pause_durations if len(pause_durations)>1 else pause_durations[0]
        self.experiment_parameters.orderingFunction = reorder_method
        self.experiment_parameters.quadrant_patterns = patterns

        # --- Perform Calculation ---
        # total_stimulations = n_repeats * n_intensities
        # if total_stimulations == 0:
        #     total_seconds = 0
        # else:
        #     time_per_stim = pulse_dur + pause_dur
        #     # Total time is (stimulations * time_per) minus the *last* pause
        #     total_seconds = (total_stimulations * time_per_stim) - pause_dur
        #     if total_seconds < 0: total_seconds = 0 # Handle edge case of 1 stim
        total_seconds = 2 * self.experiment_parameters.estimate_duration()
        time_str = self._format_seconds_to_hms(total_seconds)
        self.total_time_var.set(f"Total Est. Time: {time_str}")

    def _parse_input(self):
        """Parses input from entry fields and returns an ExperParams object."""
        pass # we've already validated the input and updated the StimulusParameters instance
        '''try:
            n_repeats = int(self.n_repeats_entry.get())
            if n_repeats <= 0:
                raise ValueError("N repeats must be a positive integer.")

            intensities_str = self.intensities_entry.get().strip('[]')
            if self._verify_str_is_valid_list(intensities_str)
                raise ValueError('Intensities have wrong format! Use only numbers (w/wo decimal point) and commas')
            intensities = [float(x.strip()) for x in intensities_str.split(',') if x.strip()]
            if not intensities: # Ensure there's at least one intensity if the field isn't empty
                raise ValueError('Intensities can not be empty')
            if any([i < 0 for i in intensities]):
                raise ValueError("Intensities cannot be negative.")

            # pulse_durations = float(self.pulse_durations_entry.get())
            pulse_durations = self.intensities_entry.get().strip('[]')
            if self._verify_str_is_valid_list(pulse_durations)
                raise ValueError('Pulse durations have wrong format! Use only numbers (w/wo decimal point) and commas')
            pulse_durations = [float(x.strip()) for x in pulse_durations.split(',') if x.strip()]
            if not pulse_durations: # Ensure there's at least one intensity if the field isn't empty
                raise ValueError('Pulse durations can not be empty')
            if any([i < 0 for i in pulse_durations]):
                raise ValueError("Pulse durations cannot be negative.")


            pause_durations = float(self.pause_durations_entry.get())
            pause_durations = self.intensities_entry.get().strip('[]')
            if self._verify_str_is_valid_list(pause_durations)
                raise ValueError('Pulse durations have wrong format! Use only numbers (w/wo decimal point) and commas')
            pause_durations = [float(x.strip()) for x in pause_durations.split(',') if x.strip()]
            if not pause_durations: # Ensure there's at least one intensity if the field isn't empty
                raise ValueError('Pulse durations can not be empty')
            if any([i < 0 for i in pause_durations]):
                raise ValueError("Pulse durations cannot be negative.")

            background_ir_percent = float(self.background_ir_entry.get())

            if not (0 <= background_ir_percent <= 100):
                raise ValueError("Background IR % must be between 0 and 100.")

            return ExperParams(n_repeats, intensities, pulse_durations, pause_durations, background_ir_percent)
        except ValueError as e:
            messagebox.showerror("Input Error", f"Invalid input: {e}")
            return None
        except Exception as e:
            messagebox.showerror("Error", f"An unexpected error occurred: {e}")
            return None
        '''

    def _browse_directory(self):
        """Opens a dialog to choose a storage directory."""
        directory = filedialog.askdirectory(title="Select Storage Location", 
                                            initialdir='/media/linlab/dataDrive/quadrantArena/data')
        if directory: # User selected a directory and didn't cancel
            self.storage_location_var.set(directory)

    def _set_camera_serialno(self):
        """from a menu point, let's pop up a window where user can type the serial number of camera he wants to use. 
        User can go look up serial numbers in SpinView program instead of implementing a list of possibilities (not trivial)"""
        # simpledialog.askstring creates a clean, native pop-up input box
        serialNo = simpledialog.askstring(
            "Camera Settings", 
            "Enter Camera Serial Number (leave empty for default):", 
            parent=self.root
        )   
        # if serialNo: # no need to check, leave empty to use a default
        # self.camera_serial = serial.strip()
        self.cameraParams['serial_number'] = serialNo.strip()
        print(f"Camera serial number set to: {self.cameraParams['serial_number']}")

    def _begin_camera_feed(self):
        self._enable_camera_stream = True
        # self._camera_buffer = queue.Queue(maxsize=5)
        self._camera_buffer = queue.Queue(maxsize=0)
        self._camera_feed_window = tk.Toplevel(self.root)
        self._camera_feed_window.protocol("WM_DELETE_WINDOW", self._stop_camera_feed)
        self._camera_feed_window.title = 'Live camera feed'
        # self._camera_feed_window.geometry('1440x1080')
        self._camera_feed_window.geometry('1080x1440')
        self._camera_feed = tk.Canvas(self._camera_feed_window)
        self._camera_feed.pack(fill=tk.BOTH, expand=True) # tk.Canvas defaults to small size (around 380x260 px); canvas in window is likely tiny white square at top
        # emptyImg = ImageTk.PhotoImage(image=Image.fromarray(zeros((1440,1080))))
        emptyImg = ImageTk.PhotoImage(image=Image.fromarray(random.random((1440,1080))))
        self._camera_img = self._camera_feed.create_image(0,0, image=emptyImg, anchor='nw') # anchor mean the part of image that is anchored at point (0,0). Defaults to center of image
        self._camera_feed.image = emptyImg
        if hasattr(self, 'videoRecorder'):
            self.videoRecorder.enable_relaying_frames(self._camera_buffer, 4)
            self.root.after(10, self._update_camera_feed)

    def _stop_camera_feed(self):
        self._enable_camera_stream = False
        if hasattr(self, 'videoRecorder'):
            self.videoRecorder.disable_relaying_frames()
        # self._camera_buffer = None
        self._camera_feed_window.destroy()

    def _update_camera_feed(self):
        # while self._enable_camera_stream:
        # print("updating camera")
        if not self._enable_camera_stream:
            return
        if not self._experiment_running:
            self._camera_feed.create_text(160, 120, text="Experiment Ended", fill="red", font=("Arial", 16))
            return
        try:
            # print("receiving frame", self._camera_buffer.qsize())
            frame = self._camera_buffer.get_nowait()
            # print(frame.mean())
            new_image = Image.fromarray(frame)
            new_image = ImageTk.PhotoImage(new_image)
            self._camera_feed.itemconfig(self._camera_img, image=new_image)
            self._camera_feed.image = new_image
        except (queue.Empty, AttributeError):
            pass
        except Exception as e:
            print('exception here')
            self.catch_report_all_exceptions(e)
        finally:
            self.root.after(12, self._update_camera_feed)


    def _start_experiment(self):
        # params = self._parse_input()
        # if params is None:
        #     return
        params = self.experiment_parameters
        print(params)
        if not str(params): # no parameters inside
            return

        if self.experiment_thread and self.experiment_thread.is_alive():
            messagebox.showinfo("Info", "Experiment is already running.")
            return

        self.start_button.config(state=tk.DISABLED)
        self.abort_button.config(state=tk.NORMAL)
        self.abort_flag.clear() # Clear the abort flag for a new run
        self.progress_queue = queue.Queue() # Create the queue

        # Reset progress display
        self.progress_var.set("Progress: Starting...")
        self.time_var.set("Time: 00:00:00")
        self.repeat_no_var.set(f"Repeat no: 0/{params.nRepeats}")
        # self.pulse_dur_var = tk.StringVar(value="pulse duration: N/A")
        # self.pause_dur_var = tk.StringVar(value="pause duration: N/A")
        self.lightStatus_var = tk.StringVar(value="light stimulus pending")        # self.prev_stim_var.set("Prev stim: N/A")
        # self.next_stim_var.set("Next stim: N/A")

        # Start the experiment in a new thread
        self.experiment_thread = threading.Thread(target=self._run_experiment, args=(params,), daemon=True)
        self.experiment_thread.start()

        # store the current time for displaying elapsed time in GUI
        self._start_time = datetime.now()

        self.root.after(100, self._monitor_queue)


    def _run_experiment(self, params: StimulationParams):
        # recordings_dir = '/media/linlab/dataDrive/quadrantArena/data'
        recordings_dir = self.storage_location_var.get()
        self._experiment_running = True

        try:
            change_camera_recordings_dir(recordings_dir)
            self.videoRecorder = VideoRecorder( **self.cameraParams )
            if self._enable_camera_stream:
                self.videoRecorder.enable_relaying_frames(self._camera_buffer, 4)
                # self._begin_camera_feed()
                # self.camera_feed_thread = threading.Thread(target=self._update_camera_feed, daemon=True) # daemon or not?
                # self.camera_feed_thread.start()
                self.root.after(20,self._update_camera_feed)
            
            # logging.basicConfig(filename=os.path.splitext(self.videoRecorder.out_filename)[0]+'.log', level=logging.INFO)
            setup_logging(os.path.splitext(self.videoRecorder.out_filename)[0]+'.log')
            
            try:
                self.envLogger
                # self.envLogger.logger = logging.getLogger()
                if not hasattr(self, 'env_measurement_queue'):
                    self.env_measurement_queue = queue.Queue(4) # make and pass a new queue
                    self.envLogger.add_messaging_queue(self.env_measurement_queue)
                # self.env_measurement_queue = queue.Queue(4) # make and pass a new queue
                # self.envLogger.messaging_queue = self.env_measurement_queue
            except AttributeError:
                self.env_measurement_queue = queue.Queue(4) # make and pass a new queue
                self.envLogger = TempHumidLogger(MCU_type='XIAO_RP2040', messaging_queue=self.env_measurement_queue)
            self.envLogger.startLogging()

            self.videoRecorder.start_recording()
            # self.videoRecorder.enable_logging() # too many log entries are confusing and bloating, uncomment when needed

            # self.experCtrl = ExperimentController(self.experiment_parameters)
            self.root.after(200, self._monitor_queue)
            self.experCtrl = ExperimentController(self.experiment_parameters, self.abort_flag, self.progress_queue )
            self.experCtrl.run()
        
        except Exception as e: # catch all, just for reporting and cleanup
            self._experiment_running = False
            self.catch_report_all_exceptions(e)
        # finally:
        #     if hasattr(self, "envLogger"):
        #         self.envLogger.stopLogging()
        #         self.env_measurement_queue.empty()


    def _set_IR_intensity(self):
        IRvalue = float( self.background_ir_var.get() )
        ac = ArenaCommander()
        try:
            ac.open()
            ac.reset()
            ac.ir(IRvalue)
        except Exception as er:
            raise er
        finally:
            ac.close()

    def _monitor_queue(self):
        """
        Check the queue for messages from the ExperimentController thread.
        This runs on the main GUI thread.
        """
        currTime = datetime.now() - self._start_time
        self.time_var.set("Time: "+ str(currTime).split('.')[0])
        try:
            # Get all messages currently in the queue
            # while True:
            msg = self.progress_queue.get_nowait()
            # if msg:
            #     print(msg)
            # Process the message
            if msg['type'] == 'progress':
                self.progress_var.set(msg['value'])
            elif msg['type'] == 'repeat':
                self.repeat_no_var.set("Repeat no: " + msg['value'])
            elif msg['type'] == 'intensity':
                self.light_intensity_var.set(f"light intensity: {msg['value']}%")
            elif msg['type'] == 'light':
                self.lightStatus_var.set(msg['value'])
            elif msg['type'] == 'pulse':
                self.pulse_dur_var.set("pulse duration: " + msg['value']+ 's')
            elif msg['type'] == 'pause':
                self.pause_dur_var.set("pause duration: " + msg['value']+ 's')
            elif msg['type'] == 'error': # not in use thus far
                print("error found here")
                messagebox.showerror("Experiment Error", msg['value'])
                self._experiment_finished(aborted=True)
                return # Stop polling                
            elif msg['type'] == 'status':
                if msg['value'] == 'running':
                    self.progress_var.set(msg['value'])
                elif msg['value'] == 'finished':
                    self.progress_var.set("Progress: " + msg['value'])
                    self._experiment_finished()
                    return # Stop polling
                elif msg['value'] == 'aborted':
                    # aborted by user or because of error
                    if self._error_happened or (not self.abort_flag.is_set()):
                        self.root.after(0, messagebox.showerror, "Experiment Error", f"An error occurred during experiment")
                    self._experiment_finished()
                    return # Stop polling
            # time.sleep(0.25)
        except queue.Empty:
            # If the queue is empty, do nothing and check again later
            pass
        except Exception as e: # report everything else
            self.catch_report_all_exceptions(e)
        # Reschedule this function to run again
        finally:
            # if not self._experiment_running: # ? wrong logic?
            if self._experiment_running:
                self.root.after(100, self._monitor_queue)


    def _run_experiment_simulated(self, params: StimulationParams):
        """Simulates an experiment run."""
        start_time = time.monotonic()
        total_stimulations = params.nRepeats * len(params.intensities)
        stim_count = 0
        prev_stim_intensity = "N/A"
        self._experiment_running = True
        # catch all Exceptions that might occur while running experiment.
        # This is a catch-all, because a lot of external code can go wrong, especially the camera
        try:
            for repeat_idx in range(params.nRepeats):
                if self.abort_flag.is_set():
                    break # Abort if flag is set

                for stim_idx, intensity in enumerate(params.intensities):
                    if self.abort_flag.is_set():
                        break # Abort if flag is set

                    current_stim_time = time.monotonic() - start_time
                    elapsed_h = int(current_stim_time // 3600)
                    elapsed_m = int((current_stim_time % 3600) // 60)
                    elapsed_s = int(current_stim_time % 60)
                    time_str = f"{elapsed_h:02}:{elapsed_m:02}:{elapsed_s:02}"

                    stim_count += 1
                    progress_percent = (stim_count / total_stimulations) * 100

                    # Determine next stimulation for display
                    next_stim_intensity = "N/A"
                    if repeat_idx < params.nRepeats - 1 or stim_idx < len(params.intensities) - 1:
                        if stim_idx < len(params.intensities) - 1:
                            next_stim_intensity = f"{params.intensities[stim_idx + 1]:.1f}"
                        else: # Next repeat
                            next_stim_intensity = f"{params.intensities[0]:.1f}"


                    self.root.after(0, self._update_progress_gui,
                                    f"Progress: {progress_percent:.1f}% ({stim_count}/{total_stimulations})",
                                    time_str,
                                    f"Repeat no: {repeat_idx + 1}/{params.nRepeats}",
                                    f"Prev stim: {prev_stim_intensity}",
                                    f"Next stim: {next_stim_intensity}")

                    print(f"Executing: Repeat {repeat_idx+1}, Intensity {intensity}, Pulse Duration {params.pulse_durations}")
                    # Simulate pulse duration
                    time.sleep(params.pulse_durations) # This would be where you trigger hardware

                    prev_stim_intensity = f"{intensity:.1f}"

                    if self.abort_flag.is_set():
                        break # Abort if flag is set

                    # Simulate pause duration, but only if not the very last stimulation
                    if not (repeat_idx == params.nRepeats - 1 and stim_idx == len(params.intensities) - 1):
                         time.sleep(params.pause_durations) # This would be where you have a pause between stims

        except Exception as e:
            self.root.after(0, messagebox.showerror, "Experiment Error", f"An error occurred during experiment: {e}")
        finally:
            self.root.after(0, self._experiment_finished)
            if self.abort_flag.is_set():
                print("Experiment aborted.")
            else:
                print("Experiment finished.")

    def _update_progress_gui(self, progress, time_str, repeat_no, prev_stim, next_stim):
        """Updates the GUI progress indicators. Called from the experiment thread via after()."""
        self.progress_var.set(progress)
        self.time_var.set(f"Time: {time_str}")
        self.repeat_no_var.set(repeat_no)
        self.prev_stim_var.set(prev_stim)
        self.next_stim_var.set(next_stim)

    def _abort_experiment(self):
        """Sets the abort flag to stop the experiment thread."""
        if messagebox.askyesno("Abort Experiment", "Are you sure you want to abort the experiment?"):
            self.abort_flag.set()
        

    # The _experiment_finished will be called by the thread when it naturally exits.
    # We can disable buttons immediately if desired, but waiting for the thread to
    # properly clean up is generally safer.
    def _experiment_finished(self):
        """Called when the experiment thread has completed or been aborted."""
        print("experiment has finished")
        # guard against case when user has never started experiment
        self._enable_camera_stream = False
        self._experiment_running = False
        if hasattr(self, 'videoRecorder'):
            time.sleep(2)
            self.videoRecorder.stop_recording()
        if hasattr(self, 'envLogger'):
            self.envLogger.stopLogging()
            self.env_measurement_queue.empty()
            # clean up the file permissions (because camera needs sudo)
            # -> not needed anymore after adjusting user group settings
            # os.chown(self.videoRecorder.out_filename, 1000, 1000)
            # try:
            #     os.chown(os.path.splitext(self.videoRecorder.out_filename)[0]+'.log', 1000, 1000)
            # except FileNotFoundError: # problem with logging when doing more than one experiment in a row for now
            #     pass
        self.start_button.config(state=tk.NORMAL)
        self.abort_button.config(state=tk.DISABLED)
        # self.progress_queue = None # 
        
        if not self.abort_flag.is_set(): # If not aborted, it finished normally
            self.progress_var.set("Progress: Complete")
            messagebox.showinfo("Experiment", "Experiment finished successfully!")
        elif self._error_happened:
            self.progress_var.set("Progress: Error")
            print("Stopped because of error!")
        else:
            self.progress_var.set("Progress: Aborted")
            messagebox.showinfo("Experiment", "Experiment aborted by user.")


    def catch_report_all_exceptions(self, *args):
        self.abort_flag.set()
        self._error_happened = True
        err = traceback.format_exception(*args)
        print(err)
        self._experiment_finished()
        # self.custom_error_messagebox(*args)
        self.custom_error_messagebox(*args)
        # messagebox.showerror('Exception',err) # too small for complex error tracebacks

    def custom_error_messagebox(self, err, windowsize='800x600'):
        win = tk.Toplevel()
        win.title('ERROR')
        win.geometry(windowsize)        
        try: # verify 'err' is the actual exception object
            err_list= traceback.format_exception(err)
            err_text = "\n".join(err_list)
        except AttributeError:
            # Fallback if err doesn't have traceback info (e.g. it's just a string)
            err_text = str(err)

        # use a Text widget for large content (Message is often too rigid)
        # Text widget allows scrollbars
        # err_mess = tk.Message(win, text=err_text)
        err_mess = tk.Text(win, wrap="word", padx=10, pady=10)
        err_mess.insert("1.0", err_text)
        err_mess.config(state="disabled") # makes it read-only
        err_mess.pack(fill="both", expand=True)
        button = tk.Button(win, text="Dismiss", command=win.destroy)
        button.pack()


    def _begin_temperature_control(self):
        # deal with hardware
        self._enable_temperature = True
        self.target_temp = tk.StringVar(value='25')
        self.target_margin = tk.StringVar(value="0.5")
        self._peltier = PeltierController( float(self.target_temp.get()), 
                                            margin=float(self.target_margin.get()),
                                            sensorInterface='aht21', 
                                            MCU_type='XIAO_RP2040')

        try:
            self.envLogger
        except AttributeError:
            self.envLogger = TempHumidLogger(MCU_type='XIAO_RP2040')

        # make the window
        self._temp_control_window = tk.Toplevel(self.root)
        self._temp_control_window.protocol("WM_DELETE_WINDOW", self._stop_temp_control)
        self._temp_control_window.title('Set and monitor temperature')
        self._temp_control_window.geometry('580x300')
        # make the widgets: a frame for controls, a frame for temperature readings
        # widgets for temperature control
        self._temp_controls_frame = ttk.LabelFrame(self._temp_control_window, text="temperature control")
        self._temp_controls_frame.pack(fill="x", padx=10, pady=5)

        self.target_temp.trace_add("write", self._on_temp_setting_change) # only check if number
        self.target_margin.trace_add("write", self._on_temp_setting_change) # only check if number
        ttk.Label(self._temp_controls_frame, text='target temperature:').grid(row=1,column=0, sticky='w', padx=5, pady=2)
        self._target_temp_entry = ttk.Entry(self._temp_controls_frame, textvariable=self.target_temp)
        self._target_temp_entry.grid(row=1, column=1, padx=5, pady=2)
        ttk.Label(self._temp_controls_frame, text='target temperature margin:').grid(row=2,column=0, sticky='w', padx=5, pady=2)
        self._temp_margin_entry = ttk.Entry(self._temp_controls_frame, textvariable=self.target_margin)
        self._temp_margin_entry.grid(row=2, column=1, padx=5, pady=2)
        # buttons: "just heat", "stop", "just cool it", "start/stop thermostat"
        self.heat_button = ttk.Button(self._temp_controls_frame, text='just heat (no limit)', command=(lambda : self._peltier.heat_up()))
        self.cool_button = ttk.Button(self._temp_controls_frame, text='just cool (no limit)', command=lambda : self._peltier.cool_down())
        self.thermostat_button = ttk.Button(self._temp_controls_frame, text='start thermostat (no limit)', command=self._start_thermostat)
        self.stop_button = ttk.Button(self._temp_controls_frame, text='stop peltier', command=self._stop_peltier)
        self.heat_button.grid(row=3, column=0, sticky='ew', pady=2, padx=5)
        self.cool_button.grid(row=3, column=1, sticky='ew', pady=2, padx=5)
        self.thermostat_button.grid(row=3, column=2, columnspan=2, sticky='ew', padx=5)
        self.stop_button.grid(row=5, column=0, columnspan=3, sticky='ew', padx=5, pady=5)

        # widget for temperature sensor readout
        
        self._current_temp_readout = tk.StringVar(value="None")
        self._current_humid_readout = tk.StringVar(value="None")
        self._temp_readout_frame = ttk.LabelFrame(self._temp_control_window, text="current temperature sensor readout")
        self._temp_readout_frame.pack(fill="x", padx=10, pady=5)
        
        ttk.Label(self._temp_readout_frame, text="current temperature read:").grid(row=0, column=0, sticky='w', padx=5, pady=2)
        self._temp_readout_label = ttk.Label(self._temp_readout_frame, textvariable=self._current_temp_readout)
        self._temp_readout_label.grid(row=0, column=1)
        ttk.Label(self._temp_readout_frame, text="current humidity read:").grid(row=1, column=0, sticky='w', padx=5, pady=2)
        self._humid_readout_label = ttk.Label(self._temp_readout_frame, textvariable=self._current_humid_readout)
        self._humid_readout_label.grid(row=1, column=1)
        self._temp_humid_extra_comments = tk.StringVar(value="") # empty space for extra comments like error reports or so
        ttk.Label(self._temp_readout_frame, textvariable=self._temp_humid_extra_comments).grid(row=2,column=2, columnspan=2)

        self.root.after(1000, self._update_temperature)


    def _stop_peltier(self):
        self._peltier.stop_thermostat()
        self._peltier.stop_peltier()

    def _start_thermostat(self):
        # assumes entries has been validated
        target_temp = float(self._target_temp_entry.get())
        target_margin = float(self._temp_margin_entry.get())
        self._peltier.set_thermostat(target_temp, target_margin)
        self._peltier.start_thermostat_MCU() # do it on MCU, reduce load on PC/USB

    def _on_temp_setting_change(self):
        """validates the values in the temperature control fields"""
        self.thermostat_button.config(state=tk.DISABLED)
        # validate temperature
        try:
            temp = float(self._target_temp_entry.get())
            if temp < 10. or temp > 35:   raise ValueError("out of acceptable range")
            self._target_temp_entry.config(style="TEntry")
        except (ValueError, TypeError):
            self._target_temp_entry.config(style="Error.TEntry")
            return
        except Exception as e:
            self.catch_report_all_exceptions(e)
            return

        # validate margin
        try:
            margin = float(self._temp_margin_entry.get())
            if margin < 0.05 or margin > 10.:   raise ValueError("out of acceptable range")
            self._temp_margin_entry.config(style="TEntry")
        except (ValueError, TypeError):
            self._temp_margin_entry.config(style="Error.TEntry")
            return
        except Exception as e:
            self.catch_report_all_exceptions(e)
            return

        self.thermostat_button.config(state=tk.NORMAL)        
        
        
    def _stop_temp_control(self):
        # Show a confirmation popup
        # 'parent' ensures the popup appears over the temp window, not the main window
        should_close = messagebox.askokcancel(
            title="Stop Temperature Control?", 
            message="Closing this window will turn off the heater/cooler and stop temperature regulation.\n\nAre you sure you want to proceed?",
            parent=self._temp_control_window )
        if should_close:
            # Only run shutdown logic if user clicked "OK"
            self._enable_temperature = False
            self._stop_peltier()
            self._temp_control_window.destroy()
        else:
            # If user clicked "Cancel", do nothing and return.
            # The window stays open and the thermostat keeps running.
            return

    def _update_temperature(self):
        if self._enable_temperature:
            try:
                if self.env_measurement_queue and (self.eenv_measurement_queue.qsize() > 0):
                    temp, humid = self.env_measurement_queue.get_nowait()['value']
                else:
                    temp, humid = self.envLogger.get_temp_humid()
            except: # catch all to avoid getting hung up here
                temp, humid = ("NA", "NA") # dummy data for display
            self._current_temp_readout.set(str(temp))
            self._current_humid_readout.set(str(humid))
            self.root.after(4000, self._update_temperature)


    def _begin_temperature_control(self):
        # deal with hardware
        self._enable_temperature = True
        self.target_temp = tk.StringVar(value='25')
        self.target_margin = tk.StringVar(value="0.5")
        self._peltier = PeltierController( float(self.target_temp.get()), 
                                            margin=float(self.target_margin.get()),
                                            sensorInterface='aht21', 
                                            MCU_type='XIAO_RP2040')

        try:
            self.envLogger
        except AttributeError:
            self.envLogger = TempHumidLogger(MCU_type='XIAO_RP2040')

        # make the window
        self._temp_control_window = tk.Toplevel(self.root)
        self._temp_control_window.protocol("WM_DELETE_WINDOW", self._stop_temp_control)
        self._temp_control_window.title('Set and monitor temperature')
        self._temp_control_window.geometry('580x300')
        # make the widgets: a frame for controls, a frame for temperature readings
        # widgets for temperature control
        self._temp_controls_frame = ttk.LabelFrame(self._temp_control_window, text="temperature control")
        self._temp_controls_frame.pack(fill="x", padx=10, pady=5)

        self.target_temp.trace_add("write", self._on_temp_setting_change) # only check if number
        self.target_margin.trace_add("write", self._on_temp_setting_change) # only check if number
        ttk.Label(self._temp_controls_frame, text='target temperature:').grid(row=1,column=0, sticky='w', padx=5, pady=2)
        self._target_temp_entry = ttk.Entry(self._temp_controls_frame, textvariable=self.target_temp)
        self._target_temp_entry.grid(row=1, column=1, padx=5, pady=2)
        ttk.Label(self._temp_controls_frame, text='target temperature margin:').grid(row=2,column=0, sticky='w', padx=5, pady=2)
        self._temp_margin_entry = ttk.Entry(self._temp_controls_frame, textvariable=self.target_margin)
        self._temp_margin_entry.grid(row=2, column=1, padx=5, pady=2)
        # buttons: "just heat", "stop", "just cool it", "start/stop thermostat"
        self.heat_button = ttk.Button(self._temp_controls_frame, text='just heat (no limit)', command=(lambda : self._peltier.heat_up()))
        self.cool_button = ttk.Button(self._temp_controls_frame, text='just cool (no limit)', command=lambda : self._peltier.cool_down())
        self.thermostat_button = ttk.Button(self._temp_controls_frame, text='start thermostat (no limit)', command=self._start_thermostat)
        self.stop_button = ttk.Button(self._temp_controls_frame, text='stop heating / cooling', command=self._stop_peltier)
        self.heat_button.grid(row=3, column=0, sticky='ew', pady=2, padx=5)
        self.cool_button.grid(row=3, column=1, sticky='ew', pady=2, padx=5)
        self.thermostat_button.grid(row=3, column=2, columnspan=2, sticky='ew', padx=5)
        self.stop_button.grid(row=5, column=0, columnspan=3, sticky='ew', padx=5, pady=5)

        # widget for temperature sensor readout
        
        self._current_temp_readout = tk.StringVar(value="None")
        self._current_humid_readout = tk.StringVar(value="None")
        self._temp_readout_frame = ttk.LabelFrame(self._temp_control_window, text="current temperature sensor readout")
        self._temp_readout_frame.pack(fill="x", padx=10, pady=5)
        
        ttk.Label(self._temp_readout_frame, text="current temperature read:").grid(row=0, column=0, sticky='w', padx=5, pady=2)
        self._temp_readout_label = ttk.Label(self._temp_readout_frame, textvariable=self._current_temp_readout)
        self._temp_readout_label.grid(row=0, column=1)
        ttk.Label(self._temp_readout_frame, text="current humidity read:").grid(row=1, column=0, sticky='w', padx=5, pady=2)
        self._humid_readout_label = ttk.Label(self._temp_readout_frame, textvariable=self._current_humid_readout)
        self._humid_readout_label.grid(row=1, column=1)
        self._temp_humid_extra_comments = tk.StringVar(value="") # empty space for extra comments like error reports or so
        ttk.Label(self._temp_readout_frame, textvariable=self._temp_humid_extra_comments).grid(row=2,column=2, columnspan=2)

        self.root.after(1000, self._update_temperature)


    def _stop_peltier(self):
        self._peltier.stop_thermostat()
        self._peltier.stop_peltier()
        tk.Button.config(self.thermostat_button, text="start thermostat", command=self._start_thermostat)

    def _start_thermostat(self):
        # assumes entries has been validated
        target_temp = float(self._target_temp_entry.get())
        target_margin = float(self._temp_margin_entry.get())
        self._peltier.set_thermostat(target_temp, target_margin)
        self._peltier.start_thermostat_MCU() # do it on MCU, reduce load on PC/USB
        tk.Button.config(self.thermostat_button, text="stop thermostat", command=self._stop_peltier)

    def _on_temp_setting_change(self):
        """validates the values in the temperature control fields"""
        self.thermostat_button.config(state=tk.DISABLED)
        # validate temperature
        try:
            temp = float(self._target_temp_entry.get())
            if temp < 10. or temp > 35:   raise ValueError("out of acceptable range")
            self._target_temp_entry.config(style="TEntry")
        except (ValueError, TypeError):
            self._target_temp_entry.config(style="Error.TEntry")
            return
        except Exception as e:
            self.catch_report_all_exceptions(e)
            return

        # validate margin
        try:
            margin = float(self._temp_margin_entry.get())
            if margin < 0.05 or margin > 10.:   raise ValueError("out of acceptable range")
            self._temp_margin_entry.config(style="TEntry")
        except (ValueError, TypeError):
            self._temp_margin_entry.config(style="Error.TEntry")
            return
        except Exception as e:
            self.catch_report_all_exceptions(e)
            return

        self.thermostat_button.config(state=tk.NORMAL)        
        
        
    def _stop_temp_control(self):
        # Show a confirmation popup
        # 'parent' ensures the popup appears over the temp window, not the main window
        should_close = messagebox.askokcancel(
            title="Stop Temperature Control?", 
            message="Closing this window will turn off the heater/cooler and stop temperature regulation.\n\nAre you sure you want to proceed?",
            parent=self._temp_control_window )
        if should_close:
            # Only run shutdown logic if user clicked "OK"
            self._enable_temperature = False
            self._stop_peltier()
            self._temp_control_window.destroy()
        else:
            # If user clicked "Cancel", do nothing and return.
            # The window stays open and the thermostat keeps running.
            return

    def _update_temperature(self):
        if self._enable_temperature:
            try:
                if hasattr(self,'env_measurement_queue') and (self.env_measurement_queue.qsize() > 0):
                    temp, humid = self.env_measurement_queue.get_nowait()['value']
                else:
                    temp, humid = self.envLogger.get_temp_humid()
            except: # catch all to avoid getting hung up here
                # pdb.set_trace()
                temp, humid = ("NA", "NA") # dummy data for display
            self._current_temp_readout.set(str(temp))
            self._current_humid_readout.set(str(humid))
            self.root.after(4000, self._update_temperature)

import pdb
# Main part of the application
if __name__ == "__main__":
    root = tk.Tk()
    app = ExperimentApp(root)
    root.mainloop()

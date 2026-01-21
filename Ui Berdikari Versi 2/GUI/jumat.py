import customtkinter as ctk
import tkinter as tk
import tkinter.messagebox as messagebox
import datetime
import cv2
import cv2.aruco as aruco
import numpy as np
from PIL import Image, ImageTk
from ultralytics import YOLO
import pandas as pd
import threading
import queue
import subprocess
import sys
import socket
import os
import re

# --- PENAMBAHAN DATABASE: Import & Konfigurasi ---
import mysql.connector
from mysql.connector import Error

DB_HOST = 'localhost'
DB_USER = 'root'
DB_PASSWORD = ''
DB_NAME = 'wireselection' # PASTIKAN NAMA INI SESUAI

def get_db_connection():
    """Fungsi untuk membuat koneksi ke database MariaDB."""
    try:
        connection = mysql.connector.connect(
            host=DB_HOST,
            database=DB_NAME,
            user=DB_USER,
            password=DB_PASSWORD
        )
        if connection.is_connected():
            return connection
    except Error as e:
        print(f"Error saat menghubungkan ke MariaDB: {e}")
        return None
# -------------------------------------------------
def load_icon(path, size=(20, 20)):
    """Loads an icon from a given path and returns it as a CTkImage."""
    try:
        image = Image.open(path).resize(size)
        return ctk.CTkImage(light_image=image, dark_image=image, size=size)
    except Exception as e:
        print(f"Failed to load icon {path}: {e}")
        return None

class App(ctk.CTk):
    """Main application class for the Wire Selection System."""
    def __init__(self):
        super().__init__()
        self.title("Wire Selection System")
        ctk.set_appearance_mode("light")
        ctk.set_default_color_theme("blue")
        self.is_dark_mode = False

        # System variables
        self.timer_running = False
        self.timer_paused = False
        self.start_time = None
        self.paused_time = 0
        self.elapsed_time = 0
        self.camera_on = False
        self.cap = None
        self.model = YOLO(r'GUI\yolo11n_17_06.pt')
        self.ARUCO_DICT = aruco.getPredefinedDictionary(aruco.DICT_4X4_50)
        self.MARKER_SIZE = 5.0
        self.excel_file_path = r'Database\barcode_data.xlsx'
        self.django_process = None
        
        # Inisialisasi Aruco API baru
        self.ARUCO_DICT = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
        self.ARUCO_PARAMETERS = cv2.aruco.DetectorParameters()
        self.ARUCO_DETECTOR = cv2.aruco.ArucoDetector(self.ARUCO_DICT, self.ARUCO_PARAMETERS)
        
        # Variabel untuk logika anti-duplikat
        self.last_detected_slot = None

        # Threading variables
        self.camera_thread = None
        self.detection_thread = None
        self.stop_event = threading.Event()
        self.frame_queue = queue.Queue(maxsize=1)
        self.result_queue = queue.Queue(maxsize=1)

        # Initialize camera calibration
        self.camera_matrix = np.array([[800, 0, 320],
                                     [0, 800, 240],
                                     [0, 0, 1]], dtype=np.float32)
        self.dist_coeffs = np.zeros((5, 1))

        # System state
        self.system_started = False
        self.cycle_active = False
        self.current_cycle = 0
        self.total_cycles = 0
        self.current_start = 1
        self.current_end = 12
        self.current_group = 'A'
        self.detected_objects = set()
        self.blinking = False
        self.all_wires_taken = False
        self.last_logged_error_slot = None

        self.slot_data = {
            "1A": {"x1": 254, "x2": 310, "y1": 334, "y2": 400, "z_min": 180, "z_max": 220},
            "2A": {"x1": 195, "x2": 248, "y1": 334, "y2": 400, "z_min": 180, "z_max": 225},
            "3A": {"x1": 134, "x2": 189, "y1": 334, "y2": 400, "z_min": 190, "z_max": 227},
            "4A": {"x1": 76,  "x2": 131, "y1": 334, "y2": 400, "z_min": 198, "z_max": 257},
            "5A": {"x1": 242, "x2": 312, "y1": 222, "y2": 327, "z_min": 140, "z_max": 171},
            "6A": {"x1": 171, "x2": 236, "y1": 225, "y2": 325, "z_min": 148, "z_max": 180},
            "7A": {"x1": 100, "x2": 166, "y1": 228, "y2": 326, "z_min": 158, "z_max": 188},
            "8A": {"x1": 38,  "x2": 101, "y1": 225, "y2": 318, "z_min": 174, "z_max": 207},
            "9A": {"x1": 231, "x2": 313, "y1": 83, "y2": 214, "z_min": 127, "z_max": 150},
            "10A": {"x1": 147, "x2": 224, "y1": 84, "y2": 212, "z_min": 130, "z_max": 151},
            "11A": {"x1": 67,  "x2": 141, "y1": 87, "y2": 211, "z_min": 140, "z_max": 162},
            "12A": {"x1": 0,   "x2": 66,  "y1": 90, "y2": 210, "z_min": 152, "z_max": 182},
            "1B": {"x1": 640-131, "x2": 640-76,  "y1": 334, "y2": 400, "z_min": 198, "z_max": 257},
            "2B": {"x1": 640-189, "x2": 640-134, "y1": 334, "y2": 400, "z_min": 190, "z_max": 227},
            "3B": {"x1": 640-248, "x2": 640-195, "y1": 334, "y2": 400, "z_min": 180, "z_max": 225},
            "4B": {"x1": 640-310, "x2": 640-254, "y1": 334, "y2": 400, "z_min": 180, "z_max": 220},
            "5B": {"x1": 640-101, "x2": 640-38,  "y1": 225, "y2": 318, "z_min": 174, "z_max": 207},
            "6B": {"x1": 640-166, "x2": 640-100, "y1": 228, "y2": 326, "z_min": 158, "z_max": 188},
            "7B": {"x1": 640-236, "x2": 640-171, "y1": 225, "y2": 325, "z_min": 148, "z_max": 180},
            "8B": {"x1": 640-312, "x2": 640-242, "y1": 222, "y2": 327, "z_min": 140, "z_max": 171},
            "9B": {"x1": 640-66,  "x2": 640-0,   "y1": 90, "y2": 210, "z_min": 152, "z_max": 182},
            "10B": {"x1": 640-141, "x2": 640-67,  "y1": 87, "y2": 211, "z_min": 140, "z_max": 162},
            "11B": {"x1": 640-224, "x2": 640-147, "y1": 84, "y2": 212, "z_min": 130, "z_max": 151},
            "12B": {"x1": 640-313, "x2": 640-231, "y1": 83, "y2": 214, "z_min": 127, "z_max": 150},
        }

        # Setup UI
        self.setup_ui()

    def setup_ui(self):
        """Creates and configures the user interface."""
        # Create sidebar
        self.sidebar = ctk.CTkFrame(self, width=250, fg_color="#d8ebff")
        self.sidebar.pack(side="left", fill="y")

        # Add logo
        try:
            logo_frame = tk.Frame(self.sidebar, bg="#d8ebff")
            logo_frame.pack(pady=20)
            self.logo_img1 = Image.open("GUI\polteklogo.png").resize((110, 98))
            self.logo_photo1 = ImageTk.PhotoImage(self.logo_img1)
            logo1_label = tk.Label(logo_frame, image=self.logo_photo1, bg="#d8ebff")
            logo1_label.pack(side="left", padx=10)

            self.logo_img2 = Image.open("GUI\sbilogo.png").resize((110, 98))
            self.logo_photo2 = ImageTk.PhotoImage(self.logo_img2)
            logo1_label = tk.Label(logo_frame, image=self.logo_photo2, bg="#d8ebff")
            logo1_label.pack(side="left", padx=10)
        except:
            pass

        # Load icons
        self.home_icon = load_icon("GUI\home.png")
        self.info_icon = load_icon("GUI\info.png")
        self.mode_icon = load_icon("GUI\mode.png")
        self.start_icon = load_icon("GUI\start.png")
        self.pause_icon = load_icon("GUI\pause.png")
        self.reset_icon = load_icon("GUI\Reset.png")
        self.camera_icon = load_icon("GUI\camera.png")
        self.complete_icon = load_icon("GUI\complete.png")
        self.server_icon = load_icon("GUI\server.png")

        # Navigation buttons
        self.home_btn = ctk.CTkButton(self.sidebar, text="Home", anchor="w", image=self.home_icon,
                                    border_color="#EBF9FF", border_width=3, compound="left", command=self.show_home)
        self.home_btn.pack(fill="x", pady=5, padx=10)

        self.info_btn = ctk.CTkButton(self.sidebar, text="Information", anchor="w", image=self.info_icon,
                                    border_color="#EBF9FF", border_width=3, compound="left", command=self.show_info)
        self.info_btn.pack(fill="x", pady=5, padx=10)

        self.mode_btn = ctk.CTkButton(self.sidebar, text="Mode", anchor="w", image=self.mode_icon,
                                    border_color="#EBF9FF", border_width=3, compound="left", command=self.toggle_mode)
        self.mode_btn.pack(fill="x", pady=5, padx=10)

        # Control panel
        self.control_frame = ctk.CTkFrame(self.sidebar, fg_color="#d8ebff")
        self.control_frame.pack(pady=30, fill="x", padx=10)

        self.control_title = ctk.CTkLabel(self.control_frame, text="CONTROL", font=("Arial", 18, "bold"))
        self.control_title.pack(anchor="w")

        self.django_btn = ctk.CTkButton(self.control_frame, text="Run Server", anchor="w", 
                                border_color="#EBF9FF", border_width=3, command=self.run_django_server, image=self.server_icon, compound="left") 
        self.django_btn.pack(fill="x", pady=5)

        self.start_btn = ctk.CTkButton(self.control_frame, text="Start", anchor="w", image=self.start_icon,
                                     border_color="#EBF9FF", border_width=3, compound="left", command=self.start_system)
        self.start_btn.pack(fill="x", pady=5)

        self.reset_btn = ctk.CTkButton(self.control_frame, text="Reset", anchor="w", image=self.reset_icon,
                                     border_color="#EBF9FF", border_width=3, compound="left", command=self.reset_system)
        
        self.reset_btn.pack(fill="x", pady=5)
        self.pause_btn = ctk.CTkButton(self.control_frame, text="Pause", anchor="w", image=self.pause_icon,
                                     border_color="#EBF9FF", border_width=3, compound="left", command=self.pause_system)
        self.pause_btn.pack(fill="x", pady=5)

        self.complete_btn = ctk.CTkButton(self.control_frame, text="Complete", anchor="w", image=self.complete_icon,
                                        border_color="#EBF9FF", border_width=3, compound="left", command=self.complete_system)                  
        self.complete_btn.pack(fill="x", pady=5)
        self.camera_btn = ctk.CTkButton(self.control_frame, text="Start Camera", anchor="w", image=self.camera_icon,
                                      border_color="#EBF9FF", border_width=3, compound="left", command=self.toggle_camera)
        self.camera_btn.pack(fill="x", pady=5)

        # Main panel
        self.main_frame = ctk.CTkFrame(self)
        self.main_frame.pack(side="left", expand=True, fill="both", padx=5, pady=5)

        self.create_home_layout()

    def create_home_layout(self):
        """Creates the main home screen layout."""
        if hasattr(self, '_after_id'):
            self.after_cancel(self._after_id)
        # Clear existing widgets
        for widget in self.main_frame.winfo_children():
            widget.destroy()

        # Top frame
        self.top_frame = ctk.CTkFrame(self.main_frame, height=100, fg_color="#d8ebff", border_color="#FFFFFF", border_width=5)
        self.top_frame.pack(fill="x")

        self.title_label = ctk.CTkLabel(self.top_frame, text="WIRE SELECTION SYSTEM",
                                      font=("Arial", 24, "bold"))
        self.title_label.pack(pady=20)

        # Middle frame
        self.middle_frame = ctk.CTkFrame(self.main_frame)
        self.middle_frame.pack(expand=True, fill="both")

        # Left box (LED indicators)
        self.left_box = ctk.CTkFrame(self.middle_frame, fg_color="#d8ebff", corner_radius=15, width=600, border_color="#FFFFFF", border_width=5)
        self.left_box.pack(side="left", fill="y", padx=10, pady=10, ipadx=10, ipady=10)
        self.left_box.pack_propagate(False)

        # LED indicator setup
        led_container = ctk.CTkFrame(self.left_box, fg_color="transparent")
        led_container.pack(expand=True, pady=10)

        led_frame = ctk.CTkFrame(led_container, fg_color="transparent")
        led_frame.pack()

        # Group headers
        header_frame = ctk.CTkFrame(led_frame, fg_color="transparent")
        header_frame.grid(row=0, column=0, columnspan=9, pady=(0, 10))

        self.grup_a_label = ctk.CTkLabel(header_frame, text="Group A", font=("Arial", 20, "bold"))
        self.grup_a_label.grid(row=0, column=1, columnspan=3, sticky="n")

        self.grup_b_label = ctk.CTkLabel(header_frame, text="Group B", font=("Arial", 20, "bold"))
        self.grup_b_label.grid(row=0, column=5, columnspan=3, sticky="n")

        ctk.CTkLabel(header_frame, text="\t\t\t\t", width=10).grid(row=0, column=4)

        # Create LED buttons
        self.leds_a = []
        self.leds_b = []
        led_numbers = [12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1]

        for row in range(3):
            for col in range(4):
                idx = row * 4 + col
                if idx >= len(led_numbers):
                    continue

                led_number = led_numbers[idx]

                # Group A LED
                led_a = ctk.CTkButton(
                    led_frame,
                    width=40,
                    height=40,
                    text=f"{led_number}A",
                    fg_color="gray",
                    hover_color="lightgray",
                    corner_radius=20,
                    font=("Arial", 16)
                )
                led_a.grid(row=row + 1, column=col, padx=2, pady=5)
                self.leds_a.append(led_a)

                # Group B LED
                led_b = ctk.CTkButton(
                    led_frame,
                    width=40,
                    height=40,
                    text=f"{led_number}B",
                    fg_color="gray",
                    hover_color="lightgray",
                    corner_radius=20,
                    font=("Arial", 16)
                )
                led_b.grid(row=row + 1, column=col + 5, padx=2, pady=5)
                self.leds_b.append(led_b)

            # Separator
            separator = ctk.CTkLabel(led_frame, text="|", font=("Arial", 35), text_color="gray")
            separator.grid(row=row + 1, column=4, padx=5)

        for i in range(9):
            led_frame.grid_columnconfigure(i, weight=1)

        # Right box (camera)
        self.right_box = ctk.CTkFrame(self.middle_frame, fg_color="#d8ebff", corner_radius=15, width=640, border_color="#FFFFFF", border_width=5)
        self.right_box.pack(side="left", fill="y", padx=10, pady=10)
        self.right_box.pack_propagate(False)

        self.camera_frame = tk.Frame(self.right_box, width=640, height=480, bg="black")
        self.camera_frame.pack(pady=10)
        self.camera_frame.pack_propagate(False)

        self.camera_label = tk.Label(self.camera_frame, bg="black")
        self.camera_label.pack(expand=True)

        self.camera_placeholder = tk.Label(self.camera_frame, text="Camera is OFF",
                                         fg="white", bg="black", font=("Arial", 24))
        self.camera_placeholder.pack(expand=True)

        # Bottom frame
        self.bottom_frame = ctk.CTkFrame(self.main_frame)
        self.bottom_frame.pack(fill="x", padx=10, pady=10)

        # Wire info section
        self.wire_info = ctk.CTkFrame(self.bottom_frame, fg_color="#d8ebff", width=200, border_color="#FFFFFF", border_width=5)
        self.wire_info.pack(side="left", padx=5, fill="y")

        self.wire_info_label = ctk.CTkLabel(self.wire_info, text="WIRE INFORMATION",
                                          font=("Arial", 16, "bold"))
        self.wire_info_label.pack(anchor="w", padx=10, pady=5)

        self.wire_info_labels = []
        self.wire_info_entries = []

        # User entry
        lbl = ctk.CTkLabel(self.wire_info, text="User")
        lbl.pack(anchor="w", padx=10)
        user_entry = ctk.CTkEntry(self.wire_info)
        user_entry.pack(fill="x", padx=10, pady=(0,5))
        self.wire_info_labels.append(lbl)
        self.wire_info_entries.append(user_entry)

        # Barcode entry
        lbl = ctk.CTkLabel(self.wire_info, text="ID Barcode")
        lbl.pack(anchor="w", padx=10)
        barcode_entry = ctk.CTkEntry(self.wire_info)
        barcode_entry.pack(fill="x", padx=10, pady=(0,5))
        self.wire_info_labels.append(lbl)
        self.wire_info_entries.append(barcode_entry)

        # Current Data entry
        lbl = ctk.CTkLabel(self.wire_info, text="Data Current")
        lbl.pack(anchor="w", padx=10)
        current_entry = ctk.CTkEntry(self.wire_info, state="readonly")
        current_entry.pack(fill="x", padx=10, pady=(0,5))
        self.wire_info_labels.append(lbl)
        self.wire_info_entries.append(current_entry)

        # Remaining entry
        lbl = ctk.CTkLabel(self.wire_info, text="Remaining")
        lbl.pack(anchor="w", padx=10)
        remaining_entry = ctk.CTkEntry(self.wire_info, state="readonly")
        remaining_entry.pack(fill="x", padx=10, pady=(0,5))
        self.wire_info_labels.append(lbl)
        self.wire_info_entries.append(remaining_entry)

        # Connection info
        self.connect_info = ctk.CTkFrame(self.bottom_frame, fg_color="#d8ebff", border_color="#FFFFFF", border_width=5)
        self.connect_info.pack(side="left", expand=True, fill="both", padx=5)

        self.connect_info_label = ctk.CTkLabel(self.connect_info, text="CONNECTIFY INFORMATIONS",
                                             font=("Arial", 16, "bold"))
        self.connect_info_label.pack(anchor="n", padx=10, pady=5)

        status_frame = ctk.CTkFrame(self.connect_info, fg_color="#d8ebff")
        status_frame.pack(anchor="w", padx=10, pady=(0,5))

        self.status_label = ctk.CTkLabel(status_frame, text="Status", font=("Arial", 14, "bold"))
        self.status_label.pack(side="left")

        self.led_canvas = tk.Canvas(status_frame, width=20, height=20, bg="#d8ebff", highlightthickness=0)
        self.led = self.led_canvas.create_oval(2, 2, 18, 18, fill="gray")
        self.led_canvas.pack(side="left", padx=10)

        self.status_entry = ctk.CTkEntry(self.connect_info, font=("Arial", 14, "bold"),
                                       justify="center", state="readonly")
        self.status_entry.pack(fill="x", padx=10, pady=(0, 10))
        self.status_entry.insert(0, "Not Connected")

        self.history_frame = ctk.CTkFrame(self.connect_info, fg_color="transparent")
        self.history_frame.pack(fill="both", expand=True, padx=10, pady=5)

        # Frame untuk History
        self.history_box = ctk.CTkFrame(self.history_frame, fg_color="#f0f0f0", height=60, border_width=2)
        self.history_box.pack(side="left", expand=True, fill="both", padx=(0, 5))
        self.history_label = ctk.CTkLabel(self.history_box, text="History", anchor="center", font=("Arial", 14, "bold"))
        self.history_label.pack(fill="x", padx=5, pady=2)
        self.history_text = ctk.CTkTextbox(self.history_box, height=50, state="disabled")
        self.history_text.pack(fill="both", expand=True, padx=5, pady=(0, 5))

        # Frame untuk Barcode Info
        self.barcode_info_box = ctk.CTkFrame(self.history_frame, fg_color="#f0f0f0", height=60, border_width=2)
        self.barcode_info_box.pack(side="left", expand=True, fill="both", padx=(5, 0))
        self.barcode_info_label = ctk.CTkLabel(self.barcode_info_box, text="Information ID Barcode", anchor="center", font=("Arial", 14, "bold"))
        self.barcode_info_label.pack(fill="x", padx=5, pady=2)
        self.barcode_info_text = ctk.CTkTextbox(self.barcode_info_box, height=50, state="disabled")
        self.barcode_info_text.pack(fill="both", expand=True, padx=5, pady=(0, 5))

        # Process frame
        self.process_frame = ctk.CTkFrame(self.bottom_frame, fg_color="#d8ebff", width=250, border_color="#FFFFFF", border_width=5)
        self.process_frame.pack(side="left", padx=5, fill="y")

        self.process_label = ctk.CTkLabel(self.process_frame, text="TIME", font=("Arial", 16, "bold"))
        self.process_label.pack(anchor="n", padx=10, pady=5)

        self.process_labels = []
        for label_text in ["Timer"]:
            lbl = ctk.CTkLabel(self.process_frame, text=label_text)
            lbl.pack(anchor="w", padx=10)
            entry = ctk.CTkEntry(self.process_frame, justify="center")
            entry.pack(fill="x", padx=10, pady=2)
            self.process_labels.append((lbl, entry))

        self.timer_entry = self.process_labels[0][1]
        self.timer_entry.configure(state="readonly")
        self.timer_entry.insert(0, "00:00:00")

        self.time_label = ctk.CTkLabel(self.process_frame, text="Actual Time")
        self.time_label.pack(anchor="w", padx=10)
        self.time_entry = ctk.CTkEntry(self.process_frame, state="readonly")
        self.time_entry.pack(fill="x", padx=10, pady=2)

        # Counter entry
        counter_label = ctk.CTkLabel(self.process_frame, text="Counter", text_color="black")
        counter_label.pack(anchor="w", padx=10)
        self.counter_entry = ctk.CTkEntry(self.process_frame, justify="center", state="readonly")
        self.counter_entry.pack(fill="x", padx=10, pady=2)

        self.update_time()

    def validate_remaining(self, value):
        """Validates that the 'Remaining' input is a number between 1 and 999."""
        if value == "":
            return True
        try:
            num = int(value)
            return 1 <= num <= 999
        except ValueError:
            return False

    def toggle_camera(self):
        """Toggles the camera ON and OFF."""
        if self.camera_on:
            self.stop_event.set()
            if self.camera_thread and self.camera_thread.is_alive():
                self.camera_thread.join(timeout=1)
            if self.camera_thread.is_alive():  # Jika thread masih hidup setelah timeout
                self.camera_thread.terminate()  # atau handle khusus
            if self.camera_thread is not None:
                self.camera_thread.join()
            if self.detection_thread is not None:
                self.detection_thread.join()
            if self.cap is not None and self.cap.isOpened():
                self.cap.release()
            self.camera_on = False
            self.camera_btn.configure(text="Start Camera")
            self.camera_label.pack_forget()
            self.camera_placeholder.pack(expand=True)
            self.update_status("Camera OFF")
        else:
            self.stop_event.clear()
            self.update_status("Wait, camera loading...")
            self.update_idletasks() # Update the GUI to show the loading message
            init_thread = threading.Thread(target=self.init_camera, daemon=True)
            init_thread.start()
        
    def init_camera(self):
        """Initialize camera in a separate thread to avoid GUI freezing."""
        try:
            self.cap = cv2.VideoCapture(0)
            if self.cap.isOpened():
                self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                self.cap.set(cv2.CAP_PROP_FPS, 120)
                
                # Update GUI dari main thread
                self.after(0, lambda: [
                    self.set_camera_state(True),
                    self.start_camera_threads()
                ])
            else:
                self.after(0, lambda: self.update_status("Camera Error"))
        except Exception as e:
            self.after(0, lambda: self.update_status(f"Camera Error: {str(e)}"))

    def set_camera_state(self, on):
        """Update camera state from main thread."""
        self.camera_on = on
        self.camera_btn.configure(text="Stop Camera" if on else "Start Camera")
        self.camera_placeholder.pack_forget() if on else self.camera_label.pack_forget()
        self.camera_label.pack(expand=True) if on else self.camera_placeholder.pack(expand=True)
        self.update_status("Camera ON" if on else "Camera OFF")

    def start_camera_threads(self):
        """Start camera processing threads."""
        self.camera_thread = threading.Thread(target=self.capture_frames, daemon=True)
        self.camera_thread.start()
        
        self.detection_thread = threading.Thread(target=self.process_frames, daemon=True)
        self.detection_thread.start()
        
        self.update_camera_display()

    def capture_frames(self):
        """Thread function to continuously capture frames from the camera."""
        while not self.stop_event.is_set() and self.camera_on:
            ret, frame = self.cap.read()
            if ret:
                frame = cv2.flip(frame, -1)
                try:
                    if self.frame_queue.empty():
                        self.frame_queue.put(frame)
                except queue.Full:
                    pass

    def process_frames(self):
        """Thread function to process frames for object detection."""
        while not self.stop_event.is_set() and self.camera_on:
            try:
                frame = self.frame_queue.get(timeout=0.1)
                
                # Process frame
                processed_frame = frame.copy()
                St_Aruco = 1  # initial aruco status
                
                # Process with YOLO
                results = self.model(frame)
                
                # Process with ArUco
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                corners, ids, rejected = aruco.detectMarkers(gray, self.ARUCO_DICT)
                
                if ids is not None:
                    St_Aruco = 1  # ArUco detected
                    for corner, marker_id in zip(corners, ids.flatten()):
                        rvec, tvec, _ = aruco.estimatePoseSingleMarkers(
                            corner, self.MARKER_SIZE, self.camera_matrix, self.dist_coeffs
                        )
                        aruco.drawDetectedMarkers(processed_frame, [corner])
                        cv2.drawFrameAxes(processed_frame, self.camera_matrix, self.dist_coeffs, rvec, tvec, 2)

                        x_c = int(np.mean(corner[0][:, 0]))
                        y_c = int(np.mean(corner[0][:, 1]))
                        distance = np.linalg.norm(tvec)

                        self.classify_pipe(x_c, y_c, distance, processed_frame, x_c, y_c, St_Aruco)

                        text = f"x:{x_c} y:{y_c} Dist:{distance:.2f} cm"
                        cv2.putText(processed_frame, text, (int(corner[0][0][0]), int(corner[0][0][1]) - 10),
                                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
                
                if St_Aruco == 0:
                    yolo_conf = 0.7
                    real_height_cm = 20.0
                    focal_length = 800
                    for result in results:
                        boxes = result.boxes
                        for box in boxes:
                            clss = box.cls
                            conf = box.conf

                            if conf >= yolo_conf:
                                x1,y1,x2,y2 = map(int, box.xyxy[0])
                                box_height = y2-y1
                                x_c_y = (x1+x2)//2
                                y_c_y = (y1+y2)//2
                                center = ((x1+x2)//2, (y1+y2)//2)

                                # Distance estimation
                                if box_height > 0:
                                    distance_cm = (real_height_cm * focal_length) / box_height
                                else:
                                    distance_cm = 0
                                
                                #self.classify_pipe(x_c_y, y_c_y, distance_cm, processed_frame, x_c_y, y_c_y, St_Aruco)
                                cv2.rectangle(processed_frame, (x1, y1), (x2, y2),(0, 255, 0), 3)

                                label_x = f"x:{x_c_y:.0f}"
                                label_y = f" y:{y_c_y:.0f}"
                                label_z = f" z:{distance_cm:.1f}"
                                label = label_x + label_y + label_z
                                cv2.putText(processed_frame, label, (x1, y1 -10), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 255), 2)
                
                # Draw slot rectangles
                for label, coord in self.slot_data.items():
                    cv2.rectangle(processed_frame, (coord["x1"], coord["y1"]), (coord["x2"], coord["y2"]),(216, 235, 255), 3)
                
                # Put processed frame in result queue
                if self.result_queue.empty():
                    self.result_queue.put(processed_frame)
                    
            except queue.Empty:
                continue
            except Exception as e:
                print(f"Error processing frame: {e}")
                continue

    def update_camera_display(self):
        """Updates the camera display with processed frames from the result queue."""
        if self.camera_on and not self.stop_event.is_set():
            try:
                frame = self.result_queue.get_nowait()
                
                # Convert to RGB and display
                rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                image = Image.fromarray(rgb_frame)
                imgtk = ImageTk.PhotoImage(image=image)
                self.camera_label.imgtk = imgtk
                self.camera_label.configure(image=imgtk)
                
            except queue.Empty:
                pass
            
            self.after(1, self.update_camera_display)

    def update_text_colors(self):
        """Updates text colors of various widgets based on the current theme."""
        # Hanya update jika kita berada di home layout
        if not hasattr(self, 'title_label') or not self.title_label.winfo_exists():
            return

        text_color = "black" if self.is_dark_mode else "black"
        widgets = [
            self.title_label,
            self.control_frame.winfo_children()[0],
            self.wire_info_label,
            *self.wire_info_labels,
            self.connect_info_label,
            self.status_label,
            self.history_label,
            self.barcode_info_label,
            self.process_label,
            *[lbl for lbl, _ in self.process_labels],
            self.time_label
        ]

        # Filter hanya widget yang masih ada
        widgets = [w for w in widgets if hasattr(w, 'winfo_exists') and w.winfo_exists()]

        for widget in widgets:
            try:
                widget.configure(text_color=text_color)
            except Exception as e:
                print(f"Error updating widget color: {e}")

        if hasattr(self, 'grup_a_label') and hasattr(self, 'grup_b_label'):
            if self.grup_a_label.winfo_exists() and self.grup_b_label.winfo_exists():
                self.grup_a_label.configure(text_color=text_color)
                self.grup_b_label.configure(text_color=text_color)

    def toggle_mode(self):
        """Toggles between light and dark appearance modes."""
        self.is_dark_mode = not self.is_dark_mode
        mode = "dark" if self.is_dark_mode else "light"
        ctk.set_appearance_mode(mode)
        self.update_text_colors()

    def show_home(self):
        """Shows the home layout if the system is not running."""
        if self.system_started:
            return
        self.create_home_layout()
        self.update_text_colors()

    def show_info(self):
        """Shows the information screen if the system is not running."""
        if self.system_started:
            return
            
        # Hentikan update_time sebelum menghancurkan widget
        if hasattr(self, '_after_id'):
            self.after_cancel(self._after_id)
        
        # Clear existing widgets
        for widget in self.main_frame.winfo_children():
            widget.destroy()
            
        info_frame = ctk.CTkFrame(self.main_frame, border_color="#FFFFFF", border_width=3)
        info_frame.pack(expand=True, fill="both", padx=10, pady=10)
        
        self.tabview = ctk.CTkTabview(info_frame)
        self.tabview.pack(expand=True, fill="both", padx=5, pady=5)
        
        self.tabview.add("Information 1")
        self.tabview.add("Information 2") 
        self.tabview.add("Information 3")

        self.tabview.tab("Information 1").grid_columnconfigure(0, weight=1)
        self.tabview.tab("Information 2").grid_columnconfigure(0, weight=1)
        self.tabview.tab("Information 3").grid_columnconfigure(0, weight=1)
        
        # Tab 1
        label1 = ctk.CTkLabel(self.tabview.tab("Information 1"), text="Otomatisasi Sistem Pemilih Kabel pada Line Produksi Otomotif Wiring System",
                            font=("Arial", 25, "bold"))
        label1.pack(pady=20)
        label1 = ctk.CTkLabel(self.tabview.tab("Information 1"), text="Invensi ini merupakan sistem berbasis computer vision untuk memandu operator dalam pemilihan kabel pada proses produksi wire harness. Sistem menggunakan\nkamera dan komputer yang dilengkapi teknologi YOLO untuk mendeteksi sarung tangan operator secara real-time, serta ArUco marker untuk menentukan posisi sarung\ntangan secara presisi. Deteksi ini memverifikasi kesesuaian pengambilan kabel dengan slot yang ditentukan. Sistem juga dilengkapi pemindai barcode untuk menentukan\nslot kabel yang harus diambil sesuai perintah kerja.",
                            font=("Arial", 14))
        label1.pack(pady=20)
        
        label1 = ctk.CTkLabel(self.tabview.tab("Information 1"), text="Panduan Penggunaan Alat",
                            font=("Arial", 25, "bold"))
        label1.pack(pady=20)
        
        # Create horizontal frame for side-by-side images
        image_container = ctk.CTkFrame(self.tabview.tab("Information 1"), fg_color="transparent")
        image_container.pack(pady=10)
        
        # First image frame
        frame_img1 = ctk.CTkFrame(image_container, fg_color="transparent")
        frame_img1.pack(side="left", padx=10, expand=True)
        
        try:
            # Load and resize the first landscape image (smaller width for side-by-side)
            landscape_img1 = Image.open("GUI\Flowalat.png")
            landscape_img1 = landscape_img1.resize((680, 400), Image.LANCZOS)  # Reduced width
            landscape_photo1 = ImageTk.PhotoImage(landscape_img1)
            
            # Create label for first image
            landscape_label1 = tk.Label(frame_img1, image=landscape_photo1, bg="#f0f0f0")
            landscape_label1.image = landscape_photo1
            landscape_label1.pack()
            
            # Caption for first image
            caption1 = ctk.CTkLabel(frame_img1, 
                                text="Diagram alur - Bagian 1",
                                font=("Arial", 12))
            caption1.pack(pady=(5, 0))
        except Exception as e:
            print(f"Error loading first landscape image: {e}")
            ctk.CTkLabel(frame_img1, 
                        text="[Diagram bagian 1]",
                        font=("Arial", 12, "italic")).pack()
        
        # Second image frame
        frame_img2 = ctk.CTkFrame(image_container, fg_color="transparent")
        frame_img2.pack(side="left", padx=10, expand=True)
        
        try:
            # Load and resize the second landscape image (same size as first)
            landscape_img2 = Image.open("GUI\Flowalat2.png")
            landscape_img2 = landscape_img2.resize((680, 400), Image.LANCZOS)  # Same dimensions
            landscape_photo2 = ImageTk.PhotoImage(landscape_img2)
            
            # Create label for second image
            landscape_label2 = tk.Label(frame_img2, image=landscape_photo2, bg="#f0f0f0")
            landscape_label2.image = landscape_photo2
            landscape_label2.pack()
            
            # Caption for second image
            caption2 = ctk.CTkLabel(frame_img2, 
                                text="Diagram alur - Bagian 2",
                                font=("Arial", 12))
            caption2.pack(pady=(5, 0))
        except Exception as e:
            print(f"Error loading second landscape image: {e}")
            ctk.CTkLabel(frame_img2, 
                        text="[Diagram bagian 2]",
                        font=("Arial", 12, "italic")).pack()
        
        # Rest of the code remains the same...
        # Tab 2
        label2 = ctk.CTkLabel(self.tabview.tab("Information 2"), text="Politeknik Negeri Batam",
                            font=("Arial", 25, "bold"))
        label2.pack(pady=20)
        label2 = ctk.CTkLabel(self.tabview.tab("Information 2"), text="Politeknik Negeri Batam (Polibatam) merupakan satu-satunya Perguruan Tinggi Negeri (PTN) Vokasi di kawasan perdagangan dan pelabuhan bebas Batam, Bintan, dan\nKarimun Provinsi Kepulauan Riau. Selain terletak di salah satu kawasan pusat pertumbuhan ekonomi nasional, Polibatam juga terletak di wilayah terdepan dan terluar\nwilayah Negara Kesatuan republik Indonesia yang berbatasan langsung dengan perairan internasional.",
                            font=("Arial", 14))
        label2.pack(pady=5)
        
        # Tab 3
        label3 = ctk.CTkLabel(self.tabview.tab("Information 3"), text="PT Sumitomo Wiring System Batam Indonesia (SWSBI)", 
                            font=("Arial", 25, "bold"))
        label3.pack(pady=20)
        label3 = ctk.CTkLabel(self.tabview.tab("Information 3"), text="PT Sumitomo Wiring System Batam Indonesia (SWSBI) adalah perusahaan asal Jepang telah berdiri sejak tahun 1990 yang memproduksi kabel harness untuk mobil.\nKapasitas produksi wire harness 260.000 set per tahun. Sebesar 100 persen hasil produksinya diserap pasar ekspor, seperti ke Thailand, Vietnam, dan Tiongkok.", 
                            font=("Arial", 14))
        label3.pack(pady=5)
        
        if hasattr(self, 'title_label'):
            del self.title_label

    def start_system(self):
        """Validates inputs and starts the wire selection process with group selection."""
        user_name = self.wire_info_entries[0].get().strip()
        barcode = self.wire_info_entries[1].get().strip()
        
        if not user_name:
            self.update_status("Please enter User name")
            return

        if not barcode:
            self.update_status("Please enter Barcode ID")
            return

        # Tampilkan message box pilihan group
        choice = messagebox.askquestion("Select Group", 
                                      "Please select working group:\n\n'Yes' for Group A\n'No' for Group B", 
                                      parent=self)
        
        # Set group berdasarkan pilihan user
        self.current_group = 'A' if choice == 'yes' else 'B'
        self.update_status(f"Group {self.current_group} selected")

        try:
            # Load Excel data
            df = pd.read_excel(self.excel_file_path, sheet_name='From 2026-06-16 to 2026-06-19')
            
            # Filter rows where efu_ser_no matches the barcode
            barcode_data = df[df['efu_ser_no'] == barcode]
            
            if barcode_data.empty:
                self.update_status("Barcode not found in database")
                return
                
            # Get required data
            prod_no = barcode_data['prod_no'].iloc[0]
            group_no = barcode_data['ckt_grp_no'].iloc[0]
            plan_iss_date = barcode_data['plan_iss_date'].iloc[0]
            lot_no = barcode_data['lot_no'].iloc[0]
            wire_bndle_qty = int(barcode_data['wire_bndle_qty'].iloc[0])
            
            # Menghitung wire_t
            lot_no_v = df[(df['prod_no'] == prod_no) & (df['ckt_grp_no'] == group_no) & 
                          (df['plan_iss_date'] == plan_iss_date) & (df['lot_no'] == lot_no)]
            wire_t = len(lot_no_v)
            
            # Update current data field (wire_t)
            self.wire_info_entries[2].configure(state="normal")
            self.wire_info_entries[2].delete(0, "end")
            self.wire_info_entries[2].insert(0, str(wire_t))
            self.wire_info_entries[2].configure(state="readonly")
            
            # Update remaining field (wire_bndle_qty)
            self.wire_info_entries[3].configure(state="normal")
            self.wire_info_entries[3].delete(0, "end")
            self.wire_info_entries[3].insert(0, str(wire_bndle_qty))
            self.wire_info_entries[3].configure(state="readonly")
            
            # Lock input fields
            self.wire_info_entries[0].configure(state="readonly")
            self.wire_info_entries[1].configure(state="readonly")
            
            # Simpan data awal ke DB
            conn = get_db_connection()
            if conn is None: self.update_status("Koneksi Database Gagal!"); return
            try:
                cursor = conn.cursor()
                query = ("INSERT INTO logproses (user, id_barcode, data_current, remaining, waktu_mulai) "
                         "VALUES (%s, %s, %s, %s, %s)")
                data_to_insert = (user_name, barcode, str(wire_t), wire_bndle_qty, datetime.datetime.now())
                cursor.execute(query, data_to_insert)
                conn.commit()
                self.db_process_id = cursor.lastrowid
            except Error as e:
                self.update_status(f"DB Error: {e}"); print(f"DB Error: {e}"); return
            finally:
                if conn.is_connected(): cursor.close(); conn.close()

            # Set the range based on wire_t (1 to wire_t)
            self.current_start = 1
            self.current_end = wire_t
            self.total_cycles = wire_bndle_qty
            self.current_cycle = 0
            self.counter_entry.configure(state="normal")
            self.counter_entry.delete(0, "end")
            self.counter_entry.insert(0, str(self.total_cycles))
            self.counter_entry.configure(state="readonly")

            self.start_btn.configure(state="disabled")
            self.start_cycle()

            barcode_info = f"System started with barcode: {barcode}\nBarcode: {barcode}\nProduct: {prod_no}\nGroup: {group_no}\nIssue Date: {plan_iss_date}\nLot: {lot_no}"
            self.add_barcode_info(barcode_info)
            
        except Exception as e:
            self.update_status(f"Error: {str(e)}")
            return

    def start_cycle(self):
        """Starts a new cycle of the wire selection process for selected group."""
        if self.current_cycle >= self.total_cycles:
            self.counter_entry.configure(state="normal")
            self.counter_entry.delete(0, "end")
            self.counter_entry.insert(0, "0")
            self.counter_entry.configure(state="readonly")

            self.reset_led_colors()
            self.stop_blinking()

            # Unlock input fields when done
            self.wire_info_entries[0].configure(state="normal")
            self.wire_info_entries[1].configure(state="normal")
            self.wire_info_entries[2].configure(state="readonly")
            self.wire_info_entries[3].configure(state="readonly")

            self.update_status("All cycles completed")
            if self.db_process_id: self.finish_db_process()
            self.reset_system()
            self.start_btn.configure(state="normal")
            if self.current_cycle >= self.total_cycles:
                if self.db_process_id:
                    self.finish_db_process()
            return
        
        self.cycle_active = True
       # self.current_cycle += 1
        self.update_status(f"Cycle {self.current_cycle}/{self.total_cycles} (Group {self.current_group})")

        # Reset LED colors for the new cycle
        self.reset_led_colors()

        # Light up LEDs based on selected group
        leds = self.leds_a if self.current_group == 'A' else self.leds_b
        for led in leds:
            led_num = int(led.cget("text")[:-1])
            if self.current_start <= led_num <= self.current_end:
                led.configure(fg_color="green")

        self.detected_objects = set()
        self.all_wires_taken = False

        if not self.timer_running:
            self.start_timer()

        self.start_blinking()

        # Update counter
        remaining = self.total_cycles - self.current_cycle + 1
        self.counter_entry.configure(state="normal")
        self.counter_entry.delete(0, "end")
        self.counter_entry.insert(0, str(remaining))
        self.counter_entry.configure(state="readonly")

        self.system_started = True
        self.home_btn.configure(state="disabled")
        self.info_btn.configure(state="disabled")
        self.start_btn.configure(state="disabled")

    def check_cycle_completion(self):
        """Checks if all required wires in the current cycle have been detected."""
        if not self.cycle_active or self.all_wires_taken:
            return

        all_detected = True
        leds = self.leds_a if self.current_group == 'A' else self.leds_b

        for led in leds:
            led_num = int(led.cget("text")[:-1])
            if (self.current_start <= led_num <= self.current_end and
                    led.cget("fg_color") != "red"):
                all_detected = False
                break

        if all_detected:
            self.all_wires_taken = True
            self.current_cycle += 1
            remaining = self.total_cycles - self.current_cycle
            self.counter_entry.configure(state="normal")
            self.counter_entry.delete(0, "end")
            self.counter_entry.insert(0, str(remaining))
            self.counter_entry.configure(state="readonly")
            self.add_history_message(f"✅ Siklus {self.current_cycle} selesai - {datetime.datetime.now().strftime('%H:%M:%S')}")
            self.after(1000, self.start_cycle)
    def reset_led_colors(self):
        """Resets all LED indicators to their default gray color."""
        for led in self.leds_a:
            led.configure(fg_color="gray")
        for led in self.leds_b:
            led.configure(fg_color="gray")

    def reset_system(self):
        if hasattr(self, 'db_process_id') and self.db_process_id:
            self.finish_db_process()

        """Resets the entire system to its initial state."""
        self.update_status("Not Connected")
        self.stop_blinking()
        self.reset_timer()
        self.reset_led_colors()

        # Clear history and barcode info
        self.history_text.configure(state="normal")
        self.history_text.delete("1.0", "end")
        self.history_text.configure(state="disabled")
        
        self.barcode_info_text.configure(state="normal")
        self.barcode_info_text.delete("1.0", "end")
        self.barcode_info_text.configure(state="disabled")

        # Reset all input fields to default
        self.wire_info_entries[0].configure(state="normal")  # User field
        self.wire_info_entries[0].delete(0, "end")
        
        self.wire_info_entries[1].configure(state="normal")  # Barcode field
        self.wire_info_entries[1].delete(0, "end")
        
        self.wire_info_entries[2].configure(state="normal")  # Current data field
        self.wire_info_entries[2].delete(0, "end")
        self.wire_info_entries[2].configure(state="readonly")
        
        self.wire_info_entries[3].configure(state="normal")  # Remaining field
        self.wire_info_entries[3].delete(0, "end")
        self.wire_info_entries[3].configure(state="readonly")

        # Reset counter
        self.counter_entry.configure(state="normal")
        self.counter_entry.delete(0, "end")
        self.counter_entry.configure(state="readonly")

        # Reset buttons
        self.start_btn.configure(state="normal")
        self.pause_btn.configure(text="Pause", state="normal")
        self.home_btn.configure(state="normal")
        self.info_btn.configure(state="normal")

        # Reset system state
        self.system_started = False
        self.cycle_active = False
        self.current_cycle = 0
        self.total_cycles = 0
        self.db_process_id = None
        self.all_wires_taken = False
        self.last_logged_error_slot = None
        
        # Enable navigation buttons
        self.home_btn.configure(state="normal")
        self.info_btn.configure(state="normal")

    def finish_db_process(self):
        """Menyimpan data final ke tabel log_proses_baru."""
        if not self.db_process_id: return
        conn = get_db_connection()
        if not conn: print("DB connection failed."); return
        
        try:
            cursor = conn.cursor()
            query = ("UPDATE logproses SET waktu_selesai=%s, timer=%s, durasi_detik=%s, counter=%s WHERE id=%s")
            
            # Logika counter yang benar: siklus yg sudah selesai
            #siklus_selesai = self.current_cycle - 1 if self.cycle_active and not self.all_wires_taken else self.current_cycle
            siklus_selesai = self.current_cycle
            #if siklus_selesai < 0: siklus_selesai = 0

            data_to_update = (datetime.datetime.now(), self.timer_entry.get(), int(self.elapsed_time), siklus_selesai, self.db_process_id)
            cursor.execute(query, data_to_update)
            conn.commit()
            print(f"Proses DB ID {self.db_process_id} difinalisasi dengan counter: {siklus_selesai}.")
        except Error as e:
            print(f"DB Update Error: {e}")
        finally:
            if conn.is_connected(): cursor.close(); conn.close()
            self.db_process_id = None

    def log_error_detection_to_db(self, posisi):
        if not self.db_process_id: return
        conn = get_db_connection()
        if not conn: return
        try:
            cursor = conn.cursor()
            query = ("INSERT INTO logdeteksi (id_proses, username, id_barcode, data_current, posisi_terdeteksi, kondisi, time_actual, timer) "
                     "VALUES (%s, %s, %s, %s, %s, %s, %s, %s)")
            data_to_insert = (self.db_process_id, self.wire_info_entries[0].get(), self.wire_info_entries[1].get(), self.wire_info_entries[2].get(), 
                              posisi, "salah", datetime.datetime.now(), self.timer_entry.get())
            cursor.execute(query, data_to_insert)
            conn.commit()
        except Error as e:
            print(f"DB Log Detection Error: {e}")
        finally:
            if conn.is_connected(): cursor.close(); conn.close()

    def pause_system(self):
        """Pauses or resumes the system and the timer."""
        if self.timer_running:
            if not self.timer_paused:
                self.timer_paused = True
                self.pause_start = datetime.datetime.now()
                self.pause_btn.configure(text="Resume")
                self.start_btn.configure(state="disabled")
                self.stop_blinking()
                self.update_status("Paused system")
            else:
                self.timer_paused = False
                pause_end = datetime.datetime.now()
                self.paused_time += (pause_end - self.pause_start).total_seconds()
                self.pause_btn.configure(text="Pause")
                self.start_btn.configure(state="disabled")
                self.start_blinking()
                self.update_status(f"Cycle {self.current_cycle}/{self.total_cycles}")
                self.update_timer()

    def update_status(self, text):
        """Updates the text in the status entry field."""
        self.status_entry.configure(state="normal")
        self.status_entry.delete(0, "end")
        self.status_entry.insert(0, text)
        self.status_entry.configure(state="readonly")

    def start_timer(self):
        """Starts the process timer."""
        if not self.timer_running:
            self.timer_running = True
            self.timer_paused = False
            self.start_time = datetime.datetime.now()
            self.paused_time = 0
            self.update_timer()

    def reset_timer(self):
        """Resets the timer to zero."""
        self.timer_running = False
        self.timer_paused = False
        self.start_time = None
        self.paused_time = 0
        self.elapsed_time = 0
        self.timer_entry.configure(state="normal")
        self.timer_entry.delete(0, "end")
        self.timer_entry.insert(0, "00:00:00")
        self.timer_entry.configure(state="readonly")
        self.pause_btn.configure(text="Pause")
        self.start_btn.configure(state="normal")

    def update_timer(self):
        """Updates the timer display every second."""
        if self.timer_running and not self.timer_paused:
            current_time = datetime.datetime.now()
            elapsed = (current_time - self.start_time).total_seconds() - self.paused_time
            self.elapsed_time = elapsed

            hours, remainder = divmod(int(elapsed), 3600)
            minutes, seconds = divmod(remainder, 60)
            time_str = f"{hours:02d}:{minutes:02d}:{seconds:02d}"

            self.timer_entry.configure(state="normal")
            self.timer_entry.delete(0, "end")
            self.timer_entry.insert(0, time_str)
            self.timer_entry.configure(state="readonly")

            self.after(1000, self.update_timer)

    def start_blinking(self):
        """Starts the blinking of the status LED."""
        if not self.blinking:
            self.blinking = True
            self._blink()

    def stop_blinking(self):
        """Stops the blinking of the status LED."""
        self.blinking = False
        self.led_canvas.itemconfig(self.led, fill="gray")

    def _blink(self):
        """Helper method for the blinking animation."""
        if self.blinking:
            current_color = self.led_canvas.itemcget(self.led, "fill")
            new_color = "green" if current_color == "gray" else "gray"
            self.led_canvas.itemconfig(self.led, fill=new_color)
            self.after(500, self._blink)

    def update_time(self):
        """Updates the actual time display every second."""
        try:
            if self.time_entry.winfo_exists():  # Periksa apakah widget masih ada
                now = datetime.datetime.now().strftime("%H:%M:%S | %d-%m-%Y")
                self.time_entry.configure(state="normal")
                self.time_entry.delete(0, "end")
                self.time_entry.insert(0, now)
                self.time_entry.configure(state="readonly")
                self.after(1000, self.update_time)
        except Exception as e:
            print(f"Error in update_time: {e}")  # Debugging
            return  # Hentikan jika ada error

    def classify_pipe(self, x, y, z, img, x_c, y_c, St_Aruco):
        """Classifies a detected object based on its coordinates and distance."""
        for label, coord in self.slot_data.items():
            if St_Aruco == 1:
                condition = (coord["x1"] <= x <= coord["x2"] and 
                            coord["y1"] <= y <= coord["y2"] and
                            coord["z_min"] <= z <= coord["z_max"])
            else:
                condition = (coord["x1"] <= x <= coord["x2"] and 
                            coord["y1"] <= y <= coord["y2"])

            if condition:
                # Tampilkan label di kamera
                cv2.putText(img, label, (x_c, y_c), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 0, 0), 2)
                
                # Dapatkan status LED saat ini
                led_list = self.leds_a if label.endswith('A') else self.leds_b
                current_led = next((led for led in led_list if led.cget("text") == label), None)
                
                if current_led:
                    current_color = current_led.cget("fg_color")
                    
                    # Tambahkan teks status di kamera
                    if current_color == "red":
                        cv2.putText(img, "SUDAH DIAMBIL", (x_c, y_c+20), 
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0,0,255), 1)
                    elif current_color == "gray":
                        cv2.putText(img, "TIDAK DIAMBIL/TIDAK TERSEDIA", (x_c, y_c+20),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255,0,0), 1)
                    
                    # Jika sistem aktif dan tidak pause
                    if self.system_started and not self.timer_paused and self.cycle_active:
                        if label not in self.detected_objects:
                            self.detected_objects.add(label)
                            self.update_led_color(label)
                        else:
                            # Deteksi berulang untuk LED merah dan abu-abu
                            if current_color == "red":
                                warning_msg = f"⚠️ Peringatan: Objek terdeteksi di {label} (kabel sudah diambil) - {datetime.datetime.now().strftime('%H:%M:%S')}"
                                self.add_history_message(warning_msg)
                            elif current_color == "gray":
                             if label != self.last_logged_error_slot:
                                warning_msg = f"⚠️ Peringatan: Objek terdeteksi di {label} (area seharusnya kosong) - {datetime.datetime.now().strftime('%H:%M:%S')}"
                                self.add_history_message(warning_msg)
                                self.log_error_detection_to_db(label)
                                self.last_logged_error_slot = label
                
                return True
        return False

    def update_led_color(self, label):
        """Updates the color of the corresponding LED indicator for selected group."""
        if label.endswith(self.current_group):  # Hanya proses group yang aktif
            led_list = self.leds_a if self.current_group == 'A' else self.leds_b
            
            for led in led_list:
                if led.cget("text") == label:
                    current_color = led.cget("fg_color")
                    
                    # Jika LED hijau (kabel belum diambil)
                    if current_color == "green":
                        led.configure(fg_color="red")  # Ubah ke merah
                        success_msg = f"✅ Kabel {label} berhasil diambil - {datetime.datetime.now().strftime('%H:%M:%S')}"
                        self.add_history_message(success_msg)
                        self.last_logged_error_slot = None
                        self.check_cycle_completion()
                        return
                    
                    # Jika LED merah (kabel sudah diambil)
                    elif current_color == "red":
                     if label != self.last_logged_error_slot: 
                        warning_msg = f"⚠️ Peringatan: Objek terdeteksi di {label} (kabel sudah diambil) - {datetime.datetime.now().strftime('%H:%M:%S')}"
                        self.add_history_message(warning_msg, 1000) #jeda 1000ms
                        self.log_error_detection_to_db(label)
                        self.last_logged_error_slot = label
                        return
                    
                    # Jika LED abu-abu (tidak ada kabel)
                    elif current_color == "gray":
                     if label != self.last_logged_error_slot:
                        warning_msg = f"⚠️ Peringatan: Objek terdeteksi di {label} (area seharusnya kosong) - {datetime.datetime.now().strftime('%H:%M:%S')}"
                        self.add_history_message(warning_msg, 1000) #jeda 1000ms
                        self.log_error_detection_to_db(label)
                        self.last_logged_error_slot = label
                        return

    def on_closing(self):
        """Handles the window closing event."""
        self.stop_event.set()
        if self.camera_thread is not None:
            self.camera_thread.join()
        if self.detection_thread is not None:
            self.detection_thread.join()
        if hasattr(self, 'cap') and self.cap is not None and self.cap.isOpened():
            self.cap.release()
        
        # Hentikan semua scheduled events
        self.after_cancel(self._after_id) if hasattr(self, '_after_id') else None
        self.destroy()

    def complete_system(self):
        """Complete all cycles with confirmation and clear inputs"""
        if not self.system_started:
            self.update_status("System not started")
            return
            
        # Hanya tampilkan message box di complete_system
        confirm = messagebox.askyesno("Complete System", 
                                    "Are you sure you want to complete all cycles and clear inputs?",
                                    parent=self)
        if confirm:
            # Cukup panggil fungsi reset_system yang sudah lengkap dan benar.
            # Fungsi ini akan otomatis memanggil finish_db_process() terlebih dahulu.
            self.reset_system()
        
        # Clear history and barcode info
        self.history_text.configure(state="normal")
        self.history_text.delete("1.0", "end")
        self.history_text.configure(state="disabled")
        
        self.barcode_info_text.configure(state="normal")
        self.barcode_info_text.delete("1.0", "end")
        self.barcode_info_text.configure(state="disabled")

        # Mark all cycles as completed
        self.current_cycle = self.total_cycles
        self.update_status("All cycles completed")
        
        # Clear input fields
        self.wire_info_entries[0].configure(state="normal")  # User field
        self.wire_info_entries[0].delete(0, "end")
        
        self.wire_info_entries[1].configure(state="normal")  # Barcode field
        self.wire_info_entries[1].delete(0, "end")
        
        # Reset display
        self.counter_entry.configure(state="normal")
        self.counter_entry.delete(0, "end")
        self.counter_entry.insert(0, "0")
        self.counter_entry.configure(state="readonly")
        
        # Reset data fields
        self.wire_info_entries[2].configure(state="normal")  # Current data
        self.wire_info_entries[2].delete(0, "end")
        self.wire_info_entries[2].configure(state="readonly")
        
        self.wire_info_entries[3].configure(state="normal")  # Remaining
        self.wire_info_entries[3].delete(0, "end")
        self.wire_info_entries[3].configure(state="readonly")

        self.counter_entry.configure(state="normal") #counter
        self.counter_entry.delete(0, "end")
        self.counter_entry.configure(state="readonly")
        
        self.reset_led_colors()
        self.stop_blinking()
        self.reset_timer()
    
        # Update system state
        self.start_btn.configure(state="normal")
        self.home_btn.configure(state="normal")
        self.info_btn.configure(state="normal")
        self.cycle_active = False
        self.system_started = False
            
    def add_history_message(self, message, delay=0):
        """Add a message to the history box with optional delay"""
        def add_message():
            self.history_text.configure(state="normal")
            self.history_text.insert("end", message + "\n")
            self.history_text.configure(state="disabled")
            self.history_text.see("end")
        
        if delay > 0:
            self.after(delay, add_message)
        else:
            add_message()

    def add_barcode_info(self, info):
        self.barcode_info_text.configure(state="normal")
        self.barcode_info_text.delete("1.0", "end")
        self.barcode_info_text.insert("end", info)
        self.barcode_info_text.configure(state="disabled")
        
    def run_django_server(self):
         # --- PENAMBAHAN: Cek Koneksi Database (XAMPP) ---
        print("Mencoba menghubungkan ke database untuk memeriksa status XAMPP...")
        conn = get_db_connection()
        if conn is None:
            self.update_status("Database (XAMPP) tidak aktif!")
            messagebox.showerror("Koneksi Gagal", "Tidak bisa terhubung ke database. Pastikan XAMPP dan modul Apache & MySQL sudah berjalan.")
            return # Hentikan fungsi jika DB tidak aktif
        else:
            conn.close() # Langsung tutup koneksi setelah berhasil cek
            print("Koneksi database berhasil. Melanjutkan pengecekan port...")
        # --- AKHIR PENAMBAHAN ---
        """Memeriksa port dan mengubah tombol menjadi 'Stop' jika sudah berjalan."""
        if self.is_port_in_use(8000):
            self.update_status("Server sudah berjalan (Port 8000 digunakan).")
            print("Operasi dibatalkan: Port 8000 sudah digunakan oleh server lain.")
            messagebox.showwarning("Peringatan", "Server terdeteksi sudah berjalan dari sesi sebelumnya. Tombol kini berfungsi sebagai 'Stop Server'.")
            
            # Langsung ubah tombol menjadi tombol Stop
            self.django_btn.configure(text="Stop Server", command=self.stop_django_server)
            return

        # Jika port bebas, baru jalankan server
        try:
            python_executable = r"C:\Users\asus\OneDrive\Documents\django berdikari\venv\Scripts\python.exe"
            manage_py_path = r"C:\Users\asus\OneDrive\Documents\django berdikari\dashboard_project\manage.py"
            command = [python_executable, manage_py_path, "runserver", "0.0.0.0:8000"]
            
            self.django_process = subprocess.Popen(command, creationflags=subprocess.CREATE_NO_WINDOW)
            
            self.update_status("Server sedang berjalan...")
            print("Server dimulai di latar belakang.")

            self.django_btn.configure(text="Stop Server", command=self.stop_django_server)
            
        except Exception as e:
            self.update_status(f"Gagal memulai server: {e}")
            print(f"Error saat mencoba memulai server: {e}")


    def stop_django_server(self):
        """Menghentikan proses server, baik yang dimulai dari sesi ini maupun sesi sebelumnya."""
        pid_to_kill = None

        # Prioritas 1: Gunakan PID yang tersimpan jika ada
        if self.django_process and self.django_process.poll() is None:
            pid_to_kill = self.django_process.pid
            print(f"Menggunakan PID tersimpan: {pid_to_kill}")
        else:
            # Prioritas 2: Cari PID berdasarkan port 8000 jika tidak ada PID tersimpan
            print("Tidak ada PID tersimpan. Mencari proses yang menggunakan port 8000...")
            try:
                # Jalankan netstat untuk mencari koneksi di port 8000
                result = subprocess.run(
                    ['netstat', '-aon'],
                    capture_output=True, text=True, check=True,
                    creationflags=subprocess.CREATE_NO_WINDOW
                )
                
                # Cari baris yang mengandung "LISTENING" dan port "8000"
                for line in result.stdout.splitlines():
                    if "8000" in line and "LISTENING" in line:
                        # Gunakan regex untuk mengekstrak PID di akhir baris
                        match = re.search(r'(\d+)$', line.strip())
                        if match:
                            pid_to_kill = match.group(1)
                            print(f"Ditemukan proses dengan PID {pid_to_kill} di port 8000.")
                            break
            except Exception as e:
                print(f"Gagal mencari PID di port 8000: {e}")
                self.update_status("Gagal mencari server.")
                return

        # Jika PID ditemukan (dari mana pun sumbernya), hentikan prosesnya
        if pid_to_kill:
            print(f"Mencoba menghentikan server Django dengan PID: {pid_to_kill}")
            try:
                subprocess.run(
                    ['taskkill', '/F', '/T', '/PID', str(pid_to_kill)],
                    check=True,
                    creationflags=subprocess.CREATE_NO_WINDOW
                )
                self.update_status("Server berhasil dimatikan.")
                print("Server telah dihentikan.")
            except Exception as e:
                print(f"Gagal menghentikan proses dengan PID {pid_to_kill}: {e}")
                self.update_status(f"Gagal mematikan server.")
            finally:
                self.django_process = None
                self.django_btn.configure(text="Run Server", command=self.run_django_server)
        else:
            print("Tidak ada proses server yang aktif untuk dihentikan.")
            self.update_status("Tidak ada server yang berjalan.")
            self.django_process = None
            self.django_btn.configure(text="Run Server", command=self.run_django_server)

    def is_port_in_use(self, port: int) -> bool:
        """Memeriksa apakah port lokal sudah digunakan dengan metode connect."""
        import socket
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            # Atur timeout agar tidak menunggu terlalu lama
            s.settimeout(0.5)
            # connect_ex() akan mengembalikan 0 jika koneksi berhasil (artinya port TERISI)
            # dan akan mengembalikan kode error jika koneksi gagal (artinya port KOSONG).
            try:
                if s.connect_ex(('127.0.0.1', port)) == 0:
                    return True # Port sedang digunakan
            except Exception:
                return False # Terjadi error lain, anggap port tidak digunakan
        return False # Port bebas

if __name__ == "__main__":
    app = App()
    app.protocol("WM_DELETE_WINDOW", app.on_closing)
    app.mainloop()
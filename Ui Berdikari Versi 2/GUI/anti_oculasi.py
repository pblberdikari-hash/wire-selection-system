# multi_hand_track.py
import cv2
import threading
import time
import numpy as np
from ultralytics import YOLO
import tkinter as tk
from PIL import Image, ImageTk
import torch
import random

# optional: use scipy Hungarian for optimal assignment
try:
    from scipy.optimize import linear_sum_assignment
    _HAS_SCIPY = True
except Exception:
    _HAS_SCIPY = False

# ------------------------
# CONFIG
# ------------------------
CAM_INDEX = 0
CAP_W, CAP_H, CAP_FPS = 640, 480, 120
INFER_IMG_SIZE = 640
CONF_THRESH = 0.30
IOU_MATCH_THRESH = 0.3    # min IOU to accept assignment
MAX_MISSES = 30           # frames without detection before deleting a track
MIN_HITS = 1              # min hits before a track is confirmed (optional)
DEVICE = 'cuda' if torch.cuda.is_available() else 'cpu'
MODEL_PATH = "yolo11n.pt"  # adjust: path to your hand-specific model

# ------------------------
# UTIL: IOU and letterbox
# ------------------------
def iou_xyxy(a, b):
    # a,b: [x1,y1,x2,y2]
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    inter_x1 = max(ax1, bx1)
    inter_y1 = max(ay1, by1)
    inter_x2 = min(ax2, bx2)
    inter_y2 = min(ay2, by2)
    iw = max(0, inter_x2 - inter_x1)
    ih = max(0, inter_y2 - inter_y1)
    inter = iw * ih
    area_a = max(0, ax2 - ax1) * max(0, ay2 - ay1)
    area_b = max(0, bx2 - bx1) * max(0, by2 - by1)
    union = area_a + area_b - inter + 1e-6
    return inter / union

def letterbox(img, new_shape=(INFER_IMG_SIZE, INFER_IMG_SIZE), color=(114,114,114)):
    # returns resized image, scale ratio, pad (left, top)
    shape = img.shape[:2]  # h, w
    if isinstance(new_shape, int):
        new_shape = (new_shape, new_shape)
    r = min(new_shape[0] / shape[0], new_shape[1] / shape[1])
    new_unpad = (int(round(shape[1] * r)), int(round(shape[0] * r)))
    dw = new_shape[1] - new_unpad[0]
    dh = new_shape[0] - new_unpad[1]
    dw /= 2; dh /= 2
    if shape[::-1] != new_unpad:
        img = cv2.resize(img, new_unpad, interpolation=cv2.INTER_AREA)
    top, bottom = int(round(dh - 0.1)), int(round(dh + 0.1))
    left, right = int(round(dw - 0.1)), int(round(dw + 0.1))
    img = cv2.copyMakeBorder(img, top, bottom, left, right, cv2.BORDER_CONSTANT, value=color)
    return img, r, (left, top)

# ------------------------
# Kalman for center [x,y,vx,vy]
# ------------------------
class Kalman2D:
    def __init__(self):
        self.x = np.zeros((4,1), dtype=np.float32)   # state vector
        self.P = np.eye(4, dtype=np.float32) * 100.
        self.Q = np.eye(4, dtype=np.float32) * 0.01
        self.R = np.eye(2, dtype=np.float32) * 5.0
        self.last_time = None
        self.init = False

    def predict(self, dt):
        F = np.array([[1,0,dt,0],
                      [0,1,0,dt],
                      [0,0,1,0],
                      [0,0,0,1]], dtype=np.float32)
        self.x = F @ self.x
        self.P = F @ self.P @ F.T + self.Q

    def correct(self, z):
        # z: [x, y] column vector
        H = np.array([[1,0,0,0],
                      [0,1,0,0]], dtype=np.float32)
        S = H @ self.P @ H.T + self.R
        K = self.P @ H.T @ np.linalg.inv(S)
        y = z - (H @ self.x)
        self.x = self.x + K @ y
        I = np.eye(4, dtype=np.float32)
        self.P = (I - K @ H) @ self.P

    def step(self, meas_xy=None):
        t = time.time()
        if not self.init:
            self.last_time = t
            if meas_xy is not None:
                self.x[0,0] = meas_xy[0]
                self.x[1,0] = meas_xy[1]
            self.init = True
            return self.x.copy()
        dt = max(1e-3, t - self.last_time)
        self.last_time = t
        self.predict(dt)
        if meas_xy is not None:
            z = np.array([[meas_xy[0]],[meas_xy[1]]], dtype=np.float32)
            self.correct(z)
        return self.x.copy()

# ------------------------
# Track class
# ------------------------
class Track:
    _next_id = 0
    def __init__(self, bbox_xyxy, conf):
        self.id = Track._next_id
        Track._next_id += 1
        self.kf = Kalman2D()
        cx = (bbox_xyxy[0] + bbox_xyxy[2]) / 2.0
        cy = (bbox_xyxy[1] + bbox_xyxy[3]) / 2.0
        self.kf.step(meas_xy=(cx, cy))
        self.bbox = bbox_xyxy  # last bbox (xyxy)
        self.conf = conf
        self.hits = 1
        self.misses = 0
        self.color = tuple([int(x) for x in np.random.randint(0,255,3)])
        self.last_update_time = time.time()

    def predict(self):
        x = self.kf.step(meas_xy=None)
        cx, cy = float(x[0,0]), float(x[1,0])
        # shift bbox center to predicted center (preserve width/height)
        w = self.bbox[2] - self.bbox[0]
        h = self.bbox[3] - self.bbox[1]
        x1 = cx - w/2.0
        y1 = cy - h/2.0
        x2 = cx + w/2.0
        y2 = cy + h/2.0
        self.bbox = [x1, y1, x2, y2]
        return self.bbox

    def update(self, bbox_xyxy, conf):
        cx = (bbox_xyxy[0] + bbox_xyxy[2]) / 2.0
        cy = (bbox_xyxy[1] + bbox_xyxy[3]) / 2.0
        self.kf.step(meas_xy=(cx, cy))
        self.bbox = bbox_xyxy
        self.conf = conf
        self.hits += 1
        self.misses = 0
        self.last_update_time = time.time()

    def miss(self):
        self.misses += 1
        self.kf.step(meas_xy=None)
        self.last_update_time = time.time()

# ------------------------
# Camera thread
# ------------------------
class CameraThread:
    def __init__(self, index=CAM_INDEX, w=CAP_W, h=CAP_H, fps=CAP_FPS):
        self.cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, w)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, h)
        self.cap.set(cv2.CAP_PROP_FPS, fps)
        self.frame = None
        self.lock = threading.Lock()
        self.stopped = False
        self.fps = 0.0
        self._t0 = time.time()

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()
        return self

    def run(self):
        cnt = 0
        while not self.stopped:
            ok, f = self.cap.read()
            if ok:
                with self.lock:
                    self.frame = f
                cnt += 1
                if cnt % 30 == 0:
                    t = time.time()
                    self.fps = 30.0 / max(1e-6, (t - self._t0))
                    self._t0 = t
            else:
                time.sleep(0.002)

    def read(self):
        with self.lock:
            return None if self.frame is None else self.frame.copy()

    def stop(self):
        self.stopped = True
        self.cap.release()

# ------------------------
# Inference + Tracking thread (multi object)
# ------------------------
class InferenceMultiThread:
    def __init__(self, camera: CameraThread, model_path=MODEL_PATH):
        self.camera = camera
        self.device = DEVICE
        self.model = YOLO(model_path)  # model will run on device set in call
        self.tracks = []  # list[Track]
        self.lock = threading.Lock()
        self.result_frame = None
        self.stopped = False
        self.fps = 0.0
        self.latency_ms = 0.0
        self.conf_avg = 0.0

    def start(self):
        threading.Thread(target=self.run, daemon=True).start()
        return self

    def _extract_boxes(self, res):
        # returns list of (xyxy, conf)
        boxes = []
        if res is None:
            return boxes
        # ultralytics result: res[0].boxes -> attributes .xyxy, .conf ; sometimes already numpy
        try:
            dets = res[0].boxes
            if dets is None or len(dets) == 0:
                return boxes
            # handle torch tensors or numpy
            xyxy = dets.xyxy
            confs = dets.conf
            xyxy_arr = xyxy.cpu().numpy() if hasattr(xyxy, 'cpu') else np.array(xyxy)
            confs_arr = confs.cpu().numpy() if hasattr(confs, 'cpu') else np.array(confs)
            for i in range(len(xyxy_arr)):
                boxes.append((xyxy_arr[i].tolist(), float(confs_arr[i])))
        except Exception:
            # fallback: parse res[0].boxes.xyxy if structure differs
            try:
                for b in res[0].boxes.xyxy:
                    arr = np.array(b).astype(float)
                    boxes.append((arr.tolist(), 1.0))
            except Exception:
                pass
        return boxes

    def _match_dets_to_tracks(self, det_boxes, tracks):
        # det_boxes: list of xyxy
        # tracks: list of Track objects (with predicted bbox)
        if len(tracks) == 0:
            return {}, set(range(len(det_boxes))), set()
        if len(det_boxes) == 0:
            return {}, set(), set(range(len(tracks)))

        # build cost matrix = 1 - IOU (lower better)
        cost = np.ones((len(tracks), len(det_boxes)), dtype=np.float32)
        for i, tr in enumerate(tracks):
            tb = tr.bbox
            for j, (db, conf) in enumerate(det_boxes):
                cost[i, j] = 1.0 - iou_xyxy(tb, db)

        # assignment
        assigned_tracks = {}
        if _HAS_SCIPY:
            row_ind, col_ind = linear_sum_assignment(cost)
            for r, c in zip(row_ind, col_ind):
                if cost[r, c] <= (1.0 - IOU_MATCH_THRESH):
                    assigned_tracks[r] = c
        else:
            # greedy: for each detection, find best track (if IOU > thresh), then remove
            cost_copy = cost.copy()
            while True:
                i, j = np.unravel_index(cost_copy.argmin(), cost_copy.shape)
                minval = cost_copy[i, j]
                if not np.isfinite(minval):
                    break
                if minval <= (1.0 - IOU_MATCH_THRESH):
                    assigned_tracks[i] = j
                    cost_copy[i, :] = np.inf
                    cost_copy[:, j] = np.inf
                else:
                    break

        assigned_det_idxs = set(assigned_tracks.values())
        unassigned_det = set(range(len(det_boxes))) - assigned_det_idxs
        unassigned_tr = set(range(len(tracks))) - set(assigned_tracks.keys())
        return assigned_tracks, unassigned_det, unassigned_tr

    def run(self):
        t0 = time.time()
        count = 0
        while not self.stopped:
            frame = self.camera.read()
            if frame is None:
                time.sleep(0.001)
                continue

            t_in = time.time()
            img, r, (dx, dy) = letterbox(frame, (INFER_IMG_SIZE, INFER_IMG_SIZE))
            res = self.model.predict(img, imgsz=INFER_IMG_SIZE, conf=CONF_THRESH,
                                     verbose=False, device=self.device)
            dets = self._extract_boxes(res)  # list of (xyxy, conf) in letterboxed coords

            # map dets back to original frame coords and center
            mapped_dets = []
            for (xyxy, conf) in dets:
                x1, y1, x2, y2 = xyxy
                # unpad and unscale
                cx = ((x1 + x2) / 2.0 - dx) / r
                cy = ((y1 + y2) / 2.0 - dy) / r
                w = (x2 - x1) / r
                h = (y2 - y1) / r
                ox1 = (x1 - dx) / r
                oy1 = (y1 - dy) / r
                ox2 = (x2 - dx) / r
                oy2 = (y2 - dy) / r
                mapped_dets.append(([ox1, oy1, ox2, oy2], conf))

            # predict existing tracks (advance KF)
            with self.lock:
                for tr in self.tracks:
                    tr.predict()

                # matching
                assigned, unassigned_dets, unassigned_tracks = self._match_dets_to_tracks(mapped_dets, self.tracks)

                # update assigned tracks
                for tr_idx, det_idx in assigned.items():
                    bbox, conf = mapped_dets[det_idx]
                    self.tracks[tr_idx].update(bbox, conf)

                # mark unassigned tracks as missed
                for tr_idx in unassigned_tracks:
                    self.tracks[tr_idx].miss()

                # create new tracks for unassigned detections
                for det_idx in unassigned_dets:
                    bbox, conf = mapped_dets[det_idx]
                    newt = Track(bbox, conf)
                    self.tracks.append(newt)

                # remove dead tracks
                self.tracks = [t for t in self.tracks if t.misses <= MAX_MISSES]

                # prepare overlay frame
                out = frame.copy()
                avg_conf = 0.0
                for t in self.tracks:
                    x1,y1,x2,y2 = [int(v) for v in t.bbox]
                    cv2.rectangle(out, (x1,y1), (x2,y2), t.color, 2)
                    cv2.putText(out, f"ID:{t.id} H:{t.hits} M:{t.misses}", (x1, max(0,y1-6)),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, t.color, 2)
                    cx = int((x1 + x2)/2)
                    cy = int((y1 + y2)/2)
                    cv2.circle(out, (cx, cy), 4, t.color, -1)
                    avg_conf += t.conf
                avg_conf = (avg_conf / len(self.tracks)) if len(self.tracks) > 0 else 0.0

                self.result_frame = out
                self.conf_avg = avg_conf

            t_out = time.time()
            self.latency_ms = (t_out - t_in) * 1000.0
            count += 1
            if count % 20 == 0:
                now = time.time()
                self.fps = 20.0 / max(1e-6, now - t0)
                t0 = now

    def stop(self):
        self.stopped = True

# ------------------------
# Tkinter UI
# ------------------------
class App:
    def __init__(self, cam: CameraThread, inference: InferenceMultiThread):
        self.cam = cam
        self.inf = inference
        self.root = tk.Tk()
        self.root.title("Multi-Hand Tracking (YOLO + Kalman)")
        self.lbl = tk.Label(self.root)
        self.lbl.grid(row=0, column=0, padx=5, pady=5)
        panel = tk.Frame(self.root)
        panel.grid(row=0, column=1, sticky='ns', padx=5, pady=5)
        self.var_cam = tk.StringVar()
        self.var_inf = tk.StringVar()
        self.var_lat = tk.StringVar()
        self.var_conf = tk.StringVar()
        tk.Label(panel, text="Metrics", font=("Segoe UI", 10, "bold")).pack(anchor='w')
        tk.Label(panel, textvariable=self.var_cam).pack(anchor='w')
        tk.Label(panel, textvariable=self.var_inf).pack(anchor='w')
        tk.Label(panel, textvariable=self.var_lat).pack(anchor='w')
        tk.Label(panel, textvariable=self.var_conf).pack(anchor='w')
        tk.Button(panel, text="Quit", command=self.on_close).pack(pady=(10,0))
        self.root.bind("<Escape>", lambda e: self.on_close())
        self.update_loop()

    def update_loop(self):
        frame = None
        if self.inf.result_frame is not None:
            frame = self.inf.result_frame
        else:
            frame = self.cam.read()
        if frame is not None:
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            im = Image.fromarray(rgb)
            imgtk = ImageTk.PhotoImage(image=im)
            self.lbl.imgtk = imgtk
            self.lbl.configure(image=imgtk)
        self.var_cam.set(f"Camera FPS: {self.cam.fps:5.1f}")
        self.var_inf.set(f"Infer FPS:   {self.inf.fps:5.1f}")
        self.var_lat.set(f"Latency:     {self.inf.latency_ms:6.1f} ms")
        self.var_conf.set(f"Avg Conf:    {self.inf.conf_avg:4.2f}  SciPy:{_HAS_SCIPY}")
        self.root.after(10, self.update_loop)

    def on_close(self):
        self.cam.stop()
        self.inf.stop()
        self.root.destroy()

    def run(self):
        self.root.mainloop()

# ------------------------
# Main
# ------------------------
def main():
    print(f"[INFO] Device: {DEVICE}  SciPy available: {_HAS_SCIPY}")
    cam = CameraThread().start()
    time.sleep(0.5)
    inf = InferenceMultiThread(cam, MODEL_PATH).start()
    app = App(cam, inf)
    app.run()

if __name__ == "__main__":
    main()

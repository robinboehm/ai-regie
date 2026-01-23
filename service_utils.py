# service_utils.py - Utility-Funktionen

# -------------------
# imports
# -------------------
import os
import yaml
import cv2
import numpy as np
from datetime import datetime
from var_constants import *

# -------------------
# Programmstart
# -------------------

# -------------------
# Config helpers
# -------------------
def load_config():
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r") as f:
            return yaml.safe_load(f) or {}
    return {}

def save_config(cfg):
    with open(CONFIG_PATH, "w") as f:
        yaml.dump(cfg, f)

# -------------------
# Utility / Math
# -------------------
def timestamp_str():
    return datetime.now().strftime("%H:%M:%S")

def order_corners_for_homography(corners):
    corners_np = np.array(corners, dtype=np.float32)
    if corners_np.shape[0] != 4:
        raise ValueError("order_corners_for_homography expects exactly 4 corners.")
    x = corners_np[:,0]
    y = corners_np[:,1]
    top_idx = np.argsort(y)[:2]
    bottom_idx = np.argsort(y)[2:]
    if x[top_idx[0]] < x[top_idx[1]]:
        top_left, top_right = corners_np[top_idx[0]], corners_np[top_idx[1]]
    else:
        top_left, top_right = corners_np[top_idx[1]], corners_np[top_idx[0]]
    if x[bottom_idx[0]] < x[bottom_idx[1]]:
        bottom_left, bottom_right = corners_np[bottom_idx[0]], corners_np[bottom_idx[1]]
    else:
        bottom_left, bottom_right = corners_np[bottom_idx[1]], corners_np[bottom_idx[0]]
    return [top_left.tolist(), top_right.tolist(), bottom_left.tolist(), bottom_right.tolist()]

def get_ball_position(corners, ball, y_offset=0.0):
    src_pts = np.array(corners, dtype=np.float32)
    dst_pts = np.array([[0.0,0.0],[TABLE_WIDTH,0.0],[0.0,TABLE_LENGTH],[TABLE_WIDTH,TABLE_LENGTH]], dtype=np.float32)
    H, mask = cv2.findHomography(src_pts, dst_pts)
    if H is None:
        raise RuntimeError("Homography konnte nicht berechnet werden.")
    ball_pt = np.array([[[float(ball[0]), float(ball[1])]]], dtype=np.float32)
    try:
        real_pt = cv2.perspectiveTransform(ball_pt, H)
        x = float(real_pt[0][0][0]); y = float(real_pt[0][0][1])
    except Exception as e:
        raise RuntimeError(f"perspectiveTransform failed: {e}")
    y = max(0.0, y - float(y_offset))
    return x, y

def point_in_area(x, y, area_coords):
    if not area_coords:
        return False
    (x1,y1),(x2,y2),(x3,y3),(x4,y4) = area_coords
    min_x, max_x = min(x1,x2,x3,x4), max(x1,x2,x3,x4)
    min_y, max_y = min(y1,y2,y3,y4), max(y1,y2,y3,y4)
    return (min_x <= x <= max_x) and (min_y <= y <= max_y)
# service_utils.py - Ende 
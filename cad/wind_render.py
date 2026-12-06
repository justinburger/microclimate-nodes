"""Render pictures of the wind speed node from the STL files in out/.

    ../.venv/bin/python wind_render.py

Uses the node's render.py for the actors and the gateway's shot(). The board, AA holder,
bearings, axle screw, magnet, reed switch and stake are stand-ins drawn by wind.py.
The rotor is shown turned so that its magnet is beside the reed switch.
"""
import gateway_render as gr
import render
import wind as w
from params import *  # noqa: F401,F403
from thnode_params import *  # noqa: F401,F403
from wind_params import *  # noqa: F401,F403

render.COLORS.update({
    "wind_body": (0.93, 0.93, 0.90), "wind_lid": (0.22, 0.24, 0.27), "wind_rotor": (0.86, 0.90, 0.84), "wind_cap": (0.86, 0.90, 0.84),
    "wind_spacer": (0.95, 0.55, 0.20), "wind_ref_board": (0.16, 0.50, 0.32), "wind_ref_battery": (0.80, 0.62, 0.22),
    "wind_ref_bearings": (0.55, 0.58, 0.62), "wind_ref_axle": (0.30, 0.32, 0.35), "wind_ref_magnet": (0.80, 0.15, 0.15),
    "wind_ref_reed": (0.15, 0.45, 0.85), "wind_ref_post": (0.62, 0.64, 0.67),
})
INSIDE = ["wind_lid", "wind_ref_board", "wind_ref_battery", "wind_ref_reed"]
AXLE = ["wind_spacer", "wind_ref_bearings", "wind_ref_axle"]
ROTOR = ["wind_rotor", "wind_cap", "wind_ref_magnet"]

if __name__ == "__main__":
    top = w.Z_HEAD_TOP + 2
    mid = top / 2
    gr.shot("wind_view.png", ["wind_body"] + INSIDE + ROTOR + ["wind_ref_post"], (260, -300, 170), (0, 8, mid - 10), 150,
            size=(1100, 1400))
    gr.shot("wind_view_back.png", ["wind_body", "wind_lid"] + ROTOR, (-220, 320, 150), (0, 8, mid), 125, size=(1100, 1300))
    # cut on the centre plane, looking west: the post side is on the right
    gr.shot("wind_view_section.png", ["wind_body"] + INSIDE + ROTOR + AXLE, (300, 0, 0), (0, 6, mid), 100,
            clip=((0.01, 0, 0), (-1, 0, 0)), size=(1100, 1400))
    # the top of the tower, the bearings and the magnet beside the reed
    gr.shot("wind_view_section_top.png", ["wind_body"] + INSIDE + ROTOR + AXLE, (300, 0, 0), (0, 6, 112), 42,
            clip=((0.01, 0, 0), (-1, 0, 0)), size=(1100, 1300))
    gr.shot("wind_view_rotor.png", ROTOR, (150, -220, 260), (0, 0, w.Z_ROTOR + 22), 88, size=(1200, 1000))
    gr.shot("wind_view_rotor_under.png", ["wind_rotor", "wind_ref_magnet"], (150, -220, -240), (0, 0, w.Z_ROTOR + 22), 88,
            size=(1200, 1000))
    gr.shot("wind_view_lid.png", INSIDE, (170, -230, 200), (0, -2, 45), 82, size=(1000, 1300))
    lift, lift2, drop = 70, 135, -125
    gr.shot("wind_view_exploded.png", ["wind_body"] + INSIDE + ROTOR + AXLE, (260, -300, 150), (0, 0, mid + 10), 300, size=(760, 1900),
            move={"wind_rotor": (0, 0, lift), "wind_ref_magnet": (0, 0, lift), "wind_cap": (0, 0, lift2), "wind_spacer": (0, 0, lift2 - 30),
                  "wind_ref_bearings": (0, 0, lift2 - 30), "wind_ref_axle": (0, 0, lift2 - 30),
                  "wind_lid": (0, 0, drop), "wind_ref_board": (0, 0, drop), "wind_ref_battery": (0, 0, drop), "wind_ref_reed": (0, 0, drop)},
            marks={"1 cap": (8, -8, top + lift2), "2 axle": (6, -6, w.Z_B1T + lift2 - 30), "3 rotor": (0, -W_CUP_RC, w.Z_ROTOR + 20 + lift),
                   "4 body": (0, -TH_R, 22), "5 reed": (0, W_MAST_YN, w.Z_REED + drop), "6 lid": (TH_R - 6, -8, drop)})

"""Render pictures of the temperature and humidity node from the STL files in out/.

    ../.venv/bin/python thnode_render.py

Uses the node's render.py for the actors and the gateway's shot(). The carrier, board,
AA holder and stake are stand-ins drawn by thnode.py, there to show how the parts sit.
"""
import gateway_render as gr
import render
from params import *  # noqa: F401,F403
from thnode_params import *  # noqa: F401,F403
import thnode as th

render.COLORS.update({
    "th_body_post": (0.93, 0.93, 0.90), "th_body_hang": (0.93, 0.93, 0.90), "th_lid": (0.22, 0.24, 0.27),
    "th_shield": (0.86, 0.90, 0.84), "th_ref_carrier": (0.35, 0.55, 0.75), "th_ref_board": (0.16, 0.50, 0.32),
    "th_ref_battery": (0.80, 0.62, 0.22), "th_ref_post": (0.62, 0.64, 0.67),
    "th_body_wood": (0.93, 0.93, 0.90), "th_ref_wood_post": (0.66, 0.52, 0.36), "th_ref_round_post": (0.66, 0.52, 0.36),
    "th_ref_wood_screws": (0.35, 0.37, 0.40), "th_ref_drivers": (0.85, 0.35, 0.20),
})
INSIDE = ["th_lid", "th_ref_board", "th_ref_battery"]
UNDER = ["th_shield", "th_ref_carrier"]

if __name__ == "__main__":
    zt, z_att0, atts, z_bot = __import__("node")._shield_z()
    mid = (th.Z_TOP + z_bot) / 2
    # post-mounted, from the south-east: the stake behind, the shield below
    gr.shot("th_view_post.png", ["th_body_post"] + INSIDE + UNDER + ["th_ref_post"], (260, -300, 150), (0, 8, mid), 150,
            size=(1000, 1400))
    # the saddle side
    gr.shot("th_view_post_back.png", ["th_body_post", "th_lid"] + UNDER, (-220, 320, 120), (0, 8, mid), 132, size=(1000, 1300))
    # hanging
    gr.shot("th_view_hang.png", ["th_body_hang"] + INSIDE + UNDER, (260, -300, 150), (0, 0, mid + 10), 132, size=(1000, 1400))
    # cut on the centre plane, looking west (post side on the right)
    gr.shot("th_view_section.png", ["th_body_post"] + INSIDE + UNDER, (300, 0, 0), (0, 8, mid), 122,
            clip=((0.01, 0, 0), (-1, 0, 0)), size=(1000, 1400))
    gr.shot("th_view_section_hang.png", ["th_body_hang"] + INSIDE + UNDER, (300, 0, 0), (0, 0, mid + 10), 132,
            clip=((0.01, 0, 0), (-1, 0, 0)), size=(1000, 1400))
    # the loaded lid on its own, from the south-east and above
    gr.shot("th_view_lid.png", INSIDE, (170, -230, 260), (0, -2, 22), 66, size=(1100, 1000))
    gr.shot("th_view_lid_bare.png", ["th_lid"], (170, -230, 260), (0, -2, 22), 66, size=(1100, 1000))
    # exploded: body lifted, shield and carrier dropped
    lift = 95
    gr.shot("th_view_exploded.png", ["th_body_hang"] + INSIDE + UNDER, (260, -300, 140), (0, 0, mid + 15), 250, size=(720, 1700),
            move={"th_body_hang": (0, 0, lift), "th_shield": (0, 0, -55), "th_ref_carrier": (0, 0, -120)},
            marks={"1 body": (0, -TH_R, 20 + lift), "2 board": (10, TH_DECK_Y, MCU_DECK + 6), "3 battery": (0, TH_BAT_BACK_Y - 16, 20),
                   "4 lid": (TH_R - 6, -8, 0), "5 shield": (0, -SH_RO, -60 - 55), "6 carrier": (0, -22, z_bot - 120)})
    # screwed to a wooden post: on a 4 x 4, from the front and side; the plate and its rails from behind; on a round post from above
    wmid = (TH_WP_TOP + z_bot) / 2
    gr.shot("th_view_wood.png", ["th_body_wood"] + INSIDE + UNDER + ["th_ref_wood_post", "th_ref_wood_screws"], (-300, -230, 170),
            (0, 40, wmid), 175, size=(1100, 1400))
    gr.shot("th_view_wood_back.png", ["th_body_wood", "th_lid"] + UNDER + ["th_ref_wood_screws"], (190, 330, 150), (0, 20, wmid), 150,
            size=(1000, 1400))
    gr.shot("th_view_wood_round.png", ["th_body_wood", "th_ref_round_post", "th_ref_wood_screws"], (0, 0, 400), (0, 60, 0), 125,
            up=(0, 1, 0), size=(1000, 1300))
    gr.shot("th_view_wood_section.png", ["th_body_wood"] + INSIDE + UNDER + ["th_ref_wood_post"], (300, 0, 0), (0, 40, wmid), 150,
            clip=((0.01, 0, 0), (-1, 0, 0)), size=(1100, 1400))

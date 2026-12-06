"""Render pictures of the soil node from the STL files in out/.

    ../.venv/bin/python soilnode_render.py

Uses the node's render.py for the actors and the gateway's shot(). The board, pin header,
AA holder, connectors, glands, cables and stake are stand-ins drawn by soilnode.py, there
to show how the parts sit.
"""
import gateway_render as gr
import render
from params import *  # noqa: F401,F403
from soilnode_params import *  # noqa: F401,F403
import soilnode as so

render.COLORS.update({
    "soil_body": (0.93, 0.93, 0.90), "soil_lid": (0.22, 0.24, 0.27), "soil_ref_board": (0.16, 0.50, 0.32),
    "soil_ref_header": (0.75, 0.70, 0.45), "soil_ref_battery": (0.80, 0.62, 0.22), "soil_ref_connectors": (0.95, 0.55, 0.15),
    "soil_ref_glands": (0.55, 0.57, 0.60), "soil_ref_cables": (0.12, 0.12, 0.13), "soil_ref_post": (0.62, 0.64, 0.67),
})
INSIDE = ["soil_lid", "soil_ref_board", "soil_ref_header", "soil_ref_battery", "soil_ref_connectors", "soil_ref_glands"]

if __name__ == "__main__":
    mid = so.Z_TOP / 2 - 30
    # on its stake, from the west and a little below: the three glands and their cables, the stake on the left
    gr.shot("soil_view_post.png", ["soil_body", "soil_lid", "soil_ref_glands", "soil_ref_cables", "soil_ref_post"], (-330, -90, 25),
            (0, 20, mid - 8), 150, size=(1000, 1400))
    # from below on the post side: the three glands
    gr.shot("soil_view_under.png", ["soil_body", "soil_lid", "soil_ref_glands", "soil_ref_cables"], (-200, 300, -260), (0, 10, 10), 110,
            size=(1100, 1000))
    # cut on the centre plane, looking west (post side on the right)
    gr.shot("soil_view_section.png", ["soil_body"] + INSIDE + ["soil_ref_cables"], (300, 0, 0), (0, 8, so.Z_TOP / 2 - 12), 82,
            clip=((0.01, 0, 0), (-1, 0, 0)), size=(1100, 1100))
    # the loaded lid on its own: from the post side (the levers), and from the far side (the cells)
    gr.shot("soil_view_lid.png", INSIDE, (-150, 260, 230), (0, 0, 20), 72, size=(1200, 1000))
    gr.shot("soil_view_lid_south.png", INSIDE, (190, -240, 240), (0, 0, 20), 72, size=(1200, 1000))
    gr.shot("soil_view_lid_bare.png", ["soil_lid"], (-150, 260, 230), (0, 0, 20), 72, size=(1200, 1000))
    # exploded: body lifted, glands and cables dropped
    lift = 100
    gr.shot("soil_view_exploded.png", ["soil_body"] + INSIDE + ["soil_ref_cables"], (-230, 300, 150), (0, 0, 45), 210, size=(820, 1500),
            move={"soil_body": (0, 0, lift), "soil_ref_glands": (0, 0, -45), "soil_ref_cables": (0, 0, -45)},
            marks={"1 body": (-SO_R, 0, 20 + lift), "2 board": (10, so.DECK_Y, MCU_DECK + 6), "3 battery": (20, so.BAT_BACK_Y - 8, 34),
                   "4 connectors": (-27, so.RACK_Y1 + 2, so.RACK_ZF + 12), "5 lid": (-SO_R + 4, 20, 0),
                   "6 glands": (so.GLAND_X[0], so.GLAND_Y + 9, -LID_T - 14 - 45)})

"""Temperature and humidity node: every dimension that matters. thnode.py reads these on top of params.py.

This is the field node without the rain gauge and the light sensor: a round dry pod with
a cone roof, over the same louvred radiation shield and sensor carrier the full node uses.
Units are millimetres. Z = 0 is the lid joint, the pod's axis is the Z axis, and on the
post-mounted body +Y is the post side. The lid joint, screws, inserts, cord, saddle, board
deck, shield and carrier sizes are the node's own and come from params.py.
"""
TH_R = 50.0                     # pod outer radius: wider than the shield (46), so the pod shades it and a post clears it
TH_WALL_H = 44.0                # straight wall above the lid joint: room for the saddle's two clamp tunnels
TH_TOP_R = 5.0                  # flat top of the 45 degree roof cone (small, so the ceiling inside bridges only 13 mm)
TH_CAP_T = 4.0                  # thickness of that flat top
TH_EAR_OUT = 3.6                # screw centre outside the wall
TH_EAR_ANGLES = (45.0, 135.0, 225.0, 315.0)     # the four lid screws; the saddle sits between two of them
TH_CLAMPS = ((8.0, 22.0), (28.0, 42.0))         # hose-clamp tunnels through the saddle (z0, z1)

# hanging eye on the roof (hanging body only)
TH_EYE_T = 8.0                  # thickness of the lug
TH_EYE_W = 20.0                 # width of the lug
TH_EYE_HOLE = 9.0               # hole for a hook, wire, cord or cable tie
TH_EYE_Z = 9.0                  # hole centre above the roof top
TH_EYE_ROOT = 12.0              # how far the lug reaches down into the roof cone, where it is as wide as the lug

# on the lid: the board deck, the AA holder standing on its long edge, the antenna post
TH_DECK_Y = 6.0                 # centre line of the board deck; the board's long axis runs east-west, USB end east
TH_BAT_BACK_Y = -9.5            # back (closed side) of the AA holder; its open side faces the lid's edge
TH_BAT_L = 59.0                 # pocket length: the JWISLAND 2 x AA holder is 58 mm long
TH_BAT_T = 16.6                 # pocket depth: the holder is 14 mm and the cells stand proud of it
TH_BAT_H = 33.0                 # the holder's width, which is its height when it stands on edge
TH_BRK_T = 1.6                  # wall of the two end brackets
TH_BRK_H = 26.0                 # their height
TH_ANT_Y = 19.0                 # the antenna post starts at the deck's north rail
TH_ANT_W = 7.0
TH_ANT_H = 58.0

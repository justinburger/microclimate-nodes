"""Soil node: every dimension that matters. soilnode.py reads these on top of params.py.

A field node that reads two Watermark 200SS soil moisture sensors and a soil temperature
probe instead of air sensors. It is the temperature and humidity node's round pod made
8 mm wider, on the same post saddle, with nothing hanging under it: three cables leave
through glands in the lid and run down the post into the ground.
Units are millimetres. Z = 0 is the lid joint, the pod's axis is the Z axis, +Y is the
post side. The lid joint, screws, inserts, cord, saddle and board deck sizes are the
node's own and come from params.py.
"""
SO_R = 58.0                     # pod outer radius: room on the lid for six lever connectors over three cable glands
SO_WALL_H = 44.0                # straight wall above the lid joint: room for the saddle's two clamp tunnels
SO_TOP_R = 5.0                  # flat top of the 45 degree roof cone
SO_CAP_T = 4.0                  # thickness of that flat top
SO_EAR_OUT = 3.6                # screw centre outside the wall
SO_EAR_ANGLES = (45.0, 135.0, 225.0, 315.0)     # the four lid screws; the saddle sits between two of them
SO_CLAMPS = ((8.0, 22.0), (28.0, 42.0))         # hose-clamp tunnels through the saddle (z0, z1)

# on the lid, from the far side to the post side: AA holder, board deck, connector rack over the glands
SO_BAT_FRONT_Y = -35.4          # open side of the AA holder's pocket; the holder's back rests on the deck's rail
SO_BAT_L = 59.0                 # pocket length: the JWISLAND 2 x AA holder is 58 mm long
SO_BAT_T = 16.6                 # pocket depth: the holder is 14 mm and the cells stand proud of it
SO_BAT_H = 33.0                 # the holder's width, which is its height when it stands on edge
SO_BRK_T = 1.6                  # wall of the two end brackets
SO_BRK_H = 26.0                 # their height
SO_PAD_FAR = 44.4               # the deck's far ledge pads start this far from the USB end, so header holes 9 to 13
                                # (31.8 to 41.9 mm from that end) and a pin header soldered in them are clear

# cable glands: PG7 nylon, 12.5 mm thread, for cables of 3 to 6.5 mm
SO_GLAND_HOLE = 13.0            # plain hole (Lapp gives 12.8 for a PG7; a printed hole comes out a little small)
SO_GLAND_NUT_R = 11.0           # half the locknut across its corners (19 mm across flats)
SO_GLAND_NUT_AF = 19.0          # locknut across its flats
SO_GLAND_NUT_H = 5.6            # locknut 5 mm, and the end of the thread above it
SO_NUT_RIB_H = 3.0              # low ribs either side of each locknut: it sits between them on two flats and cannot turn

# lever connectors: six WAGO 221-412, standing with their wire ends down and their levers to the post side
# (13.0 x 8.2 x 18.3 mm on the distributor's drawing; they sit loose in the rack and lift out for wiring)
SO_WG_W = 13.0                  # connector width
SO_WG_T = 8.2                   # connector thickness
SO_WG_L = 18.3                  # connector length, wire end to back
SO_WG_PITCH = 13.4              # spacing in the rack: 0.4 mm of slack each
SO_WG_POCKET = 8.9              # pocket depth front to back: 0.7 mm of slack
SO_RACK_Z = 12.0                # underside of the rack: the cables and the pigtails come up under it
SO_RACK_FLOOR = 1.4
SO_RACK_LIP = 2.0               # front lip above the floor: low, so it stays under the levers
SO_RACK_WALL = 1.6
SO_RACK_WINDOW = 8.0            # height of the openings under the back wall that the pigtails pass through

# antenna post, beside the far end of the board
SO_ANT_X = -38.0                # west face
SO_ANT_Y = -9.3                 # south face
SO_ANT_W = 7.0
SO_ANT_H = 55.0

SO_PLUG_D = 5.0                 # blanking pin for a gland with no cable in it
SO_PLUG_L = 22.0

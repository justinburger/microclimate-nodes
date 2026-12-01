"""Gateway box: every dimension that matters. gateway.py reads these on top of params.py.

Units are millimetres, axes as in params.py. The lid joint, screws, inserts, cord
and saddle sizes are the node's own and come from params.py, so the two always match.
"""
# Same axes as the node: Z = 0 is the lid joint, +Y is the pole side, +X is east. The
# body is a bell over a bottom lid. The lid carries two things side by side: the board
# on a mast (west) and a PoE splitter in a cradle (east). One Ethernet cable comes up
# through the lid into the splitter, and the splitter's short USB-C lead powers the
# board. The antenna bulkhead goes through the roof. Lid joint, screws, inserts and
# cord are the node's.
GW_HX, GW_HY = 40.0, 23.5       # body footprint half sizes (80 x 47 mm outside)
GW_R = 9.0                      # footprint corner radius
GW_H = 152.0                    # roof height above the lid joint
GW_ROOF_T = 3.2                 # roof thickness: the bulkhead clamps on this
GW_ROOF_C = 3.0                 # 45 degree chamfer round the roof edge
GW_N_HOLE = 16.4                # hole for an N bulkhead (5/8-24 UNEF thread, 15.9 mm)
GW_N_X, GW_N_Y = -14.0, 6.0     # bulkhead / antenna axis: over the board, clear of the splitter and its leads
GW_N_FLAT = 13.0                # flat radius kept clear for the flange inside and the nut outside
GW_EAR_OUT = 3.6                # screw centre outside the east and west walls
GW_EAR_Y = 13.0
GW_EAR_H = 9.5                  # ear height at its outer edge; its top slopes back to the wall at 45 degrees
GW_SCREW_HOLE = 10.8            # insert hole depth: the 5.7 mm insert, then room for an M3 x 12 (the node's lid screw)
GW_CLAMPS = ((12.0, 27.0), (100.0, 115.0))  # hose-clamp tunnels through the saddle (z0, z1)

# board: Heltec WiFi LoRa 32 V3, measured from Heltec's STEP model and datasheet.
# It stands USB end UP, so the splitter's USB-C lead plugs in from above. Its narrow
# antenna tip points down and the board rests on the two shoulders beside that tip.
GW_BOARD_X = -17.55             # centre line of the board and its mast
GW_PCB_W = 25.5                 # datasheet (the STEP model says 25.4)
GW_PCB_L = 51.7                 # STEP model; the datasheet says 50.2. The cradle takes either.
GW_PCB_T = 1.6
GW_PCB_CH = 2.16                # 45 degree corner cuts at the USB end
GW_PCB_TIP = 3.81               # length of the narrow tip beyond the shoulders
GW_PCB_TOP = 5.0                # tallest part on the display side (the OLED frame)
GW_PCB_BOT = 3.4                # tallest part on the back (battery socket)
GW_USB_OFF = 1.2                # USB-C centre line above the display side of the board
GW_EDGE = 1.0                   # how much of each long edge sits in a rail
GW_SLOT = GW_PCB_T + 0.3        # rail slot width
GW_LIP_T = 5.0                  # rail lip in front of the board (stands as proud as the display)
GW_WEB = 1.6
GW_BACK_Y = 12.0                # mast back plate, distance south of the box centre
GW_BACK_T = 2.4
GW_PCB_Y = 6.2                  # display side of the board, distance south of the centre
GW_TIP_Z = 30.0                 # height of the board's lower end (the antenna tip)
GW_MAST_Z = GW_TIP_Z + GW_PCB_L + 7.3       # top of the mast: above the two tie windows

# PoE splitter: UCTRONICS U6115 (802.3af in, 5 V 2.4 A USB-C out). Body size from the
# maker's listing. The RJ45 jack is in one end; the USB-C lead and an unused Ethernet
# lead leave the other. It stands jack down, so the cable from below goes straight in.
GW_SPL_L, GW_SPL_W, GW_SPL_T = 81.8, 28.4, 23.4
GW_SPL_X, GW_SPL_Y = 15.65, 3.0             # axis of the splitter, its jack and the cable entry
GW_JACK_Z = 38.0                # height of the jack end: room for an RJ45 plug and a short boot
GW_SPL_PLAY = 0.25              # side play in the cradle
GW_CRADLE_T = 2.0               # cradle wall
GW_CRADLE_H = 50.0              # the cradle walls stand this far up the splitter
GW_LEDGE = 3.5                  # ledge under each side of the jack end (the jack itself stays clear)
GW_TIE_Z = (66.0, 70.0)         # groove round the cradle for the tie that holds the splitter in
GW_LEAD_ROOM = 28.0             # kept clear above the splitter for its two leads to bend over

# Ethernet cable entry through the lid, closed by a printed two-half gland and one zip tie
GW_PLUG_SLOT = (17.0, 10.0)     # opening a bare RJ45 plug passes through (not one with a bulky boot)
GW_CABLE_DS = (5.6, 6.6)        # gland bores, two sizes on the plate: they clamp 5.0 to 5.8 and 6.0 to 6.8 mm cable
GW_GLAND_DROP = 9.0             # how far the gland hangs below the lid

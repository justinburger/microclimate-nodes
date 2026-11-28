"""Gateway box: every dimension that matters. gateway.py reads these on top of params.py.

Units are millimetres, axes as in params.py. The lid joint, screws, inserts, cord
and saddle sizes are the node's own and come from params.py, so the two always match.
"""
# Same axes as the node: Z = 0 is the lid joint, +Y is the pole side. The body is a
# bell over a bottom lid; the lid carries the board on a mast; the antenna bulkhead
# goes through the roof. Lid joint, screws, inserts and cord are the node's.
GW_HX, GW_HY = 31.5, 23.5       # body footprint half sizes (63 x 47 mm outside)
GW_R = 9.0                      # footprint corner radius
GW_H = 120.0                    # roof height above the lid joint
GW_ROOF_T = 3.2                 # roof thickness: the bulkhead clamps on this
GW_ROOF_C = 3.0                 # 45 degree chamfer round the roof edge
GW_N_HOLE = 16.4                # hole for an N bulkhead (5/8-24 UNEF thread, 15.9 mm)
GW_N_X, GW_N_Y = 0.0, 6.0       # bulkhead / antenna axis
GW_N_FLAT = 13.0                # flat radius kept clear for the flange inside and the nut outside
GW_EAR_OUT = 3.6                # screw centre outside the east and west walls
GW_EAR_Y = 13.0
GW_EAR_H = 9.5                  # ear height at its outer edge; its top slopes back to the wall at 45 degrees
GW_SCREW_HOLE = 10.8            # insert hole depth: the 5.7 mm insert, then room for an M3 x 12 (the node's lid screw)
GW_CLAMPS = ((12.0, 27.0), (70.0, 85.0))    # hose-clamp tunnels through the saddle (z0, z1)

# board: Heltec WiFi LoRa 32 V3, measured from Heltec's STEP model and datasheet
GW_PCB_W = 25.5                 # datasheet (the STEP model says 25.4)
GW_PCB_L = 51.7                 # STEP model; the datasheet says 50.2. The cradle takes either.
GW_PCB_T = 1.6
GW_PCB_CH = 2.16                # 45 degree corner cuts at the USB end
GW_PCB_TOP = 5.0                # tallest part on the display side (the OLED frame)
GW_PCB_BOT = 3.4                # tallest part on the back (battery socket)
GW_USB_OFF = 1.2                # USB-C centre line above the display side of the board
GW_EDGE = 1.0                   # how much of each long edge sits in a rail
GW_SLOT = GW_PCB_T + 0.3        # rail slot width
GW_LIP_T = 5.0                  # rail lip in front of the board (stands as proud as the display)
GW_WEB = 1.6
GW_BACK_Y = 12.0                # mast back plate, distance south of the box centre (leaves room behind for a zip tie)
GW_BACK_T = 2.4
GW_PCB_Y = 6.2                  # display side of the board, distance south of the centre
GW_USB_Z = 50.0                 # height of the board's USB end: room for a plug and its boot
GW_MAST_Z = 108.5               # top of the mast

# USB cable entry through the lid, closed by a printed two-half gland and one zip tie
GW_PLUG_SLOT = (14.5, 9.0)      # opening a USB-C plug passes through
GW_CABLE_D = 4.2                # cable the gland clamps (3.6 to 4.4 mm); change for a fatter cable
GW_GLAND_DROP = 9.0             # how far the gland hangs below the lid

"""Wind speed node: every dimension that matters. wind.py reads these on top of params.py and thnode_params.py.

The temperature and humidity node's round pod and lid joint, with a tower on the roof in
place of the cone's tip and a three-cup rotor turning on the tower. Units are millimetres.
Z = 0 is the lid joint, the pod's axis is the rotor's axis, and +Y is the post side.

How it counts: one magnet in the rotor's base passes a glass reed switch once per turn.
The reed stands on a mast on the lid, inside the hollow tower, so it stays in the dry pod
and nothing is wired between the lid and the body.
"""
# tower on the roof (part of the body)
W_TOWER_R = 13.6                # outer radius; the roof cone ends here
W_CAV_TOP = 102.0               # top of the straight part of the hollow inside the tower (then a 45 degree point)
W_TOWER_CH_Z = 113.0            # where the tower's 45 degree shoulder starts
W_TOWER_TOP_R = 5.0             # flat top of the tower: the axle's nut sits on it
W_AXLE_HOLE = 8.0               # depth of the hole for the M3 insert and the tip of the axle screw

# axle stack, from the tower top up: M3 nut, bearing, spacer, bearing, head of an M3 x 25
W_AXLE = 25.0                   # the axle screw, M3 x 25 socket head
W_NUT_T = 2.4                   # M3 nut
W_NUT_AC = 6.4                  # M3 nut across the corners
W_HEAD_D, W_HEAD_H = 5.5, 3.0   # socket head
W_BRG_OD, W_BRG_ID, W_BRG_H = 10.0, 3.0, 4.0     # 623 ball bearing
W_BRG_FIT = 0.15                # the seat is this much larger than the bearing: a push fit
W_WEB = 8.0                     # plastic between the two bearing seats
W_SPACER = 8.2                  # printed tube between the bearings' inner rings: 0.2 longer than the web, which is the end play
W_SPACER_OD, W_SPACER_ID = 5.6, 3.4

# rotor
W_ROTOR_GAP = 3.0               # between the foot of the tower and the rotor's bottom face
W_HUB_GAP = 1.5                 # between the tower and the bore of the hub
W_HUB_WALL = 1.6
W_HUB_TOP_WALL = 2.0            # wall round the bearing seats
W_FLANGE_R = 23.0               # base of the hub: carries the magnet and the two balance weights
W_FLANGE_T = 2.4                # thickness of the base, the arms and the pads under the cups
W_CUPS = 3
W_CUP_R = 20.0                  # rim radius of a cup; the cups are cones with 45 degree sides, so this is their depth too
W_CUP_T = 1.2                   # cup wall
W_CUP_RC = 50.0                 # from the axis to the centre of a cup: with the cup shape, this sets metres of wind per turn
W_CUP_SINK = 0.4                # how far the rim sinks into its pad
W_ARM_W = 10.0
W_CUP_ANGLE0 = 90.0             # where the first cup sits; the others follow at 120 degrees
W_MAG_ANGLE = -5.0              # the magnet, in the gap between two arms; the balance weights sit 120 degrees either side
W_MAG_FLOOR = 0.6               # plastic under the magnet
W_MAG_DEEP = 3.0                # pocket depth: the 2 mm magnet and 1 mm of silicone over it
W_MAG_WALL = 0.8                # plastic between the hub's bore and the magnet pocket
W_BOSS_WALL = 1.4               # plastic round the pocket

# cap over the upper bearing and the screw head (turns with the rotor)
W_CAP_FIT = 0.1                 # radial gap, cap to hub: a push fit
W_CAP_WALL = 1.2
W_CAP_SKIRT = 8.0

# reed switch mast on the lid (it grows out of the post the antenna is tied to)
W_MAST_Z1 = 36.0                # the post is upright to here, then leans in over the board at 45 degrees
W_MAST_YN = 10.5                # outer face of the upright top part, measured from the axis
W_MAST_T = 5.0                  # its thickness
W_MAST_W = 6.0                  # its width
W_MAST_TOP = 100.0
W_REED_D = 2.6                  # groove for a 2 mm glass reed switch
W_REED_L = 14.0                 # length of its glass

# estimates used for the first calibration and the magnet check (none measured)
W_K = 3.0                       # wind speed / speed of the cup centres: about 3 for small cone cups
W_MAG_BR_V = 47.1               # magnet strength x volume for one 5 x 2 mm N35 disc, T mm3
W_REED_MT = (1.3, 1.9)          # field that closes a 10 to 15 ampere-turn reed, mT (rule of thumb)

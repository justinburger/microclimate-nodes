"""Render pictures of the gateway box from the STL files in out/.

    ../.venv/bin/python gateway_render.py

Uses the node's render.py for the actors. The board, plug, bulkhead and antenna
are stand-ins drawn by gateway.py, there to show how the bought parts sit.
"""
from pathlib import Path

import vtk

import render

OUT = Path(__file__).parent / "out"
render.COLORS.update({
    "gw_body": (0.93, 0.93, 0.90), "gw_lid": (0.22, 0.24, 0.27), "gw_gland": (0.95, 0.62, 0.20),
    "gw_ref_gland2": (0.95, 0.62, 0.20), "gw_ref_board": (0.16, 0.50, 0.32), "gw_ref_usb": (0.50, 0.52, 0.56),
    "gw_ref_splitter": (0.30, 0.32, 0.36), "gw_ref_rj45": (0.25, 0.42, 0.75),
    "gw_ref_bulkhead": (0.80, 0.66, 0.28), "gw_ref_antenna": (0.70, 0.72, 0.74),
})
INSIDE = ["gw_lid", "gw_gland", "gw_ref_gland2", "gw_ref_board", "gw_ref_usb", "gw_ref_splitter", "gw_ref_rj45"]
ROOF = ["gw_ref_bulkhead", "gw_ref_antenna"]
EVERYTHING = ["gw_body"] + INSIDE + ROOF


def shot(fname, names, pos, focal, scale, up=(0, 0, 1), clip=None, size=(1000, 1300), move=None, ghost=(), marks=None,
         clip_only=None):
    """clip cuts every part, or only the ones named in clip_only."""
    ren = vtk.vtkRenderer()
    ren.SetBackground(1, 1, 1)
    for nm in names:
        cut = clip if (clip_only is None or nm in clip_only) and nm not in ghost else None
        a = render.actor_for(nm, cut, 0.28 if nm in ghost else 1.0)
        if move and nm in move:
            a.SetPosition(*move[nm])
        ren.AddActor(a)
    win = vtk.vtkRenderWindow()
    win.SetOffScreenRendering(1)
    win.SetSize(*size)
    win.AddRenderer(ren)
    cam = ren.GetActiveCamera()
    cam.SetFocalPoint(*focal)
    cam.SetPosition(focal[0] + pos[0], focal[1] + pos[1], focal[2] + pos[2])
    cam.SetViewUp(*up)
    cam.ParallelProjectionOn()
    ren.ResetCamera()
    cam.SetFocalPoint(*focal)
    cam.SetPosition(focal[0] + pos[0], focal[1] + pos[1], focal[2] + pos[2])
    cam.SetParallelScale(scale)
    ren.ResetCameraClippingRange()
    win.Render()
    for label, pt in (marks or {}).items():      # where a 3D point lands in the picture, for callout pins
        c = vtk.vtkCoordinate()
        c.SetCoordinateSystemToWorld()
        c.SetValue(*pt)
        x, y = c.GetComputedDisplayValue(ren)
        print(f"  pin {label}: left {100 * x / size[0]:.1f}%  top {100 * (1 - y / size[1]):.1f}%")
    w2i = vtk.vtkWindowToImageFilter()
    w2i.SetInput(win)
    w2i.Update()
    wr = vtk.vtkPNGWriter()
    wr.SetFileName(str(OUT / fname))
    wr.SetInputConnection(w2i.GetOutputPort())
    wr.Write()
    print("wrote", fname)


if __name__ == "__main__":
    import gateway as gw
    from gateway_params import *  # noqa: F401,F403
    H, top = GW_H, GW_H + 185
    # whole thing from the south-east: front of the box, antenna on the roof
    shot("gw_view_iso_se.png", EVERYTHING, (260, -300, 170), (0, 5, top / 2), 195, size=(900, 1500))
    # from the north-west: the pole saddle and its two clamp tunnels
    shot("gw_view_iso_nw.png", ["gw_body", "gw_lid", "gw_gland", "gw_ref_gland2", "gw_ref_bulkhead", "gw_ref_rj45"],
         (-260, 320, 150), (0, 8, 74), 112)
    # the north wall cut away, looking from the pole side: board on the right, splitter on the left
    shot("gw_view_front_cut.png", EVERYTHING[:-1], (0, 300, 0), (0, 0, 72), 104, clip=((0, 17.0, 0), (0, -1, 0)),
         clip_only=("gw_body", "gw_ref_bulkhead"), size=(1000, 1500))
    # cut on the splitter's axis, looking west: cable, gland, plug, splitter, the room above it
    shot("gw_view_section.png", EVERYTHING[:-1], (300, 0, 0), (GW_SPL_X, 10, 72), 104,
         clip=((GW_SPL_X + 0.01, 0, 0), (-1, 0, 0)), size=(820, 1500))
    # cut through the east rail of the mast: board edge in its slot, the shoulder seat, the tie window
    xr = GW_BOARD_X + GW_PCB_W / 2 - 0.45
    shot("gw_view_section_rail.png", ["gw_body", "gw_lid", "gw_ref_board"], (300, 0, 0), (xr, 4, 72), 104,
         clip=((xr, 0, 0), (-1, 0, 0)))
    # the loaded lid on its own, from the north-east: splitter in front, display side of the board behind
    shot("gw_view_lid.png", INSIDE, (200, 300, 150), (0, 0, 58), 96)
    # body lifted off, seen from the north-east; the marks are the guide's numbered pins
    lift = 165
    shot("gw_view_exploded.png", EVERYTHING, (260, 300, 140), (0, 5, 240), 300, size=(620, 1700),
         move={"gw_body": (0, 0, lift), "gw_ref_bulkhead": (0, 0, lift), "gw_ref_antenna": (0, 0, lift),
               "gw_gland": (0, 30, -22), "gw_ref_gland2": (0, -30, -22)},
         marks={"1 antenna": (GW_N_X, GW_N_Y, H + 95 + lift), "2 bulkhead": (GW_N_X, GW_N_Y, H + 2 + lift),
                "3 body": (GW_HX, 0, 80 + lift), "4 board": (GW_BOARD_X, -6, gw.USB_Z - 20),
                "5 splitter": (GW_SPL_X, GW_SPL_Y + GW_SPL_T / 2, GW_JACK_Z + 55), "6 lid": (GW_HX - 4, 16, 0),
                "7 gland": (GW_SPL_X, GW_SPL_Y + 30, -27), "7b gland": (GW_SPL_X, GW_SPL_Y - 30, -27)})
    # underside: screws, cable gland
    shot("gw_view_under.png", ["gw_body", "gw_lid", "gw_gland", "gw_ref_gland2", "gw_ref_rj45"],
         (150, -190, -300), (0, 5, 30), 80, up=(0, 1, 0), size=(1100, 1000))
    # see-through body
    shot("gw_view_ghost.png", EVERYTHING[:-1], (260, -300, 150), (0, 5, 78), 108, ghost=("gw_body",))

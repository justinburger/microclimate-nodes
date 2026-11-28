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
    "gw_ref_gland2": (0.95, 0.62, 0.20), "gw_ref_board": (0.16, 0.50, 0.32), "gw_ref_plug": (0.50, 0.52, 0.56),
    "gw_ref_bulkhead": (0.80, 0.66, 0.28), "gw_ref_antenna": (0.70, 0.72, 0.74),
})
INSIDE = ["gw_lid", "gw_gland", "gw_ref_gland2", "gw_ref_board", "gw_ref_plug"]
ROOF = ["gw_ref_bulkhead", "gw_ref_antenna"]
EVERYTHING = ["gw_body"] + INSIDE + ROOF


def shot(fname, names, pos, focal, scale, up=(0, 0, 1), clip=None, size=(1000, 1300), move=None, ghost=(), marks=None):
    ren = vtk.vtkRenderer()
    ren.SetBackground(1, 1, 1)
    for nm in names:
        a = render.actor_for(nm, None if nm in ghost else clip, 0.28 if nm in ghost else 1.0)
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
    # whole thing from the south-east: front of the box, antenna on the roof
    shot("gw_view_iso_se.png", EVERYTHING, (260, -300, 170), (0, 5, 150), 175, size=(900, 1500))
    # from the north-west: the pole saddle and its two clamp tunnels
    shot("gw_view_iso_nw.png", ["gw_body", "gw_lid", "gw_gland", "gw_ref_gland2", "gw_ref_bulkhead", "gw_ref_plug"],
         (-260, 320, 150), (0, 8, 60), 92)
    # cut on the centre plane, looking west: north (pole side) is on the right
    shot("gw_view_section.png", EVERYTHING[:-1], (300, 0, 0), (0, 10, 68), 82, clip=((0.01, 0, 0), (-1, 0, 0)),
         size=(820, 1150))
    # cut through the east rail: board edge in its slot, the sloped seat, the tie window
    shot("gw_view_section_rail.png", ["gw_body", "gw_lid", "gw_ref_board"], (300, 0, 0), (0, 4, 62), 84,
         clip=((12.3, 0, 0), (-1, 0, 0)))
    # the loaded lid on its own, from the north-east: display side of the board
    shot("gw_view_lid.png", INSIDE, (200, 300, 150), (0, -4, 50), 78)
    # body lifted off, seen from the north-east; the marks are the guide's numbered pins
    lift = 135
    shot("gw_view_exploded.png", EVERYTHING, (260, 300, 140), (0, 5, 200), 258, size=(620, 1700),
         move={"gw_body": (0, 0, lift), "gw_ref_bulkhead": (0, 0, lift), "gw_ref_antenna": (0, 0, lift),
               "gw_gland": (0, 30, -22), "gw_ref_gland2": (0, -30, -22)},
         marks={"1 antenna": (0, 6, 215 + lift), "2 bulkhead": (0, 6, 122 + lift), "3 body": (31.5, 0, 70 + lift),
                "4 board": (0, -6, 78), "5 lid": (28, 14, 0), "6 gland": (0, 25, -27), "6b gland": (0, -35, -27)})
    # underside: screws, cable gland
    shot("gw_view_under.png", ["gw_body", "gw_lid", "gw_gland", "gw_ref_gland2", "gw_ref_plug"],
         (150, -190, -300), (0, 5, 30), 70, up=(0, 1, 0), size=(1100, 1000))
    # see-through body
    shot("gw_view_ghost.png", EVERYTHING[:-1], (260, -300, 150), (0, 5, 62), 88, ghost=("gw_body",))

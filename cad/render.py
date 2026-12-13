"""Render preview pictures of the assembly from the STL files in out/.

    ../.venv/bin/python render.py
"""
import sys
from pathlib import Path

import vtk

OUT = Path(__file__).parent / "out"
COLORS = {
    "body": (0.93, 0.93, 0.90), "funnel": (0.80, 0.86, 0.92), "bucket": (0.95, 0.62, 0.20),
    "lid": (0.22, 0.24, 0.27), "shield": (0.86, 0.90, 0.84), "carrier": (0.35, 0.55, 0.75),
    "ref_sht": (0.16, 0.50, 0.32),
    "screen": (0.55, 0.60, 0.65),
}


def actor_for(name, clip=None, opacity=1.0):
    r = vtk.vtkSTLReader()
    r.SetFileName(str(OUT / f"asm_{name}.stl"))
    r.Update()
    src = r.GetOutputPort()
    if clip:
        origin, normal = clip
        pl = vtk.vtkPlane()
        pl.SetOrigin(*origin)
        pl.SetNormal(*normal)
        pc = vtk.vtkPlaneCollection()
        pc.AddItem(pl)
        c = vtk.vtkClipClosedSurface()
        c.SetInputConnection(src)
        c.SetClippingPlanes(pc)
        c.SetScalarModeToColors()
        col = COLORS[name]
        c.SetBaseColor(*col)
        c.SetClipColor(col[0] * 0.45, col[1] * 0.45, col[2] * 0.45)   # cut faces drawn darker
        c.Update()
        m = vtk.vtkPolyDataMapper()
        m.SetInputConnection(c.GetOutputPort())
        m.SetScalarModeToUseCellData()
        a = vtk.vtkActor()
        a.SetMapper(m)
        a.GetProperty().SetAmbient(0.45)
        a.GetProperty().SetDiffuse(0.6)
        return a
    n = vtk.vtkPolyDataNormals()
    n.SetInputConnection(src)
    n.SetFeatureAngle(40)
    n.Update()
    m = vtk.vtkPolyDataMapper()
    m.SetInputConnection(n.GetOutputPort())
    a = vtk.vtkActor()
    a.SetMapper(m)
    p = a.GetProperty()
    p.SetColor(*COLORS[name])
    p.SetOpacity(opacity)
    p.SetAmbient(0.25)
    p.SetDiffuse(0.75)
    p.SetSpecular(0.05)
    return a


EXPLODE = {"screen": (0, 0, 120), "funnel": (0, 0, 75), "bucket": (120, -60, 60), "body": (0, 0, 0),
           "lid": (0, 0, -75), "shield": (0, 0, -130), "carrier": (0, 0, -190)}


def shot(fname, names, pos, up=(0, 0, 1), focal=(0, -15, 10), clip=None, scale=130, size=(1100, 1100), explode=False):
    ren = vtk.vtkRenderer()
    ren.SetBackground(1, 1, 1)
    for nm in names:
        if (OUT / f"asm_{nm}.stl").exists():
            a = actor_for(nm, clip)
            if explode:
                a.SetPosition(*EXPLODE[nm])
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
    cam.SetParallelScale(scale)
    ren.ResetCameraClippingRange()
    win.Render()
    w2i = vtk.vtkWindowToImageFilter()
    w2i.SetInput(win)
    w2i.Update()
    wr = vtk.vtkPNGWriter()
    wr.SetFileName(str(OUT / fname))
    wr.SetInputConnection(w2i.GetOutputPort())
    wr.Write()
    print("wrote", fname)


ALL = ["body", "funnel", "bucket", "lid", "shield", "carrier", "screen"]

if __name__ == "__main__":
    which = sys.argv[1:] or ["iso_se", "iso_nw", "sec_x", "sec_t", "sec_y", "under", "explode"]
    if "iso_se" in which:      # from the south-east, above: solar face and light tower
        shot("view_iso_se.png", ALL, (220, -300, 200))
    if "iso_nw" in which:      # from the north-west: post saddle
        shot("view_iso_nw.png", ALL, (-240, 300, 160))
    if "sec_x" in which:       # cut on the north-south centre plane, looking west
        shot("view_section_ns.png", ALL, (300, 0, 0), clip=((4, 0, 0), (-1, 0, 0)), scale=125)
    if "sec_t" in which:       # cut through the light tower, looking west
        shot("view_section_tower.png", ALL, (300, 0, 0), clip=((29.5, 0, 0), (-1, 0, 0)), scale=125)
    if "sec_y" in which:       # cut on the east-west plane through the pivot, looking north
        shot("view_section_ew.png", ALL, (0, -300, 0), clip=((0, 0, 0), (0, 1, 0)), scale=125)
    if "under" in which:       # from below
        shot("view_under.png", ["body", "funnel", "bucket", "lid"], (120, -160, -300), up=(0, 1, 0), scale=110)
    if "explode" in which:
        shot("view_exploded.png", ALL, (260, -300, 120), focal=(0, -15, -30), scale=285, size=(1000, 1700), explode=True)
    if "body" in which:
        shot("view_body.png", ["body"], (200, -300, 220), scale=110)
        shot("view_body_under.png", ["body"], (60, -120, -300), up=(0, 1, 0), scale=100)
    if "carrier" in which:     # the sensor carrier on its own, with the temperature board in its rails, and seated in a cut-open shield
        import gateway_render as gr
        import node
        from params import SH_X, SH_Y
        zb = node._shield_z()[3]
        mid = (SH_X, SH_Y, zb + 18)
        gr.shot("view_carrier.png", ["carrier", "ref_sht"], (170, 250, 150), mid, 42, size=(1000, 1100))
        gr.shot("view_carrier_back.png", ["carrier", "ref_sht"], (-190, -240, 150), mid, 42, size=(1000, 1100))
        # the shield cut on the plane through both windows, seen from the carrier's flat side: the hooks in their windows
        gr.shot("view_carrier_section.png", ["shield", "carrier", "ref_sht"], (0, -300, 0), (SH_X, SH_Y, zb + 21), 40,
                size=(1000, 1150), clip=((0, SH_Y - 0.01, 0), (0, 1, 0)), clip_only=["shield"])

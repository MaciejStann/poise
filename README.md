<p align="center"><img src="docs/logo.png" width="320" alt="poise"></p>

<p align="center"><b>Align any mesh to its mirror axis - in one click.</b><br>
A free Blender add-on for scans, photogrammetry, imported models and kitbash parts.</p>

<p align="center">
<img src="https://img.shields.io/badge/Blender-4.2%2B-2bd47a" alt="Blender 4.2+">
<img src="https://img.shields.io/badge/license-GPL--3.0-2bd47a" alt="GPL-3.0">
</p>

![Poise](docs/featured.png)

Meshes rarely arrive the way you want to work on them: tilted, off-centre, at the wrong scale,
sometimes with a side missing. Poise finds the plane a model is symmetric about and puts it on
**X = 0**, where Blender's and ZBrush's mirror tools work, stands the model on **Z = 0** and, if you
tell it one known distance, brings it to **real size**. The result is baked into the mesh, so the
object transform stays clean.

It tells you how good the result is (a match percentage, alternative planes, a colour map of where
the two sides differ), and every step can be undone at once, even after the file was saved.

![Before, after and symmetry colours](docs/preview.png)

*Formerly ScanAlign.*

## What it does

| Tool | For |
|---|---|
| **Find Mirror Plane** | Finds the plane the scan is symmetric about and puts it on X = 0. Copes with a missing side, holes and noise. Shows the symmetry error in mm. |
| **Match % and candidates** | How much of the model lands on its own mirror image (good / fair / weak), plus up to two other planes the search found: one click switches to them. |
| **Symmetry Colours** | Colours the model green where left and right match across X = 0, yellow / orange a little off, red where they differ. Fast on millions of vertices. |
| **Ignore Floor** | A floor or turntable scanned with the model, and stray specks, are left out of the search. |
| **Refine** | Fine-tunes a mirror plane that is already close, on more points. |
| **Mirror from Selection** | Edit Mode: pick 3+ vertices on the centre line yourself (nose and chin, a car's centre line). |
| **Floor from Selection** | Edit Mode: pick a face that should stand flat (base, flange, mounting face). Keeps the mirror plane. |
| **Align Principal Axes** | Parts with no mirror (one door, a bracket): length, width and thickness onto the world axes. |
| **Floor & Centre** | Stands the model on Z = 0, centred on Y. |
| **Face back / Upside down / +90** | Quick turns when the direction came out wrong. |
| **Real Size from 2 Points** | Pick 2 vertices and type their real distance (hole spacing, wheel base). |
| **Mirror Preview** | Wire mirror image across X = 0: where it lies on the scan, the symmetry is right. |

**Original Position** undoes everything Poise did to the selected objects, even after saving and
reopening the file. The mirror search runs with a progress bar; Esc cancels.

By default the result is baked into the mesh and the object transform stays clean (location 0,
rotation 0, scale 1). Several selected pieces of one scan move together.

![Workflow](docs/workflow.png)

## Install

Blender 4.2+: Download `poise-0.4.0.zip` from [Releases](https://github.com/MaciejStann/poise/releases), then *Edit > Preferences > Get Extensions > Install from Disk* and pick it.
The panel is in the 3D Viewport sidebar (N), tab **Poise**.

## How the mirror search works

The scan is sampled (8,000 points). Every direction on a half sphere is tried at several offsets
and scored by how close the scan's mirror image lies to the scan. The best few are refined with
trimmed ICP: the mirrored copy is moved rigidly onto the scan, leaving out the worst matches,
so a missing side or loose bits do not pull the plane. Mirror + that move is a reflection about
the true plane. Planes are judged by how much of the scan their mirror image covers, so a flat
part is not folded onto its own mid-surface, and a last step lines up outlines and holes.

## License

GPL-3.0-or-later.

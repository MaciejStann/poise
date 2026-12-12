# Changelog

## 0.3.0 - 2026-12-12

- Renamed **Poise** (was ScanAlign): it lines up any mesh, not only scans. Extension id, operators and the sidebar tab changed; remove ScanAlign before installing.
- Match %: how much of the model lands on its own mirror image, with good / fair / weak.
- Candidates: the search keeps up to three different mirror planes; the panel switches between them in one click.
- Symmetry Colours: green / yellow / orange / red on the model by how well left and right match across X = 0 (vectorised, fine for millions of vertices). Click again to hide.
- Ignore Floor (on by default): a floor or turntable under the model and stray specks are left out of the search.
- Original Position: undoes every Poise step on the selected objects (kept in the file).
- Find Mirror Plane runs with a progress bar and the percentage in the header; Esc cancels and nothing moves.
- Faster on big scans (the search works on a cleaned sample).

## 0.2.0 - 2026-12-11

- **Mirror search for thin, flat parts** (covers, brackets, panels): the plane is chosen by how much of the scan its mirror image covers, not by a mean distance. A flat part no longer gets aligned to its own mid-surface or to a plane a few degrees off; the outline and holes steer it.
- Last fine-tuning step that lines up outlines and holes (capped distances).
- **Refine** button: fine-tunes a plane that is already close (after the search, or after placing it by hand) on more points.

## 0.1.0 - 2026-12-11

- First version: automatic mirror plane, mirror and floor from a selection, principal axes, floor & centre, quick turns, real size from 2 points, mirror preview. Baked into the mesh by default.

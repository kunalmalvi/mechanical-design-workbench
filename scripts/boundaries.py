"""Geometric identification of planar mesh boundaries independent of native surface numbering."""

import numpy as np
from caseio import check, fields, scalar


def orient_exterior(nodes, tets, faces):
    """Point each exterior triangle away from the opposite vertex of its unique incident tet."""
    owner = {tuple(sorted(map(int, f))): None for f in faces}
    check(len(owner) == len(faces), "duplicated exterior triangle")
    for tet in tets:
        for i in range(4):
            key = tuple(sorted(int(tet[j]) for j in range(4) if i != j))
            if key in owner:
                check(owner[key] is None, "interior triangle in boundary")
                owner[key] = tet[i]
    check(all(i is not None for i in owner.values()), "orphaned surface")
    xyz = nodes[faces]
    opposite = nodes[[owner[tuple(sorted(map(int, f)))] for f in faces]]
    dots = np.einsum(
        "ij,ij->i", np.cross(xyz[:, 1] - xyz[:, 0], xyz[:, 2] - xyz[:, 0]), opposite - xyz[:, 0]
    )
    check(np.all(np.isfinite(dots)) and np.all(dots != 0), "degenerate boundary tetrahedron")
    outward = faces.copy()
    inward = dots > 0
    outward[inward] = faces[inward][:, [0, 2, 1]]
    return outward


def catalog(triangles, ids):
    crosses = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    lengths = np.linalg.norm(crosses, axis=1)
    check(np.isfinite(lengths).all() and np.min(lengths) > 0, "invalid surface facets")
    unit = crosses / lengths[:, None]
    areas = lengths / 2
    table = {}
    for tag in np.unique(ids):
        keep = ids == tag
        vertices = triangles[keep].reshape(-1, 3)
        centroid = np.average(triangles[keep].mean(axis=1), axis=0, weights=areas[keep])
        normals = unit[keep]
        normal = normals[0]
        planar = (
            np.max(np.linalg.norm(normals - normal, axis=1)) <= 1e-7
            and np.max(np.abs((vertices - centroid) @ normal)) <= 1e-6
        )
        table[str(tag)] = dict(
            min_mm=vertices.min(0),
            max_mm=vertices.max(0),
            centroid_mm=centroid,
            area_mm2=float(areas[keep].sum()),
            outward=normal if planar else None,
        )
    return areas, table


def identify(table, selection):
    """Require exactly one complete planar facet group. No nearest-face fallback."""
    fields(selection, "centroid_mm outward area_mm2", "bounds_mm")

    def vector(values):
        check(isinstance(values, list) and len(values) == 3, "XYZ vector required")
        return np.array([scalar(a) for a in values])

    center = vector(selection["centroid_mm"])
    normal = vector(selection["outward"])
    area = scalar(selection["area_mm2"], 0)
    check(abs(np.linalg.norm(normal) - 1) <= 1e-7, "outward must be a unit vector")
    if "bounds_mm" in selection:
        low, high = map(vector, selection["bounds_mm"])
        check(np.all(low <= high), "invalid target bounds")
    matches = []
    for key, candidate in table.items():
        if candidate["outward"] is None:
            continue
        if np.linalg.norm(candidate["outward"] - normal) > 1e-7:
            continue
        if np.linalg.norm(candidate["centroid_mm"] - center) > 1e-5:
            continue
        if abs(candidate["area_mm2"] - area) > max(1e-7, 1e-7 * area):
            continue
        if "bounds_mm" in selection and (
            np.max(abs(candidate["min_mm"] - low)) > 1e-5
            or np.max(abs(candidate["max_mm"] - high)) > 1e-5
        ):
            continue
        matches.append(int(key))
    check(
        len(matches) == 1,
        f"expected one planar surface, found {len(matches)}. Inspect surfaces.json",
    )
    return matches[0]

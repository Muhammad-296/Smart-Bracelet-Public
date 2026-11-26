"""Render the printed geometry and preview an optional contrast finish."""
import json
from pathlib import Path

import cadquery as cq
import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon
from mpl_toolkits.mplot3d import proj3d
from mpl_toolkits.mplot3d.art3d import Poly3DCollection


root = Path(__file__).resolve().parent
config = json.loads((root / "dimensions.json").read_text())
items = json.loads((root / "parts_manifest.json").read_text())
lid_floor = config["height"] + 2.5 - config["lid_accent_depth"]
teal = (0.08, 0.60, 0.64)
light = np.array([-0.35, -0.55, 1.0])
light /= np.linalg.norm(light)


def surface_colors(name, shape, color):
    if not name.startswith("02_"):
        return [(shape, color)]
    faces = []
    for face in shape.Faces():
        bounds = face.BoundingBox()
        lid_accent = bounds.zlen < 1e-6 and abs(bounds.zmin - lid_floor) < 1e-6
        faces.append((face, teal if lid_accent else color))
    return faces


scenes = []
for item in items:
    name = item["name"]
    shape = cq.importers.importStep(str(root / "STEP" / f"{name}.step")).val()
    surfaces = surface_colors(name, shape, item["color"])
    triangles = []
    colors = []
    for face, color in surfaces:
        if item["rotation"]:
            face = face.rotate((0, 0, 0), item["rotation"][0], item["rotation"][1])
        face = face.translate(tuple(item["offset"]))
        vertices, indices = face.tessellate(.30, .22)
        if not indices:
            continue
        vertex_array = np.array([(v.x, v.y, v.z) for v in vertices])
        tri = vertex_array[np.asarray(indices)]
        normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        normals /= np.maximum(np.linalg.norm(normals, axis=1)[:, None], 1e-10)
        shade = .55 + .45 * np.abs(normals @ light)
        triangles.append(tri)
        colors.append(np.clip(np.asarray(color)[None, :] * shade[:, None] + .025, 0, 1))
    scenes.append((name, np.concatenate(triangles), np.concatenate(colors)))


def draw(ax, elevation, azimuth, exploded=False, zoom=1):
    points = []
    for name, triangles, colors in scenes:
        lift = 0
        if exploded:
            if name.startswith(("02_", "23_", "24_", "29_", "42_", "44_", "45_")):
                lift = 125
            elif name.startswith(("18_", "19_", "20_", "21_", "22_", "40_")):
                lift = 115
            elif name.startswith(("13_", "14_", "15_", "16_", "17_", "38_")):
                lift = 94
            elif name.startswith(("06_", "07_", "25_", "26_", "30_", "35_", "36_", "37_", "39_")):
                lift = -35
        triangles = triangles + np.array([0, 0, lift])
        points.append(triangles.reshape(-1, 3))
        ax.add_collection3d(Poly3DCollection(
            triangles, facecolors=colors, edgecolors="none",
            linewidths=0, antialiased=False, zsort="average",
        ))
    points = np.concatenate(points)
    low, high = points.min(axis=0), points.max(axis=0)
    ax.set_xlim(low[0] - 5, high[0] + 5)
    ax.set_ylim(low[1] - 5, high[1] + 5)
    ax.set_zlim(low[2] - 5, high[2] + 5)
    ax.set_box_aspect(high - low, zoom=zoom)
    ax.view_init(elevation, azimuth)
    ax.set_proj_type("ortho")
    ax.set_axis_off()

    # Show the color in the visible recess. Project its true outline separately
    # so the triangulated case wall cannot cover sections of the finish.
    side = np.sign(np.sin(np.radians(azimuth)))
    depth = config["width"] / 2 - config["side_accent_depth"]
    half_length = config["side_accent_length"] / 2
    half_height = config["side_accent_height"] / 2
    radius = 2
    boundary = []
    for index, (x_sign, z_sign) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        angles = np.linspace(index * np.pi / 2, (index + 1) * np.pi / 2, 12)
        for angle in angles:
            x = x_sign * (half_length - radius) + radius * np.cos(angle)
            z = config["side_accent_center_z"] + z_sign * (half_height - radius) + radius * np.sin(angle)
            boundary.append((x, side * depth, z))
    x, y, z = np.array(boundary).T
    x2d, y2d, _ = proj3d.proj_transform(x, y, z, ax.get_proj())
    ax.figure.add_artist(Polygon(np.column_stack((x2d, y2d)), transform=ax.transData,
                                 facecolor=teal, edgecolor="none", zorder=10))


fig = plt.figure(figsize=(16, 10), facecolor="white")
for index, title in enumerate(("Assembled", "Centered Pi and R6 carrier"), 1):
    ax = fig.add_subplot(1, 2, index, projection="3d")
    draw(ax, 37, -63, exploded=index == 2)
    ax.set_title(title, fontsize=17, color="#10243a")
fig.subplots_adjust(left=0, right=1, bottom=.04, top=.93, wspace=0)
fig.savefig(root / "Assembly_Preview.png", dpi=150)
plt.close(fig)

fig = plt.figure(figsize=(8.8, 6.1), facecolor="#f4f7f8")
ax = fig.add_axes([0, 0, 1, 1], projection="3d", facecolor="#f4f7f8")
draw(ax, 42, -60, zoom=1.26)
fig.savefig(root / "Exterior_Preview.png", dpi=155)
plt.close(fig)
print("Exterior and assembly previews rendered")

"""Generate the standalone MapLibre daylight style."""
import json
from pathlib import Path

layers = [{"id": "land", "type": "background", "paint": {"background-color": "#F3F5F2"}}]
style = {
    "version": 8, "name": "郑州 · 龙子湖日景",
    "center": [113.68, 34.76], "zoom": 11,
    "light": {"anchor": "map", "position": [1.4, 220, 36], "intensity": 0.38, "color": "#fffdf7"},
    "sources": {"zz": {"type": "vector", "url": "pmtiles:///map/zhengzhou.pmtiles",
                       "attribution": "© OpenStreetMap contributors · ODbL 1.0 · Protomaps · Natural Earth"}},
    "sprite": "/map/sprites/campus-sprite",
    "glyphs": "/map/glyphs/{fontstack}/{range}.pbf", "layers": layers,
}
kind = ["get", "kind"]
detail = ["get", "kind_detail"]
name = ["coalesce", ["get", "name:zh"], ["get", "name"]]
polygon = ["==", ["geometry-type"], "Polygon"]
point = ["==", ["geometry-type"], "Point"]
linear = ["==", ["geometry-type"], "LineString"]


def kinds(*values):
    return ["in", kind, ["literal", values]]


def zoom(*pairs):
    return ["interpolate", ["linear"], ["zoom"], *pairs]


def add(key, source, typ, paint, condition=None, start=0, layout=None, end=24):
    layer = {"id": key, "type": typ, "source": "zz", "source-layer": source, "paint": paint}
    if condition:
        layer["filter"] = condition
    if start:
        layer["minzoom"] = start
    if end < 24:
        layer["maxzoom"] = end
    if layout:
        layer["layout"] = layout
    layers.append(layer)


def line(key, source, color, width, condition, start, **paint):
    add(key, source, "line", {"line-color": color, "line-width": width, **paint},
        condition, start, {"line-cap": "round", "line-join": "round"})


add("earth", "earth", "fill", {"fill-color": "#F3F5F2"}, polygon)
add("vegetation", "landcover", "fill", {"fill-color": "#DCEBD1"}, kinds("wood", "forest", "grass"))
add("land-use", "landuse", "fill", {"fill-color": ["match", kind,
    ["wood", "forest", "garden", "nature_reserve"], "#BFE0AC",
    ["grass", "grassland", "park", "golf_course", "scrub"], "#CFE8BF",
    ["school", "kindergarten"], "#E5EEDC", ["university", "college"], "#DAECCD",
    ["pitch", "playground"], "#ACD6AC", "residential", "#EDEFEA",
    "hospital", "#F6EAE7", "industrial", "#E7E8E7", "commercial", "#F2EEE6",
    "farmland", "#EBF1E1", "wetland", "#C4E2D3", "#EEF2EC"]}, polygon)
line("campus-edge", "landuse", "#AACB9F", zoom(12, 0.5, 16, 2), kinds("college", "university"), 12)
line("district-borders", "boundaries", "#A0ADB8", 1.2, kinds("locality", "county"), 8,
     **{"line-dasharray": [4, 4], "line-opacity": 0.65})
line("shore", "water", "#70B7DB", zoom(9, 0.8, 15, 3), polygon, 6)
add("lakes", "water", "fill", {"fill-color": "#8ECAE6"}, polygon)
line("rivers", "water", "#80C3E2", zoom(9, 1, 11, 2.4, 15, 7, 18, 14),
     ["all", linear, kinds("river", "canal")], 8)
line("streams", "water", "#8ECAE6", zoom(12, 1, 17, 3), ["all", linear, kinds("stream", "ditch", "drain")], 12)
line("rail", "transit", "#C1C7C8", zoom(11, 0.9, 16, 2.5), ["all", linear, ["==", detail, "rail"]], 10,
     **{"line-dasharray": [4, 2]})
line("walkways", "roads", "#FFFCF3", zoom(14, 1, 17, 3.2), kinds("path"), 14)
for key, condition, start, color, casing, widths in [
    ("local", kinds("minor_road", "other"), 12, "#FBFAF6", "#DADBD4", [0.4, 1.7, 4, 10]),
    ("arterial", ["all", kinds("major_road"), ["!=", detail, "trunk"]], 8,
     "#FFFFFF", "#CED6D5", [1.1, 3.6, 7, 16]),
    ("express", ["any", kinds("highway"), ["==", detail, "trunk"]], 6,
     "#FFE7B5", "#E4CBA0", [2.2, 5, 9, 20])]:
    for suffix, shade, delta in (("-case", casing, 1.5), ("", color, 0)):
        stops = [item for z, w in zip((11, 13, 15, 18), widths) for item in (z, w + delta)]
        line(key + suffix, "roads", shade, zoom(7, 0.25, *stops), condition, start,
             **{"line-opacity": ["case", ["has", "is_tunnel"], 0.52, 1]})

height = ["coalesce", ["get", "height"], 16]
add("urban-blocks", "buildings", "fill-extrusion", {
    "fill-extrusion-color": ["interpolate", ["linear"], height, 0, "#F2EFE6", 18, "#E8E6DF",
                             50, "#DFE3E6", 120, "#CAD6DF"],
    "fill-extrusion-height": zoom(13, 0, 14.5, height),
    "fill-extrusion-base": zoom(13, 0, 14.5, ["to-number", ["get", "min_height"], 0]),
    "fill-extrusion-vertical-gradient": True, "fill-extrusion-opacity": 0.98}, polygon, 13)


def label(key, source, condition, start, size, color, weight="Regular", end=24, **opts):
    layout = {"text-field": name, "text-font": ["Noto Sans " + weight], "text-size": size,
              "text-max-width": 12, "text-padding": 5, **opts}
    add(key, source, "symbol", {"text-color": color, "text-halo-color": "#FFFFFF",
        "text-halo-width": 1.65, "text-halo-blur": 0.45}, ["all", ["!=", name, ""], condition], start, layout, end)


label("minor-road-names", "roads", kinds("minor_road"), 15, 13, "#67757B",
      **{"symbol-placement": "line", "symbol-spacing": 420})
label("road-names", "roads", kinds("major_road", "highway"), 11,
      zoom(11, 12, 14, 15, 17, 17), "#586970",
      **{"symbol-placement": "line", "symbol-spacing": 460, "text-letter-spacing": 0.06})
label("river-names", "water", ["all", linear, kinds("canal", "river")], 10, 16, "#20688C", "Medium",
      **{"symbol-placement": "line", "symbol-spacing": 520, "text-letter-spacing": 0.16})
label("neighbourhoods", "places", kinds("neighbourhood", "macrohood"), 12, 15, "#4C6572", "Medium")
label("districts", "places", ["in", detail, ["literal", ["city", "town"]]], 7,
      zoom(8, 13, 11, ["case", ["==", name, "郑州市"], 29, ["==", detail, "town"], 15, 20], 14, 23), "#344D5C", "Medium", 14,
      **{"symbol-sort-key": ["to-number", ["get", "min_zoom"], 10], "text-letter-spacing": 0.08})
label("city-lakes", "pois", ["all", point, kinds("water"), ["==", name, "龙子湖"]], 10, 16, "#17688F", "Medium", 13)
label("lake-names", "water", point, 13, 19, "#17688F", "Medium", **{"text-letter-spacing": 0.15})
label("universities", "pois", ["all", point, kinds("university", "college"),
      ["!=", ["slice", name, -1], "门"]], 12,
      zoom(12, 14, 14.5, 18, 17, 21), "#263F50", "Medium",
      **{"icon-image": "pin-campus-pending", "icon-size": 0.81, "icon-anchor": "bottom",
       "text-anchor": "top", "text-offset": [0, 0.12], "symbol-sort-key": ["case", kinds("university"), 0, 1]})
Path("public/map/style.daylight.json").write_text(json.dumps(style, ensure_ascii=False, indent=2) + "\n")

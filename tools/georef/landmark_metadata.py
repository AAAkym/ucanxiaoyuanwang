"""T1 display metadata. Heights are model estimates, not surveyed elevations."""

# Display name, use, above-ground storeys, highest architectural point (m).
T1 = {
    "huel-bldg-574058103": ("图书馆", "library", 12, 60),
    "huel-bldg-574058101": ("知行楼（综合实验楼）", "lab", 6, 26),
    "huel-bldg-central-ne": ("鼎新楼A座（钟塔）", "auditorium", 5, 40),
    "huel-bldg-central-w": ("鼎新楼B座", "training", 5, 22),
    "huel-bldg-south-w": ("南门（正门）", "gate", 1, 12.6),
    "henau-bldg-574091420": ("图书馆", "library", 5, 43.4),
    "henau-bldg-574392449": ("英林讲堂", "lecture_hall", 4, 28.5),
    "henau-bldg-1079770665": ("南门", "gate", 1, 10.5),
}


def apply_landmarks(data):
    for b in data["buildings"]:
        key = b["building_id"]
        if key not in T1:
            continue
        name, category, levels, height = T1[key]
        b.update(name=name, category=category, levels=levels, height_m=height,
                 height_source="model_estimate", is_hero_landmark=True)
        if "height" in b:
            b.update(height=height, floors=levels)
        if key == "huel-bldg-central-ne":
            b.update(body_height_m=21, height_source="clock_estimate")
        if key == "henau-bldg-574091420":
            b.update(body_height_m=22, height_source="roof_estimate")
        if key == "huel-bldg-south-w":
            # Keep the two original surveyed polygons for site construction.
            # Select both wings and the inscription as one T1 object.
            b.update(body_height_m=12, selection_bounds_enu=[-40.34, -428.83, 50.46, -388.25])

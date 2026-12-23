"""Cache complete Overpass geometries and native 256 px XYZ tiles."""

import json
import math
import time
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "private/georef-cache"
SRC = ROOT / "private/campus-sources"
OUT = ROOT / "data/spatial"
SITES = {
    "henau-longzihu": (545129410, (34.7935, 113.8080, 34.8075, 113.8245)),
    "huel-zhengdong": (182722916, (34.7775, 113.8065, 34.7905, 113.8215)),
    "henu-longzihu": (1036208264, (34.8125, 113.8060, 34.8255, 113.8235)),
}
OVERPASS = "https://overpass-api.de/api/interpreter"
ESRI = "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/18/{y}/{x}"
Z = 18


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def load(path):
    return json.loads(path.read_text())


def tile(lon, lat):
    return ((lon + 180) / 360 * 2**Z, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) * 2 ** (Z - 1))


def lonlat(x, y):
    return (x / 2**Z * 360 - 180, math.degrees(math.atan(math.sinh(math.pi * (1 - y / 2 ** (Z - 1))))))


def download(url, accept, decode):
    for i in range(5):
        try:
            req = Request(url, headers={"User-Agent": "ZhengzhouCampusDigitalTwin/1.0", "Accept": accept})
            with urlopen(req, timeout=120) as response:
                raw = response.read()
            decode(raw)
            return raw
        except Exception as exc:
            print(url[:80], exc, flush=True)
            if i == 4:
                raise
            time.sleep(2 ** (i + 1))


def osm_path(site):
    return CACHE / ("osm_" + site.replace("-", "_") + ".json")


def osm(site):
    boundary, bbox = SITES[site]
    path = osm_path(site)
    if path.exists():
        return
    filters = [
        '["building"]',
        '["highway"]',
        '["natural"="water"]',
        '["water"]',
        '["waterway"]',
        '["leisure"~"^(pitch|track|stadium|sports_centre)$"]',
        '["barrier"~"gate"]',
        '["entrance"]',
    ]
    query = (
        "[out:json][timeout:90];(way(%d);" % boundary
        + "".join(f"nwr{f}({','.join(map(str, bbox))});" for f in filters)
        + ");out geom;"
    )

    def verify(raw):
        data = json.loads(raw)
        if data.get("remark") or not any(e["id"] == boundary and e.get("geometry") for e in data["elements"]):
            raise ValueError(data.get("remark", "Boundary missing"))

    path.write_bytes(download(OVERPASS + "?" + urlencode({"data": query}), "application/json", verify))
    path.with_suffix(".ql").write_text(query)
    print(site, path.stat().st_size, flush=True)


def get_tile(xy):
    x, y = xy
    path = CACHE / "tiles18" / f"{y}_{x}.jpg"

    def decode(raw):
        im = Image.open(BytesIO(raw)).convert("RGB")
        if im.size != (256, 256):
            raise ValueError(im.size)
        return im

    if not path.exists():
        path.write_bytes(download(ESRI.format(y=y, x=x), "image/jpeg", decode))
    return x, y, decode(path.read_bytes())


def mosaic(site):
    s, w, n, e = SITES[site][1]
    if site.startswith("huel"):
        e = 113.829  # include raw schematic extent in the diagnostic
        n = 34.792
    x0, y0 = map(math.floor, tile(w, n))
    x1, y1 = map(math.floor, tile(e, s))
    image = Image.new("RGB", ((x1 - x0 + 1) * 256, (y1 - y0 + 1) * 256))
    coords = [(x, y) for y in range(y0, y1 + 1) for x in range(x0, x1 + 1)]
    print(site, len(coords), image.size, flush=True)
    with ThreadPoolExecutor(6) as pool:
        for x, y, im in pool.map(get_tile, coords):
            image.paste(im, ((x - x0) * 256, (y - y0) * 256))
    path = CACHE / f"esri_z18_{site.split('-')[0]}.jpg"
    image.save(path, quality=97, subsampling=0)
    save(
        path.with_suffix(".json"),
        dict(
            source=ESRI,
            crs="EPSG:3857",
            zoom=Z,
            tile_size=256,
            x_min=x0,
            y_min=y0,
            x_max_inclusive=x1,
            y_max_inclusive=y1,
            size_px=image.size,
            nw_wgs84=lonlat(x0, y0),
            se_wgs84=lonlat(x1 + 1, y1 + 1),
        ),
    )


if __name__ == "__main__":
    (CACHE / "tiles18").mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(1) as worker:
        jobs = [worker.submit(osm, site) for site in SITES]
        for site in list(SITES)[:2]:
            mosaic(site)
        for job in jobs:
            job.result()

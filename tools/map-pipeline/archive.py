"""Preserve Protomaps MVT layers, expose transit features and inventory names."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

from mapbox_vector_tile.Mapbox.vector_tile_pb2 import tile
from pmtiles.reader import MmapSource, Reader, all_tiles
from pmtiles.tile import zxy_to_tileid
from pmtiles.writer import write

TRANSIT = {"roads": {"rail"}, "pois": {"station", "bus_stop", "bus_station",
                                       "subway_entrance", "stop"}}
FIELDS = ("kind", "kind_detail", "name", "name:zh")


def process(raw, counts, chars, derive):
    data = gzip.decompress(raw)
    extra = tile()
    transit = extra.layers.add(name="transit", version=2)
    transit.keys.extend(FIELDS)
    indices = {}
    for layer in tile.FromString(data).layers:
        counts[layer.name] += len(layer.features)
        if "name" not in layer.keys and layer.name not in TRANSIT:
            continue
        keys = list(layer.keys)
        values = [v.string_value for v in layer.values]
        for feature in layer.features:
            tags = feature.tags
            props = {keys[k]: values[v] for k, v in zip(tags[::2], tags[1::2])}
            for key in ("name", "name:zh"):
                if key in props:
                    chars.update(props[key])
            if not derive or props.get("kind") not in TRANSIT.get(layer.name, ()):
                continue
            if transit.features:
                assert transit.extent == layer.extent
            transit.extent = layer.extent
            dest = transit.features.add()
            dest.CopyFrom(feature)
            del dest.tags[:]
            for i, key in enumerate(FIELDS):
                if value := props.get(key):
                    if value not in indices:
                        indices[value] = len(transit.values)
                        transit.values.add(string_value=value)
                    dest.tags.extend((i, indices[value]))
    if not transit.features:
        return raw
    counts["transit"] += len(transit.features)
    # MVT's only top-level field is repeated layers. Leave original bytes intact.
    return gzip.compress(data + extra.SerializeToString(), mtime=0)


def main(source, target, build, inventory):
    counts, chars = Counter(), set()
    with open(source, "rb") as archive, write(target) as out:
        buffer = MmapSource(archive)
        reader = Reader(buffer)
        meta = reader.metadata()
        derive = not any(l["id"] == "transit" for l in meta["vector_layers"])
        for xyz, raw in all_tiles(buffer):
            out.write_tile(zxy_to_tileid(*xyz), process(raw, counts, chars, derive))
        if derive:
            meta["vector_layers"].append({"id": "transit", "fields": dict.fromkeys(FIELDS, "String"),
                "description": "Derived from roads (rail) and pois (station, bus_stop, bus_station, subway_entrance, stop)"})
        meta["source_build"] = build
        meta["layer_feature_counts"] = dict(counts)
        out.finalize(reader.header(), meta)
    print(counts)
    chars.update(Path("docs/reference/郑州高校候选底册.csv").read_text(encoding="utf-8-sig"))
    chars.update("郑州联通校园网一站式看台龙子湖校区宿舍楼教学楼行政办公图书馆体育场操场大门公寓食堂餐厅实验中心综合楼号栋座区东南西北全覆盖部分未覆盖待核不在服务范围现场待验收建议")
    Path(inventory).write_text("".join(sorted(chars)), encoding="utf-8")
    print(len(chars), "codepoints", sorted({ord(c)//256 for c in chars}))


if __name__ == "__main__":
    main(*sys.argv[1:])

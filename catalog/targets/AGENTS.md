# Agent guide: gridfinder electrification targets

Every claim here is quoted from the [Zenodo record](https://doi.org/10.5281/zenodo.3369106) (the concept DOI, which resolves to the newest version) or the
[paper](https://doi.org/10.1038/s41597-019-0347-4), or was measured from the file. The data is
<https://data.source.coop/portolan-mirrors/gridfinder/targets/targets.tif>.

## What a pixel is

The record: "Binary raster showing locations predicted to be connected to distribution grid."
The paper makes it from night-time lights:
"twelve months of night-time lights imagery from VIIRS" are merged and filtered, then
"A threshold is then applied to create a binary raster of electrification targets";
"we settled on a value of 0.1". The year of the night-time lights is in
the [catalog README](../README.md), from Table 1 of the paper.

| Property | Value |
|---|---|
| CRS | WGS 84 (EPSG:4326) |
| Cell | 1/240 degree (15 arc-seconds, about 463 m at the equator) |
| Type | Byte: 1 = target |
| Nodata | 0: every cell that is not a target |
| Overviews | nearest neighbour |

## Recipe: target cells inside a country

Python with rasterio, shapely and DuckDB (Kenya, from the Natural Earth 10m countries; the
border is already in WGS 84):

```python
import duckdb, numpy as np, rasterio
from rasterio.mask import mask
from shapely import from_wkb
from shapely.geometry import mapping

NE = "https://parquetry.geomermaids.com/natural-earth/v5.1.2/10m/admin_0_countries.parquet"
TARGETS = "https://data.source.coop/portolan-mirrors/gridfinder/targets/targets.tif"
con = duckdb.connect()
con.execute("INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs")
wkb = con.execute(f"SELECT ST_AsWKB(geometry) FROM read_parquet('{NE}') WHERE ADM0_A3 = 'KEN'").fetchone()[0]
with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"), rasterio.open(TARGETS) as ds:
    t, _ = mask(ds, [mapping(from_wkb(bytes(wkb)))], crop=True, filled=True, nodata=0)
print(f"{np.count_nonzero(t == 1):,} target cells in Kenya")
```

It prints the number of target cells inside Kenya.

## Quirks

- **Count cells, not area.** A cell is 1/240 degree on each side, so its area shrinks with
  latitude; to get an area, weight each cell by its latitude or reproject.
- **Nodata is everything else.** The file cannot tell an unlit cell from one the model did not
  cover.
- **The visual COG exaggerates at low zoom.** `targets-visual.tif` is a Web Mercator picture;
  its overviews mark a coarse cell when targets are the most common valid value in it, so small
  targets look larger on a world map. Count from `targets.tif`.
- **False positives.** The paper: a more lenient threshold "creates many more false positives".

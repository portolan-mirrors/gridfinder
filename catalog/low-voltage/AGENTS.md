# Agent guide: gridfinder low-voltage infrastructure

Every claim here is quoted from the [Zenodo record](https://doi.org/10.5281/zenodo.3369106) (the concept DOI, which resolves to the newest version) or the
[paper](https://doi.org/10.1038/s41597-019-0347-4), or was measured from the file. The data is
<https://data.source.coop/portolan-mirrors/gridfinder/low-voltage/lv.tif>.

## What a pixel is

The record: "Raster of predicted low-voltage infrastructure in kilometres per cell." The paper
defines low voltage as "below 1 kV" and gives the length of low-voltage line in a cell as a
function of peak demand, cell area, household size, electrified population and line capacity,
"where length is the length of low-voltage lines in that cell".

| Property | Value |
|---|---|
| CRS | World Mollweide (ESRI:54009), equal-area; `proj:wkt2` on the `data` asset |
| Cell | 250 m x 250 m (`proj:transform`) |
| Type | Float32, km of low-voltage line in the cell |
| Nodata | 0: no predicted low-voltage line |
| Overviews | average of the valid cells |

The statistics on the `data` asset's band (`bands[0].statistics`) are GDAL's, computed over the
valid cells when the COG was written.

## Recipe: low-voltage km inside a country

Project the border to the raster's CRS, cut the window, and sum. Python with rasterio, shapely
and DuckDB (Kenya, from the Natural Earth 10m countries; use `ADM0_A3`):

```python
import duckdb, numpy as np, rasterio
from rasterio.mask import mask
from rasterio.warp import transform_geom
from shapely import from_wkb
from shapely.geometry import mapping

NE = "https://parquetry.geomermaids.com/natural-earth/v5.1.2/10m/admin_0_countries.parquet"
LV = "https://data.source.coop/portolan-mirrors/gridfinder/low-voltage/lv.tif"
con = duckdb.connect()
con.execute("INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs")
wkb = con.execute(f"SELECT ST_AsWKB(geometry) FROM read_parquet('{NE}') WHERE ADM0_A3 = 'KEN'").fetchone()[0]
border = mapping(from_wkb(bytes(wkb)))
with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"), rasterio.open(LV) as ds:
    shape = transform_geom("EPSG:4326", ds.crs, border)   # the border to World Mollweide
    lv, _ = mask(ds, [shape], crop=True, filled=True, nodata=0)
print(f"{np.count_nonzero(lv):,} cells, {lv.sum():,.0f} km of predicted low-voltage line")
```

It prints the number of cells with a value and their total km inside Kenya.

## Quirks

- **Sum, do not average.** Each value is a length inside one cell, so the total over an area is
  the sum. Because the grid is equal-area, a mean over cells is a density per 0.0625 km².
- **Overviews average.** The internal overviews average the valid cells, so a sum read from an
  overview is not the sum of the full-resolution cells. Read the full resolution for totals.
- **The visual COG is a picture.** `lv-visual.tif` holds the class number (1 to 7) of each cell
  on a Web Mercator grid, for maps; its classes are in [README.md](README.md).
- **A heuristic, not mapped lines.** The paper: "The small geographic scale and prevalence of
  buried LV cables push the boundaries of satellite imagery detecting abilities", so the layer is
  built from "spatial heuristics".

# Agent guide: gridfinder predicted global power grid

Every claim here is quoted from the [Zenodo record](https://doi.org/10.5281/zenodo.3369106) (the concept DOI, which resolves to the newest version) or the
[paper](https://doi.org/10.1038/s41597-019-0347-4) (Arderne, Zorn, Nicolas and Koks, Scientific
Data 7, 19, 2020), or sits beside a query you can rerun. The root is
<https://data.source.coop/portolan-mirrors/gridfinder/catalog.json>.

## What this catalog holds

The gridfinder version is `gridfinder:version` on each collection; the model year is 2019 (Table 1 of the paper: OpenStreetMap networks of 2019,
VIIRS night-time lights of 2017, GHS population and urban extents of 2015). Three collections,
each a single file with no items:

| Collection | File | What a value is |
|---|---|---|
| [grid](grid/AGENTS.md) | `grid/gridfinder-grid.parquet` (GeoParquet) and `.pmtiles` | One power line: predicted by the model (`source` = `gridfinder`) or taken from OpenStreetMap (`openstreetmap`) |
| [low-voltage](low-voltage/AGENTS.md) | `low-voltage/lv.tif` (COG, World Mollweide, 250 m, Float32) | Predicted km of low-voltage line in the cell |
| [targets](targets/AGENTS.md) | `targets/targets.tif` (COG, WGS 84, 1/240 degree, Byte) | 1 where the cell is predicted to be connected to the distribution grid |

The record describes the three files: "grid.gpkg: Vectorized predicted distribution and
transmission line network, with existing OpenStreetMap lines tagged in the 'source' column";
"targets.tif: Binary raster showing locations predicted to be connected to distribution grid";
"lv.tif: Raster of predicted low-voltage infrastructure in kilometres per cell". The paper defines
the line voltages: "high voltage (HV, >70 kV) and medium voltage (MV, 10–70 kV)", and low voltage
as "below 1 kV".

## How to read it

Line length by source inside one country, with the country border from the Natural Earth 10m
admin-0 countries in the [Natural Earth Portolan catalog](https://parquetry.geomermaids.com/natural-earth/catalog/catalog.json).
Use `ADM0_A3`, not `ISO_A3`: Natural Earth writes `-99` in `ISO_A3` for France and Norway.

```sql
INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs;
SET geometry_always_xy = true;
WITH kenya AS (
  SELECT geometry AS border, ST_XMin(geometry) AS xmin, ST_YMin(geometry) AS ymin,
         ST_XMax(geometry) AS xmax, ST_YMax(geometry) AS ymax
  FROM read_parquet('https://parquetry.geomermaids.com/natural-earth/v5.1.2/10m/admin_0_countries.parquet')
  WHERE ADM0_A3 = 'KEN')
SELECT g.source, count(*) AS lines,
       round(sum(ST_Length_Spheroid(ST_Intersection(g.geometry, k.border))) / 1000) AS km
FROM read_parquet('https://data.source.coop/portolan-mirrors/gridfinder/grid/gridfinder-grid.parquet') g, kenya k
WHERE g.bbox.xmax >= k.xmin AND g.bbox.xmin <= k.xmax
  AND g.bbox.ymax >= k.ymin AND g.bbox.ymin <= k.ymax
  AND ST_Intersects(g.geometry, k.border)
GROUP BY g.source ORDER BY g.source;
```

It returns one row per `source` with the line count and the km inside Kenya. The lengths are
clipped to the border; the line counts include each line that crosses it. The bbox filter lets DuckDB read only the row groups of
the area, because the file is Hilbert-sorted.

The rasters are cloud-optimized GeoTIFFs; read a window with rasterio or GDAL. The
[low-voltage guide](low-voltage/AGENTS.md) sums the low-voltage km inside a country, and the
[targets guide](targets/AGENTS.md) counts the target cells.

## Join keys

None. The three collections share no id column; join them by location. The grid's `fid` is the
feature id inside grid.gpkg of this version only.

## Quirks that produce silently wrong answers

- **No voltage column.** `source` says who drew a line, not its voltage. The paper builds the
  medium-voltage network by connecting targets "through a least-cost routing algorithm following
  roads and known distribution lines (adopted from OpenStreetMap)".
- **DuckDB axis order.** DuckDB 2.0 refuses `ST_Length_Spheroid` until you set
  `geometry_always_xy`; set it to `true` (longitude, latitude). With `false` it reads the
  coordinates as latitude, longitude, and a sum over these lines comes out NaN. `length_km` holds the
  geodesic length of each whole line.
- **Three CRSs.** The GeoParquet and `targets.tif` are WGS 84 longitude and latitude; `lv.tif`
  is World Mollweide (ESRI:54009; the paper writes "EPSG:54009", which is the ESRI code). Project
  your area of interest to the raster's CRS, not the raster to yours.
- **Nodata is 0 in both rasters.** In `targets.tif` every cell that is not a target is nodata,
  so the file cannot tell "not electrified" from "not modelled". In `lv.tif` 0 is a cell with no
  predicted low-voltage line.
- **The visual COGs are pictures.** `lv-visual.tif` and `targets-visual.tif` hold class numbers
  on a Web Mercator grid, for maps. Use `lv.tif` and `targets.tif` for numbers.
- **A model, not a survey.** The paper: "An important limitation is that this dataset does not
  attempt to replicate actual network configurations or precise structures, as would be needed
  for electrical modelling such as power flow modelling".

## Structure

Each collection is one file at collection level (PORTO-CORE-017), so there are no items and no
`items.parquet`. Every `collection.json` links the upstream file it was converted from as its
`source` asset (on Zenodo), and links the previous gridfinder record on Zenodo as
`predecessor-version`.

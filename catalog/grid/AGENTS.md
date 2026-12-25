# Agent guide: gridfinder power lines

Every claim here is quoted from the [Zenodo record](https://doi.org/10.5281/zenodo.3369106) (the concept DOI, which resolves to the newest version) or the
[paper](https://doi.org/10.1038/s41597-019-0347-4), or sits beside a query. The file is
<https://data.source.coop/portolan-mirrors/gridfinder/grid/gridfinder-grid.parquet>, one row per
line of the upstream `grid.gpkg`. The row count is `table:row_count` in
[collection.json](collection.json).

## Columns

| Column | Meaning |
|---|---|
| `fid` | Feature id of the line in grid.gpkg; unique in this file |
| `source` | `gridfinder` (predicted by the model) or `openstreetmap` (an existing line from OpenStreetMap) |
| `length_km` | Geodesic length of the whole line on the WGS 84 ellipsoid, added by this mirror |
| `geometry` | LineString, WGS 84 longitude and latitude, as in grid.gpkg |
| `bbox` | The line's bounding box (GeoParquet 1.1 covering column) |

<!-- claim check: source holds only the two values, and fid is unique
SELECT 'bad source' FROM read_parquet('https://data.source.coop/portolan-mirrors/gridfinder/grid/gridfinder-grid.parquet') WHERE source NOT IN ('gridfinder', 'openstreetmap') OR source IS NULL
UNION ALL
SELECT 'repeated fid' FROM (SELECT fid FROM read_parquet('https://data.source.coop/portolan-mirrors/gridfinder/grid/gridfinder-grid.parquet') GROUP BY fid HAVING count(*) > 1)
-->

<!-- claim check: every line has a positive length
SELECT fid FROM read_parquet('https://data.source.coop/portolan-mirrors/gridfinder/grid/gridfinder-grid.parquet') WHERE length_km IS NULL OR length_km <= 0
-->

The record: "Vectorized predicted distribution and transmission line network, with existing
OpenStreetMap lines tagged in the 'source' column". The paper: "The HV and MV data are shared as
a single vector data file in the standard GeoPackage format". The file carries no voltage: a
`gridfinder` line is a predicted line, not necessarily medium voltage, and an `openstreetmap`
line is not necessarily high voltage. Version 1.0.0 ([record 3369107](https://zenodo.org/records/3369107)) shipped
the lines as two files named `mv.gpkg` and `hv.gpkg`; from 1.1.0 they are one `grid.gpkg` with a
`source` column and no voltage. This mirror hosts only the newest version.

## Recipes

Lines and length by source, over the whole file:

```sql
INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs;
SELECT source, count(*) AS lines, round(sum(length_km)) AS km
FROM read_parquet('https://data.source.coop/portolan-mirrors/gridfinder/grid/gridfinder-grid.parquet')
GROUP BY source ORDER BY source;
```

The lines in a box (here around Nairobi), reading only the row groups that cover it:

```sql
INSTALL spatial; LOAD spatial; INSTALL httpfs; LOAD httpfs;
SELECT fid, source, length_km, ST_AsText(geometry) AS wkt
FROM read_parquet('https://data.source.coop/portolan-mirrors/gridfinder/grid/gridfinder-grid.parquet')
WHERE bbox.xmin <= 37.0 AND bbox.xmax >= 36.7 AND bbox.ymin <= -1.2 AND bbox.ymax >= -1.4
ORDER BY length_km DESC LIMIT 10;
```

Length inside one country is in the [catalog guide](../AGENTS.md): clip with
`ST_Intersection` against a border, because `length_km` is the length of the whole line.

## Quirks

- `length_km` measures the whole line. A line that crosses a border counts in full unless you
  clip it, as the catalog guide does.
- `SET geometry_always_xy = true` before `ST_Length_Spheroid` or any spheroid function in DuckDB
  2.0, which refuses them otherwise.
- The PMTiles (`gridfinder-grid.pmtiles`, layer `grid`, `fid` and `source` only) are for maps:
  below zoom 11 tippecanoe simplifies the lines and drops the shortest where a tile is full.
  Count and measure from the GeoParquet.
- `fid` is the GeoPackage's own row id and is not stable between gridfinder versions.

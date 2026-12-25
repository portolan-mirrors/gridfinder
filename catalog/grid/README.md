# gridfinder power lines (predicted and OpenStreetMap)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/gridfinder/grid/collection.json) · [Source repository](https://github.com/portolan-mirrors/gridfinder) · [Report a problem](https://github.com/portolan-mirrors/gridfinder/issues) · [Hosting repository](https://source.coop/portolan-mirrors/gridfinder)

The global network of medium- and high-voltage power lines from [gridfinder](https://gridfinder.org) version 1.1.1: lines the model predicted from night-time lights and roads, and the existing lines it took from OpenStreetMap, told apart by `source`. One GeoParquet with map tiles. Read the [agent guide](AGENTS.md) for queries such as line length by country.

## What the data describes

The [Zenodo record](https://zenodo.org/records/3628142) describes the file as: "Vectorized predicted distribution and transmission line network, with existing OpenStreetMap lines tagged in the 'source' column" The [paper](https://doi.org/10.1038/s41597-019-0347-4): "This results in connected networks at two voltage levels we define as high voltage (HV, >70 kV) and medium voltage (MV, 10–70 kV)."

This mirror holds gridfinder 1.1.1 ([DOI 10.5281/zenodo.3628142](https://doi.org/10.5281/zenodo.3628142)), published on Zenodo on 2020-01-16. The model year is 2019: Table 1 of the paper lists the inputs as OpenStreetMap road and electricity networks of 2019, VIIRS night-time lights of 2017, GHS-POP population and GHS-SMOD urban extents of 2015, World Bank electrification rates of 2016. The data has not been updated since; the [repository](https://github.com/portolan-mirrors/gridfinder#how-this-mirror-stays-current) explains how the mirror would pick up a new version.

## Files

| Asset | File | Roles | Size | What it is |
|---|---|---|---|---|
| `data` | [gridfinder-grid.parquet](https://data.source.coop/portolan-mirrors/gridfinder/grid/gridfinder-grid.parquet) | data | 96.3 MB | Power lines, GeoParquet |
| `pmtiles` | [gridfinder-grid.pmtiles](https://data.source.coop/portolan-mirrors/gridfinder/grid/gridfinder-grid.pmtiles) | visual, overview | 452.7 MB | Power lines, PMTiles (layer: grid) |
| `source` | [grid.gpkg](https://zenodo.org/api/records/3628142/files/grid.gpkg/content) | source | 724.6 MB | grid.gpkg on Zenodo (upstream source) |

## Uses and limits of use

- The file has no voltage column: `source` tells a predicted line from an OpenStreetMap one, not HV from MV.
- The paper: "An important limitation is that this dataset does not attempt to replicate actual network configurations or precise structures, as would be needed for electrical modelling such as power flow modelling".
- Validation in the paper: "We show an accuracy of 75% across our validation set of 14 countries".

Queries are in the [agent guide](AGENTS.md).

## Columns

| Column | Type | Description |
|---|---|---|
| `fid` | int64 | Feature id of the line in the upstream grid.gpkg (unique, 1 to the row count). Not stable across gridfinder versions. |
| `source` | string | Where the line comes from: `gridfinder` for a line the model predicted, `openstreetmap` for an existing line from OpenStreetMap. The record: "existing OpenStreetMap lines tagged in the 'source' column". |
| `length_km` | float64 | Geodesic length of the line on the WGS 84 ellipsoid, in km, rounded to 4 decimals. Added by this mirror (DuckDB ST_Length_Spheroid). |
| `geometry` | GEOMETRY('OGC:CRS84') | The line (LineString, WGS 84 longitude and latitude), unchanged from grid.gpkg. |
| `bbox` | struct<xmin: double, ymin: double, xmax: double, ymax: double> | Bounding box of the line (xmin, ymin, xmax, ymax), the GeoParquet 1.1 covering column; filter on it to read only the row groups of an area. |

## Line colours

| `source` | Colour | Meaning |
|---|---|---|
| `gridfinder` | #e8590c | Predicted by the gridfinder model |
| `openstreetmap` | #1864ab | Existing line from OpenStreetMap |

## Map styles

| Style | File | What it shows |
|---|---|---|
| Lines by source (default) | [by-source](./styles/by-source.json) | Every line, coloured by `source`: `gridfinder` #e8590c (predicted by the gridfinder model); `openstreetmap` #1864ab (existing line from OpenStreetMap). The data browser draws no legend for line layers; the colours are listed here and in the README. |
| Predicted lines only | [predicted](./styles/predicted.json) | The lines the gridfinder model predicted (`source` = `gridfinder`) in #e8590c, over the OpenStreetMap lines in light grey, to show where the model adds lines to what OpenStreetMap maps. |

## License and citation

[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), as the Zenodo record states. Cite the paper: Arderne, C., Zorn, C., Nicolas, C. & Koks, E. E. Predictive mapping of the global power system using open data. Sci Data 7, 19 (2020). https://doi.org/10.1038/s41597-019-0347-4, and the data ([DOI 10.5281/zenodo.3628142](https://doi.org/10.5281/zenodo.3628142)). The filled-in credit is `attribution` in [collection.json](collection.json).

## Provenance

Downloaded from Zenodo record 3628142 (gridfinder 1.1.1, published 2020-01-16), md5-checked against the record, by [tools/fetch.py](https://github.com/portolan-mirrors/gridfinder/blob/main/tools/fetch.py); converted by [tools/build_data.py](https://github.com/portolan-mirrors/gridfinder/blob/main/tools/build_data.py). grid.gpkg (layer `grid`) read with DuckDB spatial; every row, `fid`, `source` and geometry kept; `length_km` added with ST_Length_Spheroid; rows Hilbert-sorted with a bbox covering column, GeoParquet 1.1, zstd, checked with `gpio check all`. PMTiles built with tippecanoe 2.82 from the same rows.

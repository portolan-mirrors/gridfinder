# gridfinder low-voltage infrastructure (km per 250 m cell)

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/gridfinder/low-voltage/collection.json) · [Source repository](https://github.com/portolan-mirrors/gridfinder) · [Report a problem](https://github.com/portolan-mirrors/gridfinder/issues) · [Hosting repository](https://source.coop/portolan-mirrors/gridfinder)

Predicted low-voltage (below 1 kV) infrastructure from [gridfinder](https://gridfinder.org) version 1.1.1: kilometres of low-voltage line in each 250 m cell of a World Mollweide grid, as a cloud-optimized GeoTIFF, with a classed Web Mercator picture for maps. Read the [agent guide](AGENTS.md) before you sum it.

## What the data describes

The [Zenodo record](https://zenodo.org/records/3628142) describes the file as: "Raster of predicted low-voltage infrastructure in kilometres per cell." The [paper](https://doi.org/10.1038/s41597-019-0347-4): "A further accompanying dataset is presented representing the density of low voltage (LV) infrastructure, herein defined as below 1 kV."

This mirror holds gridfinder 1.1.1 ([DOI 10.5281/zenodo.3628142](https://doi.org/10.5281/zenodo.3628142)), published on Zenodo on 2020-01-16. The model year is 2019: Table 1 of the paper lists the inputs as OpenStreetMap road and electricity networks of 2019, VIIRS night-time lights of 2017, GHS-POP population and GHS-SMOD urban extents of 2015, World Bank electrification rates of 2016. The data has not been updated since; the [repository](https://github.com/portolan-mirrors/gridfinder#how-this-mirror-stays-current) explains how the mirror would pick up a new version.

## Files

| Asset | File | Roles | Size | What it is |
|---|---|---|---|---|
| `data` | [lv.tif](https://data.source.coop/portolan-mirrors/gridfinder/low-voltage/lv.tif) | data | 308.1 MB | Low-voltage infrastructure, km per cell, COG (World Mollweide, 250 m) |
| `visual` | [lv-visual.tif](https://data.source.coop/portolan-mirrors/gridfinder/low-voltage/lv-visual.tif) | visual, overview | 227.3 MB | Low-voltage classes, paletted Web Mercator COG (picture for maps) |
| `source` | [lv.tif](https://zenodo.org/api/records/3628142/files/lv.tif/content) | source | 251.2 MB | lv.tif on Zenodo (upstream source) |

## Uses and limits of use

- A modelled density, not mapped lines: the paper builds it from "spatial heuristics" because "the small geographic scale and prevalence of buried LV cables push the boundaries of satellite imagery detecting abilities".
- The grid is World Mollweide (equal-area); the data COG keeps it, so reproject your area of interest, not the raster. See the [agent guide](AGENTS.md).

Queries are in the [agent guide](AGENTS.md).

## Classes of the visual COG

| Value | Class | Colour |
|---|---|---|
| 1 | under 0.25 km | #fec44f |
| 2 | 0.25 to 0.5 km | #fe9929 |
| 3 | 0.5 to 1 km | #ec7014 |
| 4 | 1 to 2 km | #cc4c02 |
| 5 | 2 to 4 km | #993404 |
| 6 | 4 to 8 km | #662506 |
| 7 | 8 km and more | #3f1a04 |

The browser draws these from `classification:classes`; `renders` in [collection.json](collection.json) holds the same colours.

## Map styles

| Style | File | What it shows |
|---|---|---|
| Low-voltage km per cell, seven classes (default) | [default](./styles/default.json) | The low-voltage classes (under 0.25 km, 0.25 to 0.5 km, 0.5 to 1 km, 1 to 2 km, 2 to 4 km, 4 to 8 km, 8 km and more of line per 250 m cell), yellow to dark red, from the paletted visual COG; cells with no predicted low-voltage line are transparent. |

## License and citation

[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), as the Zenodo record states. Cite the paper: Arderne, C., Zorn, C., Nicolas, C. & Koks, E. E. Predictive mapping of the global power system using open data. Sci Data 7, 19 (2020). https://doi.org/10.1038/s41597-019-0347-4, and the data ([DOI 10.5281/zenodo.3628142](https://doi.org/10.5281/zenodo.3628142)). The filled-in credit is `attribution` in [collection.json](collection.json).

## Provenance

Downloaded from Zenodo record 3628142 (gridfinder 1.1.1, published 2020-01-16), md5-checked against the record, by [tools/fetch.py](https://github.com/portolan-mirrors/gridfinder/blob/main/tools/fetch.py); converted by [tools/build_data.py](https://github.com/portolan-mirrors/gridfinder/blob/main/tools/build_data.py). lv.tif rewritten as a COG with GDAL (DEFLATE, 512 px blocks, average overviews, statistics); every pixel compared with the source. The visual COG classes the values and warps them to the Web Mercator GoogleMapsCompatible grid (nearest neighbour, mode overviews).

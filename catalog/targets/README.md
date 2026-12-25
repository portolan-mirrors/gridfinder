# gridfinder electrification targets

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/gridfinder/targets/collection.json) · [Source repository](https://github.com/portolan-mirrors/gridfinder) · [Report a problem](https://github.com/portolan-mirrors/gridfinder/issues) · [Hosting repository](https://source.coop/portolan-mirrors/gridfinder)

The electrification targets of [gridfinder](https://gridfinder.org) version 1.1.1: the 15 arc-second cells the model predicts to be connected to the distribution grid, derived from night-time lights, as a cloud-optimized GeoTIFF with a Web Mercator picture for maps. Read the [agent guide](AGENTS.md).

## What the data describes

The [Zenodo record](https://zenodo.org/records/3628142) describes the file as: "Binary raster showing locations predicted to be connected to distribution grid." The [paper](https://doi.org/10.1038/s41597-019-0347-4): "The definition of electrification targets as locations likely to be connected to a medium-voltage network informed the approach described below."

This mirror holds gridfinder 1.1.1 ([DOI 10.5281/zenodo.3628142](https://doi.org/10.5281/zenodo.3628142)), published on Zenodo on 2020-01-16. The model year is 2019: Table 1 of the paper lists the inputs as OpenStreetMap road and electricity networks of 2019, VIIRS night-time lights of 2017, GHS-POP population and GHS-SMOD urban extents of 2015, World Bank electrification rates of 2016. The data has not been updated since; the [repository](https://github.com/portolan-mirrors/gridfinder#how-this-mirror-stays-current) explains how the mirror would pick up a new version.

## Files

| Asset | File | Roles | Size | What it is |
|---|---|---|---|---|
| `data` | [targets.tif](https://data.source.coop/portolan-mirrors/gridfinder/targets/targets.tif) | data | 17.6 MB | Electrification targets, COG (WGS 84, 15 arc-seconds) |
| `visual` | [targets-visual.tif](https://data.source.coop/portolan-mirrors/gridfinder/targets/targets-visual.tif) | visual, overview | 48.7 MB | Electrification targets, paletted Web Mercator COG (picture for maps) |
| `source` | [targets.tif](https://zenodo.org/api/records/3628142/files/targets.tif/content) | source | 29.0 MB | targets.tif on Zenodo (upstream source) |

## Uses and limits of use

- A binary prediction from night-time lights: the paper says that a lower threshold "creates many more false positives".
- Only target cells hold data; every other cell is nodata, so the file does not tell an unlit place from a place outside the model.

Queries are in the [agent guide](AGENTS.md).

## Classes of the visual COG

| Value | Class | Colour |
|---|---|---|
| 1 | Electrification target | #862e9c |

The browser draws these from `classification:classes`; `renders` in [collection.json](collection.json) holds the same colours.

## Map styles

| Style | File | What it shows |
|---|---|---|
| Electrification targets (default) | [default](./styles/default.json) | Electrification target cells in #862e9c from the paletted visual COG; other cells are transparent. |

## License and citation

[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), as the Zenodo record states. Cite the paper: Arderne, C., Zorn, C., Nicolas, C. & Koks, E. E. Predictive mapping of the global power system using open data. Sci Data 7, 19 (2020). https://doi.org/10.1038/s41597-019-0347-4, and the data ([DOI 10.5281/zenodo.3628142](https://doi.org/10.5281/zenodo.3628142)). The filled-in credit is `attribution` in [collection.json](collection.json).

## Provenance

Downloaded from Zenodo record 3628142 (gridfinder 1.1.1, published 2020-01-16), md5-checked against the record, by [tools/fetch.py](https://github.com/portolan-mirrors/gridfinder/blob/main/tools/fetch.py); converted by [tools/build_data.py](https://github.com/portolan-mirrors/gridfinder/blob/main/tools/build_data.py). targets.tif rewritten as a COG with GDAL (DEFLATE, 512 px blocks, nearest overviews, statistics); every pixel compared with the source. The visual COG warps it to the Web Mercator GoogleMapsCompatible grid (nearest neighbour, mode overviews).

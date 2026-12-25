# gridfinder, the predicted global power grid: Portolan mirror

A [Portolan](https://www.portolan-sdi.org/) catalog of [gridfinder](https://gridfinder.org), the predicted global power grid of Arderne, Zorn, Nicolas and Koks ([Scientific Data 7, 19, 2020](https://doi.org/10.1038/s41597-019-0347-4)), from [Zenodo](https://doi.org/10.5281/zenodo.3369106) (the version mirrored is `record` in [tools/upstream.json](tools/upstream.json); 1.1.1 at the first publication). The model year is `gridfinder:model_year` on each collection (2019 for 1.1.1). The three upstream files become:

| Collection | Upstream file | Here |
|---|---|---|
| `grid` | `grid.gpkg`: predicted lines and existing OpenStreetMap lines, told apart by `source` | Hilbert-sorted GeoParquet with `length_km`, plus PMTiles and two styles |
| `low-voltage` | `lv.tif`: predicted km of low-voltage line per 250 m cell, World Mollweide | Lossless COG in the same grid, plus a classed Web Mercator COG for maps |
| `targets` | `targets.tif`: cells predicted to be connected to the distribution grid, WGS 84 | Lossless COG in the same grid, plus a Web Mercator COG for maps |

- Catalog: <https://data.source.coop/portolan-mirrors/gridfinder/catalog.json>
- Hosting page: <https://source.coop/portolan-mirrors/gridfinder>
- Data browser: <https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/gridfinder/catalog.json>
- Request: [portolan-data#138](https://github.com/portolan-sdi/portolan-data/issues/138)
- Contact: nissim@radiant.earth

## Quick start

Line length by source inside Kenya, clipped to the Natural Earth border, with DuckDB:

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

On gridfinder 1.1.1 (km clipped to the border; lines counted when they cross it):

```text
source         lines   km
gridfinder     4779    17243
openstreetmap  1558    5137
```

More recipes (low-voltage km and target cells inside a country, lines in a box) are in the agent guides: [catalog](catalog/AGENTS.md), [grid](catalog/grid/AGENTS.md), [low-voltage](catalog/low-voltage/AGENTS.md), [targets](catalog/targets/AGENTS.md).

## License and citation

gridfinder is published under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) on its Zenodo record. Cite the paper: Arderne, C., Zorn, C., Nicolas, C. & Koks, E. E. Predictive mapping of the global power system using open data. Sci Data 7, 19 (2020), and the data (the version DOI is `sci:doi` on each collection; all versions: [10.5281/zenodo.3369106](https://doi.org/10.5281/zenodo.3369106)). Lines tagged `openstreetmap` are (c) OpenStreetMap contributors. Each collection's `attribution` carries the credit.

The code in this repository is under the license in [LICENSE](LICENSE).

## How this mirror stays current

gridfinder publishes each version as a record under one Zenodo concept record ([10.5281/zenodo.3369106](https://doi.org/10.5281/zenodo.3369106)): 1.0.0 and 1.1.0 on 2019-08-15 and 1.1.1 on 2020-01-16, whose three data files have the same md5 as those of 1.1.0. The [Sync workflow](.github/workflows/sync.yml) runs every Monday with no person or agent involved:

1. **Probe.** `tools/sync.py` makes one request to Zenodo's API for the newest version of the concept record and compares its record id and the md5 of `grid.gpkg`, `lv.tif` and `targets.tif` with [`tools/upstream.json`](tools/upstream.json). When nothing moved, the run stops and uploads nothing. It fails, and opens an issue, when the newest record's licence is not CC BY 4.0 or one of the three files is missing.
2. **Metadata only.** A new record with the same three files (as 1.1.0 to 1.1.1 was) regenerates the catalog with the new record, DOI and links, and publishes only the metadata. The whole version list is read then, so `history` keeps every earlier version.
3. **Changed files stop for review.** New files may be a new model run with another model year, so a changed md5 stops the run and opens an issue; nothing is published. A maintainer reads the new record and paper, appends the run (md5s, model year, input years) to `REVIEWED_MODELS` in [`tools/gridfinder.py`](tools/gridfinder.py), merges that (CI passes, because the old run stays listed), and runs the workflow with `force`.
4. **Rebuild.** On `force`, the reviewed files are downloaded (about 1 GB, serially, md5-checked) and all three collections are rebuilt: guards on the GeoPackage layer, columns, geometry types, ids and `source` values, and on the raster types and values; a pixel-for-pixel comparison of each COG with its source; the PMTiles, visual COGs, thumbnails, styles and metadata. A guard failure stops the run.
5. **Publish.** The data, then the metadata, are uploaded with the portolan-mirrors org OIDC role (no stored secrets), and a separate job commits the new metadata and state to `main`. The record it replaced stays on Zenodo under its own DOI and becomes each collection's `predecessor-version` link.

A manual run takes `force` and `dry_run`. The [Docs check](.github/workflows/docs-check.yml) runs every documented query, Python recipe and claim check against the bucket each Wednesday, runs rashid on the published catalog, compares the bucket with `main`, and opens an issue when any of them fails. Metadata edits merged to `main` publish through [publish.yml](.github/workflows/publish.yml).

## Working on it

See [AGENTS.md](AGENTS.md) for the generators, the rebuild commands and the publish path, and [docs/conformance.md](docs/conformance.md) for the validator gate.

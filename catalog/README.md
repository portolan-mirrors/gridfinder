# gridfinder: predicted global power grid

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/gridfinder/catalog.json) · [Source repository](https://github.com/portolan-mirrors/gridfinder) · [Report a problem](https://github.com/portolan-mirrors/gridfinder/issues) · [Hosting repository](https://source.coop/portolan-mirrors/gridfinder)

A Portolan mirror of [gridfinder](https://gridfinder.org), the predicted global power grid of Arderne, Zorn, Nicolas and Koks ([Scientific Data, 2020](https://doi.org/10.1038/s41597-019-0347-4)), version 1.1.1 ([DOI 10.5281/zenodo.3628142](https://doi.org/10.5281/zenodo.3628142)), published on [Zenodo](https://zenodo.org/records/3628142) on 2020-01-16. The model year is 2019: among the inputs in Table 1 of the paper are OpenStreetMap road and electricity networks of 2019, VIIRS night-time lights of 2017, GHS-POP population and GHS-SMOD urban extents of 2015, World Bank electrification rates of 2016. The paper's abstract: "Using state-of-the-art algorithms in geospatial data analysis, we create a first composite map of the global power system with an open license."

| Collection | Id | Format |
|---|---|---|
| [gridfinder power lines (predicted and OpenStreetMap)](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/gridfinder/grid/collection.json) ([README](grid/README.md)) | `grid` | GeoParquet + PMTiles |
| [gridfinder low-voltage infrastructure (km per 250 m cell)](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/gridfinder/low-voltage/collection.json) ([README](low-voltage/README.md)) | `low-voltage` | COG |
| [gridfinder electrification targets](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/gridfinder/targets/collection.json) ([README](targets/README.md)) | `targets` | COG |

Start with the [agent guide](AGENTS.md).

## License and citation

[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), as the [Zenodo record](https://zenodo.org/records/3628142) states. Cite the paper: Arderne, C., Zorn, C., Nicolas, C. & Koks, E. E. Predictive mapping of the global power system using open data. Sci Data 7, 19 (2020). https://doi.org/10.1038/s41597-019-0347-4, and the data ([DOI 10.5281/zenodo.3628142](https://doi.org/10.5281/zenodo.3628142)).

## How this mirror stays current

A [scheduled workflow](https://github.com/portolan-mirrors/gridfinder/blob/main/.github/workflows/sync.yml) asks Zenodo once a week for the newest version of the gridfinder concept record ([10.5281/zenodo.3369106](https://doi.org/10.5281/zenodo.3369106)). A new version with the same files updates the metadata only; a new version with changed files waits for a maintainer to review its model year, and is then rebuilt and republished. See the [repository README](https://github.com/portolan-mirrors/gridfinder#how-this-mirror-stays-current).

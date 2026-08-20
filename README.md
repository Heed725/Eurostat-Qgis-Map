# Eurostat QGIS Map

A PyQGIS workflow for reproducing a Eurostat-style **Median Age in Europe (2022)** map directly inside QGIS.

The script automates the workflow from downloading official GISCO/Eurostat data through styling and zooming the finished map in the QGIS map canvas. It intentionally stops at **Step 21** and does not create a Print Layout or export PNG/PDF files.

## Credit

Map design and workflow inspiration: **Milos Popovic** — https://milospopovic.net/

This repository adapts the cartographic idea into a PyQGIS workflow. It is not affiliated with or endorsed by Milos Popovic.

Data sources:

- **Eurostat** — regional median-age statistics
- **GISCO / Eurostat** — NUTS 2021 and country boundary geometry

## What the script does

1. Imports the required PyQGIS/Python modules.
2. Defines the map settings and output directory.
3. Defines local output files.
4. Defines GISCO and Eurostat download URLs.
5. Creates a reusable download helper.
6. Downloads NUTS 2021 Level 3 geometry.
7. Downloads country geometry.
8. Downloads Eurostat median-age data for 2021 and 2022.
9. Reads the Eurostat JSON-stat response.
10. Decodes the Eurostat dimension categories.
11. Calculates JSON-stat strides.
12. Extracts NUTS/year/value observations.
13. Loads the GISCO vector layers into QGIS.
14. Sets the project CRS to **EPSG:3035 — ETRS89 / LAEA Europe**.
15. Adds `age_2021`, `age_2022`, and `median_age` fields.
16. Joins Eurostat values to NUTS 3 and uses 2021 as fallback where 2022 is missing.
17. Calculates the median-age range.
18. Styles background countries grey.
19. Styles NUTS 3 using a reversed Viridis palette.
20. Adds white country borders and arranges the map layers.
21. Sets the Europe map extent and refreshes the QGIS canvas.

## Median-age fallback logic

The script follows the same idea as:

```r
if_else(
    is.na(`2022`),
    `2021`,
    `2022`
)
```

Equivalent QGIS expression:

```qgis
coalesce("age_2022", "age_2021")
```

## Requirements

- QGIS 3.x, tested for the QGIS 3.40-era PyQGIS API
- Internet connection while the script downloads GISCO and Eurostat data
- No separate Python packages are required beyond those bundled with QGIS

## Run in QGIS

1. Open **QGIS**.
2. Go to **Plugins > Python Console**.
3. Click **Show Editor**.
4. Open or paste `eurostat_median_age_qgis.py`.
5. Click **Run Script**.

The working files are saved to:

```text
C:\Users\<USERNAME>\Documents\QGIS_Median_Age_2022\
```

## Resulting QGIS layers

```text
Country borders
Median age 2022
Background countries
```

The main NUTS layer contains:

```text
age_2021
age_2022
median_age
```

## Projection

The map uses:

```text
EPSG:3035
ETRS89 / LAEA Europe
```

This closely matches the Lambert Azimuthal Equal Area projection used in the original R workflow.

## Styling

The median-age layer uses six equal-interval classes with a reversed Viridis-style sequence:

```text
Low age                                      High age
Yellow → Green → Teal → Blue → Purple
```

Internal NUTS 3 polygon outlines are removed, while country boundaries are drawn separately in white.

## Scope

This version deliberately ends at **Step 21**. It does not automatically:

- create a QGIS Print Layout;
- add a layout title or legend;
- export PNG/PDF files;
- save a QGIS project file.

Those steps can be added later as a separate workflow.

## Attribution

If you publish a map made from this workflow, a suitable attribution is:

> Data: Eurostat / GISCO. Map design inspired by Milos Popovic.

## Repository

`Heed725/Eurostat-Qgis-Map`

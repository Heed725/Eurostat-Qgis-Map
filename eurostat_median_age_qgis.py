# ============================================================
# EUROPE MEDIAN AGE 2022
# PYQGIS WORKFLOW - STOPS AT STEP 21
#
# Designed for QGIS 3.40+
#
# Map design / workflow inspiration:
#   Milos Popovic - https://milospopovic.net/
#
# Data:
#   Eurostat
#   GISCO / Eurostat
#
# This script:
#   1. Downloads NUTS 3 2021
#   2. Downloads country boundaries
#   3. Downloads Eurostat median-age data
#   4. Parses Eurostat JSON-stat
#   5. Joins values to NUTS 3
#   6. Uses 2022 values with 2021 fallback
#   7. Styles the map with reversed Viridis colours
#   8. Adds country borders/background
#   9. Sets EPSG:3035
#  10. Zooms to Europe
#
# The workflow deliberately stops after STEP 21.
# No Print Layout, PNG, PDF, or QGZ export is created.
# ============================================================


# ============================================================
# 1. IMPORTS
# ============================================================

import os
import json
import time
import math
import urllib.request
import urllib.parse

from qgis.core import (
    QgsProject,
    QgsVectorLayer,
    QgsField,
    QgsFillSymbol,
    QgsSingleSymbolRenderer,
    QgsGraduatedSymbolRenderer,
    QgsRendererRange,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsRectangle
)

from qgis.PyQt.QtCore import QVariant


# ============================================================
# 2. USER SETTINGS
# ============================================================

YEAR_MAIN = 2022
YEAR_FALLBACK = 2021
N_CLASSES = 6

# Same geographic framing used by the original R workflow.
XMIN = -10.66
YMIN = 34.50
XMAX = 45.00
YMAX = 71.00

OUTPUT_DIR = os.path.join(
    os.path.expanduser("~"),
    "Documents",
    "QGIS_Median_Age_2022"
)

os.makedirs(
    OUTPUT_DIR,
    exist_ok=True
)

print("=" * 70)
print("EUROPE MEDIAN AGE MAP")
print("=" * 70)
print(f"\nWorking folder:\n{OUTPUT_DIR}")


# ============================================================
# 3. OUTPUT FILES
# ============================================================

NUTS_FILE = os.path.join(
    OUTPUT_DIR,
    "NUTS3_2021_3035.geojson"
)

COUNTRIES_FILE = os.path.join(
    OUTPUT_DIR,
    "Countries_2020_3035.geojson"
)

EUROSTAT_FILE = os.path.join(
    OUTPUT_DIR,
    "Eurostat_Median_Age_2021_2022.json"
)


# ============================================================
# 4. DOWNLOAD URLS
# ============================================================

GISCO_BASE = (
    "https://"
    "gisco-services.ec.europa.eu/"
    "distribution/v2/"
)

NUTS_URL = (
    GISCO_BASE
    + "nuts/geojson/"
    + "NUTS_RG_03M_2021_3035_LEVL_3.geojson"
)

COUNTRIES_URL = (
    GISCO_BASE
    + "countries/geojson/"
    + "CNTR_RG_03M_2020_3035.geojson"
)

EUROSTAT_BASE = (
    "https://"
    "ec.europa.eu/"
    "eurostat/api/dissemination/"
    "statistics/1.0/data/"
)

DATASET = "demo_r_pjanind3"


# ============================================================
# 5. DOWNLOAD FUNCTION
# ============================================================

def download_file(url, destination, force=False):
    """Download a file with three retry attempts."""

    if (
        os.path.exists(destination)
        and not force
        and os.path.getsize(destination) > 1000
    ):
        print(
            f"Already available: "
            f"{os.path.basename(destination)}"
        )
        return destination

    print(f"\nDownloading:\n{url}")

    last_error = None

    for attempt in range(1, 4):
        try:
            request = urllib.request.Request(
                url,
                headers={
                    "User-Agent":
                    "Mozilla/5.0 QGIS PyQGIS"
                }
            )

            with urllib.request.urlopen(
                request,
                timeout=180
            ) as response:
                data = response.read()

            with open(destination, "wb") as f:
                f.write(data)

            print(
                f"Downloaded: "
                f"{os.path.basename(destination)}"
            )

            return destination

        except Exception as error:
            last_error = error

            print(
                f"Attempt {attempt}/3 failed:"
            )
            print(error)

            if attempt < 3:
                time.sleep(3)

    raise Exception(
        f"Download failed:\n"
        f"{url}\n\n"
        f"{last_error}"
    )


# ============================================================
# 6. DOWNLOAD NUTS 3
# ============================================================

print("\nSTEP 6: Downloading NUTS 3")

download_file(
    NUTS_URL,
    NUTS_FILE
)


# ============================================================
# 7. DOWNLOAD COUNTRIES
# ============================================================

print("\nSTEP 7: Downloading countries")

download_file(
    COUNTRIES_URL,
    COUNTRIES_FILE
)


# ============================================================
# 8. DOWNLOAD EUROSTAT
# ============================================================

print("\nSTEP 8: Downloading Eurostat data")

params = [
    ("format", "JSON"),
    ("lang", "en"),
    ("freq", "A"),
    ("indic_de", "MEDAGEPOP"),
    ("unit", "YR"),
    ("time", str(YEAR_FALLBACK)),
    ("time", str(YEAR_MAIN)),
    ("geoLevel", "nuts3")
]

query = urllib.parse.urlencode(params)

EUROSTAT_URL = (
    EUROSTAT_BASE
    + DATASET
    + "?"
    + query
)

download_file(
    EUROSTAT_URL,
    EUROSTAT_FILE,
    force=True
)


# ============================================================
# 9. READ EUROSTAT JSON
# ============================================================

print("\nSTEP 9: Reading Eurostat JSON")

with open(
    EUROSTAT_FILE,
    "r",
    encoding="utf-8"
) as f:
    eurostat_json = json.load(f)


# ============================================================
# 10. GET ORDERED DIMENSION CATEGORIES
# ============================================================

def ordered_categories(data, dimension_name):
    """Return dimension category codes in JSON-stat position order."""

    category = (
        data["dimension"]
        [dimension_name]
        ["category"]
    )

    index = category.get(
        "index",
        {}
    )

    if isinstance(index, dict):
        ordered = [None] * len(index)

        for code, position in index.items():
            ordered[int(position)] = code

        return ordered

    if isinstance(index, list):
        return index

    raise Exception(
        f"Cannot interpret dimension: "
        f"{dimension_name}"
    )


dimension_ids = eurostat_json["id"]
dimension_sizes = eurostat_json["size"]

dimension_codes = {}

for dim in dimension_ids:
    dimension_codes[dim] = ordered_categories(
        eurostat_json,
        dim
    )

print(
    "Eurostat dimensions:",
    dimension_ids
)

if "geo" not in dimension_ids:
    raise Exception(
        "Eurostat response does not contain "
        "the GEO dimension."
    )

if "time" not in dimension_ids:
    raise Exception(
        "Eurostat response does not contain "
        "the TIME dimension."
    )


# ============================================================
# 11. CALCULATE JSON-STAT STRIDES
# ============================================================

strides = []
running = 1

for size in reversed(dimension_sizes):
    strides.insert(0, running)
    running *= size


# ============================================================
# 12. EXTRACT EUROSTAT VALUES
# ============================================================

print("\nSTEP 12: Extracting median age values")

median_data = {}

values_object = eurostat_json.get(
    "value",
    {}
)

if isinstance(values_object, list):
    observations = [
        (i, value)
        for i, value in enumerate(values_object)
        if value is not None
    ]

elif isinstance(values_object, dict):
    observations = [
        (int(i), value)
        for i, value in values_object.items()
        if value is not None
    ]

else:
    raise Exception(
        "Unknown Eurostat value format"
    )


for flat_index, value in observations:
    coordinates = {}

    for dim_index, dim_name in enumerate(
        dimension_ids
    ):
        size = dimension_sizes[dim_index]
        stride = strides[dim_index]

        position = (
            flat_index // stride
        ) % size

        coordinates[dim_name] = (
            dimension_codes[dim_name][position]
        )

    geo_code = coordinates.get("geo")
    year_code = coordinates.get("time")

    if geo_code is None or year_code is None:
        continue

    try:
        value = float(value)
    except Exception:
        continue

    median_data.setdefault(
        geo_code,
        {}
    )

    median_data[geo_code][str(year_code)] = value


print(
    f"Eurostat regional codes: "
    f"{len(median_data)}"
)


# ============================================================
# 13. LOAD GISCO LAYERS
# ============================================================

print("\nSTEP 13: Loading GISCO layers")

project = QgsProject.instance()

# Remove previous copies if the script is rerun.
for layer in list(
    project.mapLayers().values()
):
    if layer.name() in [
        "Median age 2022",
        "Background countries",
        "Country borders"
    ]:
        project.removeMapLayer(
            layer.id()
        )


nuts_layer = QgsVectorLayer(
    NUTS_FILE,
    "Median age 2022",
    "ogr"
)

countries_base = QgsVectorLayer(
    COUNTRIES_FILE,
    "Background countries",
    "ogr"
)

country_outline = QgsVectorLayer(
    COUNTRIES_FILE,
    "Country borders",
    "ogr"
)


if not nuts_layer.isValid():
    raise Exception(
        "NUTS layer failed to load"
    )

if not countries_base.isValid():
    raise Exception(
        "Country layer failed to load"
    )

if not country_outline.isValid():
    raise Exception(
        "Country outline layer failed to load"
    )


# ============================================================
# 14. SET PROJECT CRS
# ============================================================

print("\nSTEP 14: Setting EPSG:3035")

crs3035 = QgsCoordinateReferenceSystem(
    "EPSG:3035"
)

project.setCrs(
    crs3035
)


# ============================================================
# 15. ADD MEDIAN AGE FIELDS
# ============================================================

print("\nSTEP 15: Adding fields")

provider = nuts_layer.dataProvider()

fields_needed = [
    "age_2021",
    "age_2022",
    "median_age"
]

for field_name in fields_needed:
    if (
        nuts_layer.fields()
        .indexFromName(field_name)
        == -1
    ):
        provider.addAttributes(
            [
                QgsField(
                    field_name,
                    QVariant.Double
                )
            ]
        )

nuts_layer.updateFields()

idx_2021 = (
    nuts_layer.fields()
    .indexFromName("age_2021")
)

idx_2022 = (
    nuts_layer.fields()
    .indexFromName("age_2022")
)

idx_median = (
    nuts_layer.fields()
    .indexFromName("median_age")
)


# ============================================================
# 16. JOIN EUROSTAT VALUES TO NUTS
# ============================================================

print("\nSTEP 16: Joining Eurostat to NUTS")

if (
    nuts_layer.fields()
    .indexFromName("NUTS_ID")
    == -1
):
    raise Exception(
        "NUTS_ID field not found"
    )


nuts_layer.startEditing()

count_2022 = 0
count_fallback = 0
count_missing = 0

for feature in nuts_layer.getFeatures():
    nuts_id = str(
        feature["NUTS_ID"]
    )

    values = median_data.get(
        nuts_id,
        {}
    )

    value_2021 = values.get(
        str(YEAR_FALLBACK)
    )

    value_2022 = values.get(
        str(YEAR_MAIN)
    )

    # Same logic as the original R workflow:
    #
    # if_else(
    #     is.na(`2022`),
    #     `2021`,
    #     `2022`
    # )
    #
    # QGIS expression equivalent:
    # coalesce("age_2022", "age_2021")

    if value_2022 is not None:
        final_value = value_2022
        count_2022 += 1

    elif value_2021 is not None:
        final_value = value_2021
        count_fallback += 1

    else:
        final_value = None
        count_missing += 1

    if value_2021 is not None:
        nuts_layer.changeAttributeValue(
            feature.id(),
            idx_2021,
            value_2021
        )

    if value_2022 is not None:
        nuts_layer.changeAttributeValue(
            feature.id(),
            idx_2022,
            value_2022
        )

    if final_value is not None:
        nuts_layer.changeAttributeValue(
            feature.id(),
            idx_median,
            final_value
        )


if not nuts_layer.commitChanges():
    raise Exception(
        "Failed to write Eurostat values"
    )


print(
    f"2022 values: {count_2022}"
)

print(
    f"2021 fallbacks: {count_fallback}"
)

print(
    f"Missing: {count_missing}"
)


# ============================================================
# 17. CALCULATE MIN/MAX
# ============================================================

print(
    "\nSTEP 17: Calculating classification range"
)

valid_values = []

for feature in nuts_layer.getFeatures():
    value = feature["median_age"]

    try:
        value = float(value)

        if math.isfinite(value):
            valid_values.append(value)

    except Exception:
        pass


if not valid_values:
    raise Exception(
        "No valid median-age values found"
    )


minimum = min(valid_values)
maximum = max(valid_values)

print(
    f"Minimum: {minimum:.2f}"
)

print(
    f"Maximum: {maximum:.2f}"
)


# ============================================================
# 18. STYLE BACKGROUND COUNTRIES
# ============================================================

print(
    "\nSTEP 18: Styling background countries"
)

background_symbol = (
    QgsFillSymbol.createSimple(
        {
            "color": "#CCCCCC",
            "outline_color": "#FFFFFF",
            "outline_width": "0.15"
        }
    )
)

countries_base.setRenderer(
    QgsSingleSymbolRenderer(
        background_symbol
    )
)


# ============================================================
# 19. STYLE MEDIAN AGE NUTS LAYER
# ============================================================

print(
    "\nSTEP 19: Styling NUTS median age"
)

# Reversed Viridis-style sequence:
# Low age = yellow
# High age = purple
viridis_reversed = [
    "#FDE725",
    "#7AD151",
    "#22A884",
    "#2A788E",
    "#414487",
    "#440154"
]

interval = (
    maximum - minimum
) / N_CLASSES

ranges = []

for i in range(N_CLASSES):
    lower = (
        minimum
        + i * interval
    )

    if i == N_CLASSES - 1:
        upper = maximum
    else:
        upper = (
            minimum
            + (i + 1) * interval
        )

    symbol = (
        QgsFillSymbol.createSimple(
            {
                "color": viridis_reversed[i],
                "outline_style": "no"
            }
        )
    )

    label = (
        f"{lower:.1f} - "
        f"{upper:.1f}"
    )

    ranges.append(
        QgsRendererRange(
            lower,
            upper,
            symbol,
            label
        )
    )


renderer = QgsGraduatedSymbolRenderer(
    "median_age",
    ranges
)

nuts_layer.setRenderer(
    renderer
)

nuts_layer.triggerRepaint()


# ============================================================
# 20. STYLE COUNTRY BORDERS + ADD LAYERS
# ============================================================

print(
    "\nSTEP 20: Adding country borders"
)

outline_symbol = (
    QgsFillSymbol.createSimple(
        {
            "color": "0,0,0,0",
            "outline_color": "#FFFFFF",
            "outline_width": "0.20"
        }
    )
)

country_outline.setRenderer(
    QgsSingleSymbolRenderer(
        outline_symbol
    )
)

# Last added appears at the top of the Layers panel/render stack.
project.addMapLayer(
    countries_base
)

project.addMapLayer(
    nuts_layer
)

project.addMapLayer(
    country_outline
)


# ============================================================
# 21. SET EUROPE MAP EXTENT
# ============================================================

print(
    "\nSTEP 21: Setting map extent"
)

crs4326 = QgsCoordinateReferenceSystem(
    "EPSG:4326"
)

transform = QgsCoordinateTransform(
    crs4326,
    crs3035,
    project
)

geographic_extent = QgsRectangle(
    XMIN,
    YMIN,
    XMAX,
    YMAX
)

map_extent = transform.transformBoundingBox(
    geographic_extent
)

iface.mapCanvas().setExtent(
    map_extent
)

iface.mapCanvas().refresh()


# ============================================================
# STOP AFTER STEP 21
# ============================================================

print("\n" + "=" * 70)
print("FINISHED AT STEP 21")
print("=" * 70)

print(
    f"""
The map is now loaded and styled in QGIS.

Layers:

1. Country borders
2. Median age 2022
3. Background countries

Median-age fields:

age_2021
age_2022
median_age

Fallback logic:

2022
  -> if missing ->
2021

Projection:

EPSG:3035
ETRS89 / LAEA Europe

Working data folder:

{OUTPUT_DIR}

No Print Layout was created.
No PNG was exported.
No PDF was exported.
No QGIS project was automatically saved.

Map design inspired by Milos Popovic:
https://milospopovic.net/
"""
)

# ============================================================
# EUROSTAT GDP PER CAPITA ADJUSTED BY PPS - NUTS 2
# PYQGIS WORKFLOW - STOPS AT STEP 21
#
# Designed for QGIS 3.40+
#
# Original R map / cartographic workflow:
#   Milos Popovic
#   "How I make Eurostat maps with R"
#   2023/03/19
#   https://milospopovic.net/
#
# PyQGIS adaptation:
#   Recreates the data preparation and map-canvas styling in QGIS.
#
# Data:
#   Eurostat dataset: nama_10r_2gdp
#   GISCO NUTS 2021 / Countries 2020
#
# Logic:
#   - NUTS level 2
#   - unit = PPS_EU27_2020_HAB
#   - use 2021
#   - if 2021 is missing, use 2020
#   - divide values by 1000
#   - 6 Jenks / natural-break classes
#   - No data = grey
#   - EPSG:3035 ETRS89 / LAEA Europe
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
    QgsCategorizedSymbolRenderer,
    QgsRendererCategory,
    QgsCoordinateReferenceSystem,
    QgsCoordinateTransform,
    QgsRectangle
)

from qgis.PyQt.QtCore import QVariant


# ============================================================
# 2. USER SETTINGS
# ============================================================

YEAR_MAIN = 2021
YEAR_FALLBACK = 2020

N_CLASSES = 6

# Same geographic bounding box as Milos Popovic's R workflow
XMIN = -10.6600
XMAX = 36.5500
YMIN = 34.5000
YMAX = 71.0500

# Eurostat
DATASET = "nama_10r_2gdp"
UNIT_CODE = "PPS_EU27_2020_HAB"

# Countries explicitly shown as non-EU background in the R script
NON_EU_LIST = [
    "BA",
    "BY",
    "GE",
    "MD",
    "RU",
    "UA"
]

# Working directory
OUTPUT_DIR = os.path.join(
    os.path.expanduser("~"),
    "Documents",
    "QGIS_Eurostat_GDP_PPS_2021"
)

os.makedirs(
    OUTPUT_DIR,
    exist_ok=True
)

print("=" * 72)
print("EUROSTAT GDP PER CAPITA ADJUSTED BY PPS - NUTS 2")
print("=" * 72)

print(
    f"\nWorking folder:\n{OUTPUT_DIR}"
)


# ============================================================
# 3. OUTPUT FILES
# ============================================================

NUTS_FILE = os.path.join(
    OUTPUT_DIR,
    "NUTS2_2021_3035.geojson"
)

COUNTRIES_FILE = os.path.join(
    OUTPUT_DIR,
    "Countries_2020_3035.geojson"
)

EUROSTAT_FILE = os.path.join(
    OUTPUT_DIR,
    "Eurostat_GDP_PPS_2020_2021.json"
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
    + "NUTS_RG_03M_2021_3035_LEVL_2.geojson"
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


# ============================================================
# 5. DOWNLOAD FUNCTION
# ============================================================

def download_file(
    url,
    destination,
    force=False
):
    """Download a file with simple retries."""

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

    print(
        f"\nDownloading:\n{url}"
    )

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

            with open(
                destination,
                "wb"
            ) as f:
                f.write(data)

            print(
                f"Downloaded: "
                f"{os.path.basename(destination)} "
                f"({len(data) / 1024 / 1024:.2f} MB)"
            )

            return destination

        except Exception as e:
            last_error = e

            print(
                f"Attempt {attempt}/3 failed:"
            )
            print(e)

            if attempt < 3:
                time.sleep(3)

    raise Exception(
        f"Download failed:\n"
        f"{url}\n\n"
        f"{last_error}"
    )


# ============================================================
# 6. DOWNLOAD NUTS 2
# ============================================================

print("\nSTEP 6: Downloading NUTS 2 (2021)")

download_file(
    NUTS_URL,
    NUTS_FILE
)


# ============================================================
# 7. DOWNLOAD COUNTRY POLYGONS
# ============================================================

print("\nSTEP 7: Downloading countries (2020)")

download_file(
    COUNTRIES_URL,
    COUNTRIES_FILE
)


# ============================================================
# 8. DOWNLOAD EUROSTAT GDP DATA
# ============================================================

print("\nSTEP 8: Downloading Eurostat GDP data")

params = [
    ("format", "JSON"),
    ("lang", "en"),
    ("freq", "A"),
    ("unit", UNIT_CODE),
    ("time", str(YEAR_FALLBACK)),
    ("time", str(YEAR_MAIN))
]

query = urllib.parse.urlencode(
    params
)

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
# 9. READ EUROSTAT JSON-STAT
# ============================================================

print("\nSTEP 9: Reading Eurostat JSON-stat")

with open(
    EUROSTAT_FILE,
    "r",
    encoding="utf-8"
) as f:
    eurostat_json = json.load(f)

# A useful error if Eurostat returned an error object
if "error" in eurostat_json:
    raise Exception(
        "Eurostat API returned an error:\n"
        + json.dumps(
            eurostat_json["error"],
            indent=2
        )
    )


# ============================================================
# 10. DECODE EUROSTAT DIMENSIONS
# ============================================================

print("\nSTEP 10: Decoding Eurostat dimensions")


def ordered_categories(
    data,
    dimension_name
):
    """Return category codes in JSON-stat positional order."""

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
        ordered = [
            None
        ] * len(index)

        for code, position in index.items():
            ordered[
                int(position)
            ] = code

        return ordered

    if isinstance(index, list):
        return index

    raise Exception(
        f"Cannot interpret dimension: "
        f"{dimension_name}"
    )


dimension_ids = eurostat_json[
    "id"
]

dimension_sizes = eurostat_json[
    "size"
]

dimension_codes = {}

for dim in dimension_ids:
    dimension_codes[dim] = (
        ordered_categories(
            eurostat_json,
            dim
        )
    )

print(
    "Eurostat dimensions:",
    dimension_ids
)

if "geo" not in dimension_ids:
    raise Exception(
        "The Eurostat response has no GEO dimension."
    )

if "time" not in dimension_ids:
    raise Exception(
        "The Eurostat response has no TIME dimension."
    )


# ============================================================
# 11. CALCULATE JSON-STAT STRIDES
# ============================================================

print("\nSTEP 11: Calculating JSON-stat strides")

strides = []
running = 1

for size in reversed(
    dimension_sizes
):
    strides.insert(
        0,
        running
    )
    running *= size


# ============================================================
# 12. EXTRACT 2020 / 2021 GDP VALUES
# ============================================================

print("\nSTEP 12: Extracting GDP observations")

gdp_data = {}

values_object = eurostat_json.get(
    "value",
    {}
)

if isinstance(
    values_object,
    list
):
    observations = [
        (i, value)
        for i, value
        in enumerate(values_object)
        if value is not None
    ]

elif isinstance(
    values_object,
    dict
):
    observations = [
        (int(i), value)
        for i, value
        in values_object.items()
        if value is not None
    ]

else:
    raise Exception(
        "Unknown Eurostat value format."
    )


for flat_index, value in observations:
    coordinates = {}

    for dim_index, dim_name in enumerate(
        dimension_ids
    ):
        size = dimension_sizes[
            dim_index
        ]

        stride = strides[
            dim_index
        ]

        position = (
            flat_index // stride
        ) % size

        coordinates[
            dim_name
        ] = dimension_codes[
            dim_name
        ][position]

    geo_code = coordinates.get(
        "geo"
    )

    year_code = coordinates.get(
        "time"
    )

    if (
        geo_code is None
        or year_code is None
    ):
        continue

    try:
        numeric_value = float(
            value
        )
    except Exception:
        continue

    gdp_data.setdefault(
        str(geo_code),
        {}
    )

    gdp_data[
        str(geo_code)
    ][
        str(year_code)
    ] = numeric_value


print(
    f"Geographic codes returned: "
    f"{len(gdp_data)}"
)


# ============================================================
# 13. LOAD GISCO LAYERS
# ============================================================

print("\nSTEP 13: Loading GISCO layers")

project = QgsProject.instance()

layer_names_to_remove = [
    "GDP per capita PPS 2021",
    "EU / NUTS country borders",
    "Non-EU countries",
    "Serbia"
]

for layer in list(
    project.mapLayers().values()
):
    if layer.name() in layer_names_to_remove:
        project.removeMapLayer(
            layer.id()
        )


nuts_layer = QgsVectorLayer(
    NUTS_FILE,
    "GDP per capita PPS 2021",
    "ogr"
)

eu_outline = QgsVectorLayer(
    COUNTRIES_FILE,
    "EU / NUTS country borders",
    "ogr"
)

non_eu_layer = QgsVectorLayer(
    COUNTRIES_FILE,
    "Non-EU countries",
    "ogr"
)

serbia_layer = QgsVectorLayer(
    COUNTRIES_FILE,
    "Serbia",
    "ogr"
)


for lyr, label in [
    (nuts_layer, "NUTS 2"),
    (eu_outline, "country outline"),
    (non_eu_layer, "non-EU countries"),
    (serbia_layer, "Serbia")
]:
    if not lyr.isValid():
        raise Exception(
            f"{label} layer failed to load."
        )


# ============================================================
# 14. SET EPSG:3035
# ============================================================

print("\nSTEP 14: Setting project CRS to EPSG:3035")

crs3035 = QgsCoordinateReferenceSystem(
    "EPSG:3035"
)

project.setCrs(
    crs3035
)


# ============================================================
# 15. ADD GDP FIELDS
# ============================================================

print("\nSTEP 15: Adding GDP fields")

provider = nuts_layer.dataProvider()

fields_needed = [
    "gdp_2020",
    "gdp_2021",
    "gdp_pps",
    "gdp_k",
    "gdp_cat"
]

for field_name in fields_needed:
    if (
        nuts_layer.fields()
        .indexFromName(field_name)
        != -1
    ):
        continue

    if field_name == "gdp_cat":
        provider.addAttributes(
            [
                QgsField(
                    field_name,
                    QVariant.String,
                    len=40
                )
            ]
        )
    else:
        provider.addAttributes(
            [
                QgsField(
                    field_name,
                    QVariant.Double
                )
            ]
        )

nuts_layer.updateFields()

idx_2020 = (
    nuts_layer.fields()
    .indexFromName("gdp_2020")
)

idx_2021 = (
    nuts_layer.fields()
    .indexFromName("gdp_2021")
)

idx_pps = (
    nuts_layer.fields()
    .indexFromName("gdp_pps")
)

idx_k = (
    nuts_layer.fields()
    .indexFromName("gdp_k")
)

idx_cat = (
    nuts_layer.fields()
    .indexFromName("gdp_cat")
)


# ============================================================
# 16. JOIN EUROSTAT TO NUTS 2
# ============================================================

print("\nSTEP 16: Joining Eurostat values to NUTS 2")

if (
    nuts_layer.fields()
    .indexFromName("NUTS_ID")
    == -1
):
    raise Exception(
        "NUTS_ID field not found."
    )

nuts_layer.startEditing()

count_2021 = 0
count_fallback = 0
count_missing = 0

for feature in nuts_layer.getFeatures():
    nuts_id = str(
        feature["NUTS_ID"]
    )

    values = gdp_data.get(
        nuts_id,
        {}
    )

    value_2020 = values.get(
        str(YEAR_FALLBACK)
    )

    value_2021 = values.get(
        str(YEAR_MAIN)
    )

    # Same logic as the R script:
    #
    # if_else(
    #     is.na(`2021`),
    #     `2020`,
    #     `2021`
    # )

    if value_2021 is not None:
        final_value = value_2021
        count_2021 += 1

    elif value_2020 is not None:
        final_value = value_2020
        count_fallback += 1

    else:
        final_value = None
        count_missing += 1

    if value_2020 is not None:
        nuts_layer.changeAttributeValue(
            feature.id(),
            idx_2020,
            value_2020
        )

    if value_2021 is not None:
        nuts_layer.changeAttributeValue(
            feature.id(),
            idx_2021,
            value_2021
        )

    if final_value is not None:
        nuts_layer.changeAttributeValue(
            feature.id(),
            idx_pps,
            final_value
        )

        # R:
        # df$values <- df$values / 1000
        nuts_layer.changeAttributeValue(
            feature.id(),
            idx_k,
            final_value / 1000.0
        )

if not nuts_layer.commitChanges():
    raise Exception(
        "Could not write Eurostat values "
        "to the NUTS layer."
    )

print(
    f"2021 values: {count_2021}"
)

print(
    f"2020 fallback values: "
    f"{count_fallback}"
)

print(
    f"No data: {count_missing}"
)


# ============================================================
# 17. CALCULATE JENKS NATURAL BREAKS
# ============================================================

print("\nSTEP 17: Calculating Jenks natural breaks")


def jenks_breaks(
    values,
    n_classes
):
    """
    Pure-Python Jenks natural-break calculation.
    Returns n_classes + 1 break values.
    """

    data = sorted(
        float(v)
        for v in values
        if v is not None
        and math.isfinite(float(v))
    )

    if not data:
        raise ValueError(
            "No numeric values supplied to Jenks."
        )

    unique_count = len(
        set(data)
    )

    n_classes = max(
        1,
        min(
            int(n_classes),
            unique_count
        )
    )

    n_data = len(data)

    lower = [
        [0] * (n_classes + 1)
        for _ in range(n_data + 1)
    ]

    variance = [
        [float("inf")] * (n_classes + 1)
        for _ in range(n_data + 1)
    ]

    for i in range(
        1,
        n_classes + 1
    ):
        lower[0][i] = 1
        variance[0][i] = 0.0

    for length in range(
        1,
        n_data + 1
    ):
        sum_x = 0.0
        sum_x2 = 0.0
        weight = 0.0
        current_variance = 0.0

        for m in range(
            1,
            length + 1
        ):
            lower_class_limit = (
                length - m + 1
            )

            value = data[
                lower_class_limit - 1
            ]

            weight += 1.0
            sum_x += value
            sum_x2 += value * value

            current_variance = (
                sum_x2
                - (
                    sum_x * sum_x
                    / weight
                )
            )

            previous_index = (
                lower_class_limit - 1
            )

            if previous_index != 0:
                for class_index in range(
                    2,
                    n_classes + 1
                ):
                    candidate = (
                        current_variance
                        + variance[
                            previous_index
                        ][
                            class_index - 1
                        ]
                    )

                    if (
                        variance[
                            length
                        ][
                            class_index
                        ]
                        >= candidate
                    ):
                        lower[
                            length
                        ][
                            class_index
                        ] = lower_class_limit

                        variance[
                            length
                        ][
                            class_index
                        ] = candidate

        lower[length][1] = 1
        variance[length][1] = (
            current_variance
        )

    breaks = [
        0.0
    ] * (n_classes + 1)

    breaks[
        n_classes
    ] = data[-1]

    breaks[0] = data[0]

    k = n_data
    class_index = n_classes

    while class_index >= 2:
        boundary_index = int(
            lower[
                k
            ][
                class_index
            ]
        ) - 2

        boundary_index = max(
            0,
            boundary_index
        )

        breaks[
            class_index - 1
        ] = data[
            boundary_index
        ]

        k = int(
            lower[
                k
            ][
                class_index
            ]
        ) - 1

        class_index -= 1

    # Ensure monotonic unique boundaries.
    cleaned = [
        breaks[0]
    ]

    for value in breaks[1:]:
        if value > cleaned[-1]:
            cleaned.append(value)

    if cleaned[-1] != data[-1]:
        cleaned.append(
            data[-1]
        )

    return cleaned


valid_gdp_k = []

for feature in nuts_layer.getFeatures():
    value = feature[
        "gdp_k"
    ]

    try:
        number = float(
            value
        )

        if math.isfinite(
            number
        ):
            valid_gdp_k.append(
                number
            )

    except Exception:
        pass


if not valid_gdp_k:
    raise Exception(
        "No valid GDP values were joined."
    )


breaks = jenks_breaks(
    valid_gdp_k,
    N_CLASSES
)

actual_classes = (
    len(breaks) - 1
)

print(
    "Jenks breaks:",
    [
        round(v, 3)
        for v in breaks
    ]
)


# ============================================================
# 18. CREATE CATEGORIES INCLUDING "NO DATA"
# ============================================================

print("\nSTEP 18: Creating GDP categories")

labels = []

for i in range(
    actual_classes
):
    lower = breaks[i]
    upper = breaks[i + 1]

    label = (
        f"{round(lower):.0f}-"
        f"{round(upper):.0f}"
    )

    labels.append(
        label
    )


def category_for_value(
    value
):
    if value is None:
        return "No data"

    try:
        value = float(
            value
        )
    except Exception:
        return "No data"

    if not math.isfinite(
        value
    ):
        return "No data"

    for i in range(
        actual_classes
    ):
        lower = breaks[i]
        upper = breaks[i + 1]

        if i == 0:
            inside = (
                value >= lower
                and value <= upper
            )
        else:
            # Matches R cut(..., right = TRUE):
            # (lower, upper]
            inside = (
                value > lower
                and value <= upper
            )

        if inside:
            return labels[i]

    # Numerical edge fallback
    return labels[-1]


nuts_layer.startEditing()

for feature in nuts_layer.getFeatures():
    category = category_for_value(
        feature["gdp_k"]
    )

    nuts_layer.changeAttributeValue(
        feature.id(),
        idx_cat,
        category
    )

if not nuts_layer.commitChanges():
    raise Exception(
        "Could not write GDP categories."
    )


# ============================================================
# 19. STYLE GDP CATEGORIES
# ============================================================

print("\nSTEP 19: Styling GDP categories")

# Milos Popovic's palette:
#
# 6 data classes + grey No data
MAP_COLORS = [
    "#fff3b0",
    "#a7d08f",
    "#6ea57f",
    "#587573",
    "#4f4365",
    "#440154"
]

NO_DATA_COLOR = "#cacaca"

renderer_categories = []

for i, label in enumerate(
    labels
):
    # If Jenks ever returns fewer than 6 usable
    # classes, keep the palette in the same order.
    color = MAP_COLORS[
        min(
            i,
            len(MAP_COLORS) - 1
        )
    ]

    symbol = (
        QgsFillSymbol.createSimple(
            {
                "color": color,
                "outline_style": "no"
            }
        )
    )

    renderer_categories.append(
        QgsRendererCategory(
            label,
            symbol,
            label
        )
    )


no_data_symbol = (
    QgsFillSymbol.createSimple(
        {
            "color":
            NO_DATA_COLOR,

            "outline_style":
            "no"
        }
    )
)

renderer_categories.append(
    QgsRendererCategory(
        "No data",
        no_data_symbol,
        "No data"
    )
)


gdp_renderer = (
    QgsCategorizedSymbolRenderer(
        "gdp_cat",
        renderer_categories
    )
)

nuts_layer.setRenderer(
    gdp_renderer
)

nuts_layer.triggerRepaint()


# ============================================================
# 20. STYLE COUNTRY LAYERS + ADD TO PROJECT
# ============================================================

print("\nSTEP 20: Styling country layers")


def quoted_list(
    values
):
    return ",".join(
        "'{}'".format(
            str(v).replace(
                "'",
                "''"
            )
        )
        for v in sorted(
            set(values)
        )
    )


# Reproduce:
# eu_list <- unique(nuts2$CNTR_CODE)

eu_codes = sorted(
    {
        str(
            feature["CNTR_CODE"]
        )
        for feature in nuts_layer.getFeatures()
        if feature["CNTR_CODE"] not in (
            None,
            ""
        )
    }
)

if not eu_codes:
    raise Exception(
        "No CNTR_CODE values found "
        "in NUTS 2."
    )


# Country outlines corresponding to countries
# represented in NUTS 2
eu_outline.setSubsetString(
    f'"CNTR_ID" IN '
    f'({quoted_list(eu_codes)})'
)

# R non_eu_list
non_eu_layer.setSubsetString(
    f'"CNTR_ID" IN '
    f'({quoted_list(NON_EU_LIST)})'
)

# Serbia is explicitly shown grey in the R map
serbia_layer.setSubsetString(
    "\"CNTR_ID\" = 'RS'"
)


# Grey20 is approximately #333333
outline_color = "#333333"


# EU / NUTS participating country boundaries:
# transparent fill + grey20 outline
eu_outline_symbol = (
    QgsFillSymbol.createSimple(
        {
            "color":
            "0,0,0,0",

            "outline_color":
            outline_color,

            "outline_width":
            "0.125"
        }
    )
)

eu_outline.setRenderer(
    QgsSingleSymbolRenderer(
        eu_outline_symbol
    )
)


# Selected non-EU countries:
# grey fill + grey20 outline
non_eu_symbol = (
    QgsFillSymbol.createSimple(
        {
            "color":
            NO_DATA_COLOR,

            "outline_color":
            outline_color,

            "outline_width":
            "0.125"
        }
    )
)

non_eu_layer.setRenderer(
    QgsSingleSymbolRenderer(
        non_eu_symbol
    )
)


# Serbia:
# same grey fill as original map
serbia_symbol = (
    QgsFillSymbol.createSimple(
        {
            "color":
            NO_DATA_COLOR,

            "outline_color":
            outline_color,

            "outline_width":
            "0.15"
        }
    )
)

serbia_layer.setRenderer(
    QgsSingleSymbolRenderer(
        serbia_symbol
    )
)


# Add in bottom-to-top order.
# Last layer added appears at the top.
project.addMapLayer(
    non_eu_layer
)

project.addMapLayer(
    serbia_layer
)

project.addMapLayer(
    nuts_layer
)

project.addMapLayer(
    eu_outline
)


# ============================================================
# 21. SET EUROPE EXTENT AND STOP
# ============================================================

print("\nSTEP 21: Setting Europe map extent")

crs4326 = (
    QgsCoordinateReferenceSystem(
        "EPSG:4326"
    )
)

transform = (
    QgsCoordinateTransform(
        crs4326,
        crs3035,
        project
    )
)

geographic_extent = QgsRectangle(
    XMIN,
    YMIN,
    XMAX,
    YMAX
)

map_extent = (
    transform.transformBoundingBox(
        geographic_extent
    )
)

iface.mapCanvas().setExtent(
    map_extent
)

iface.mapCanvas().refresh()


# ============================================================
# FINISHED - STOP AFTER STEP 21
# ============================================================

print("\n" + "=" * 72)
print("FINISHED AT STEP 21")
print("=" * 72)

print(
    f"""
Map loaded in QGIS.

Layers, top to bottom:

1. EU / NUTS country borders
2. GDP per capita PPS 2021
3. Serbia
4. Non-EU countries

Main NUTS 2 fields:

gdp_2020
gdp_2021
gdp_pps
gdp_k
gdp_cat

Fallback:

2021
  ↓ if missing
2020

Classification:

Jenks / natural breaks
{actual_classes} classes
plus "No data"

Unit before division:

{UNIT_CODE}

Mapped value:

GDP per capita PPS / 1000

Projection:

EPSG:3035
ETRS89 / LAEA Europe

Working folder:

{OUTPUT_DIR}

No Print Layout was created.
No PNG was exported.
No PDF was exported.
No QGIS project was saved.

Credit:

Original R map/workflow:
Milos Popovic
https://milospopovic.net/
"""
)

print("=" * 72)

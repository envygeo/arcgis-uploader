import geopandas as gpd
import pytest
import shapely
from shapely.geometry import LineString, MultiPolygon, Point, Polygon, box

from app.config import ESRI_POINT, ESRI_POLYGON, ESRI_POLYLINE
from app.main import _build_features


def test_polygon_grouping_across_layers_crs_and_multipart_with_hole():
    polygon = Polygon(
        box(0, 0, 4, 4).exterior.coords,
        [box(1, 1, 2, 2).exterior.coords],
    )
    other = MultiPolygon([box(5, 0, 6, 1), box(7, 0, 8, 1)])
    attributes = {"project_id": "2026-0042", "uploaded_by": "tester"}
    features = _build_features(
        [
            gpd.GeoSeries([polygon], crs=4326),
            gpd.GeoSeries([other], crs=4326).to_crs(3857),
        ],
        ESRI_POLYGON,
        4326,
        attributes,
        has_z=True,
    )

    assert len(features) == 1
    assert features[0]["attributes"] == attributes
    geometry = features[0]["geometry"]
    assert geometry["spatialReference"] == {"wkid": 4326}
    assert geometry["hasZ"] is True
    rings = geometry["rings"]
    assert len(rings) == 4
    assert all(vertex[2] == 0.0 for ring in rings for vertex in ring)
    # Esri exterior rings are clockwise; the preserved hole is counter-clockwise.
    shells = [Polygon(ring) for ring in rings if not shapely.is_ccw(shapely.LinearRing(ring))]
    holes = [Polygon(ring) for ring in rings if shapely.is_ccw(shapely.LinearRing(ring))]
    assert len(shells) == 3
    assert len(holes) == 1
    result = shapely.union_all(shells).difference(shapely.union_all(holes))
    assert result.symmetric_difference(shapely.union_all([polygon, other])).area < 1e-10


def test_overlapping_and_repeated_polygons_are_dissolved():
    first, second = box(0, 0, 2, 2), box(1, 0, 3, 2)
    features = _build_features(
        [gpd.GeoSeries([first, second, first], crs=4326)],
        ESRI_POLYGON,
        4326,
        {"project_id": "2026-0042"},
    )

    assert len(features) == 1
    rings = features[0]["geometry"]["rings"]
    assert len(rings) == 1
    assert Polygon(rings[0]).equals(box(0, 0, 3, 2))


@pytest.mark.parametrize(
    "family, geometries",
    [
        (ESRI_POINT, [Point(0, 0), Point(1, 1)]),
        (ESRI_POLYLINE, [LineString([(0, 0), (1, 1)])] * 2),
    ],
)
def test_other_families_keep_separate_features(family, geometries):
    features = _build_features(
        [gpd.GeoSeries(geometries, crs=4326)], family, 4326, {}
    )
    assert len(features) == 2

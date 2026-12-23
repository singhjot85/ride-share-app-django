"""
Custom PostGIS spatial expressions used by route matching and slicing queries.
"""

from django.contrib.gis.db.models import GeometryField
from django.db.models import FloatField, Func


class LineLocatePoint(Func):
    """
    PostGIS ``ST_LineLocatePoint(geom_line, geom_point)`` returning ``[0.0, 1.0]``.
    """

    function = "ST_LineLocatePoint"
    output_field = FloatField()


class LineSubstring(Func):
    """
    PostGIS ``ST_LineSubstring(geom_line, start_frac, end_frac)`` returning a LineString.
    """

    function = "ST_LineSubstring"
    output_field = GeometryField(srid=4326)


class LengthGeography(Func):
    """
    PostGIS ``ST_Length(geog_or_geom, use_spheroid)`` returning length in meters.
    """

    function = "ST_Length"
    output_field = FloatField()

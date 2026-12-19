from datetime import datetime, timedelta, timezone

import requests
from rest_framework import serializers, status
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import planner, services


class PlanRequest(serializers.Serializer):
    origin = serializers.CharField(max_length=200)
    destination = serializers.CharField(max_length=200)
    departure = serializers.DateTimeField()
    load_lb = serializers.FloatField(min_value=0, max_value=200_000)
    interval_mi = serializers.ChoiceField(choices=[10, 25, 50], default=25)

    def validate_departure(self, value):
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        value = value.astimezone(timezone.utc)
        now = datetime.now(timezone.utc)
        if value < now - timedelta(hours=1):
            raise serializers.ValidationError("Departure must be now or in the future.")
        if value > services.max_forecast_start():
            raise serializers.ValidationError("Departure must be within the next 14 days (forecast limit).")
        return value

    def validate(self, data):
        if data["origin"].strip().lower() == data["destination"].strip().lower():
            raise serializers.ValidationError("Origin and destination must be different.")
        return data


class HeatmapRequest(serializers.Serializer):
    departure = serializers.DateTimeField()
    load_lb = serializers.FloatField(min_value=0, max_value=200_000)
    south = serializers.FloatField(min_value=-90, max_value=90)
    west = serializers.FloatField(min_value=-180, max_value=180)
    north = serializers.FloatField(min_value=-90, max_value=90)
    east = serializers.FloatField(min_value=-180, max_value=180)

    def validate(self, data):
        if data["south"] >= data["north"] or data["west"] >= data["east"]:
            raise serializers.ValidationError("Invalid corridor bounds.")
        if data["north"] - data["south"] > 30 or data["east"] - data["west"] > 40:
            raise serializers.ValidationError("Corridor is too large.")
        return data


def _service_error(exc):
    if isinstance(exc, services.ServiceError):
        return Response({"detail": str(exc)}, status=status.HTTP_422_UNPROCESSABLE_ENTITY)
    return Response(
        {"detail": "A map or weather service did not respond. Please try again."},
        status=status.HTTP_502_BAD_GATEWAY,
    )


@api_view(["GET"])
def health(request):
    return Response({"status": "ok"})


@api_view(["POST"])
def plan(request):
    req = PlanRequest(data=request.data)
    req.is_valid(raise_exception=True)
    d = req.validated_data
    try:
        result = planner.plan_trip(d["origin"], d["destination"], d["departure"], d["load_lb"], d["interval_mi"])
    except (services.ServiceError, requests.RequestException) as exc:
        return _service_error(exc)
    return Response(result)


@api_view(["POST"])
def heatmap(request):
    req = HeatmapRequest(data=request.data)
    req.is_valid(raise_exception=True)
    d = req.validated_data
    departure = d["departure"].astimezone(timezone.utc)
    try:
        bounds = [[d["south"], d["west"]], [d["north"], d["east"]]]
        result = planner.corridor_heatmap(bounds, departure, d["load_lb"])
    except (services.ServiceError, requests.RequestException) as exc:
        return _service_error(exc)
    return Response(result)

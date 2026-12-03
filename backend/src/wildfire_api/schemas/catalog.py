"""Typed chat results for fixed published-view catalog aggregates."""

from datetime import date, timedelta
from typing import Literal

from pydantic import Field, model_validator

from wildfire_api.schemas.common import CoverageIssue, Filters, SourceInfo, StrictModel

CatalogOperation = Literal["daily_counts", "observation_stats", "category_counts"]
CatalogMetric = Literal[
    "satellite_hotspot_detections",
    "frp_avg_mw",
    "frp_max_mw",
    "zero_frp_detections",
    "brightness_i4_avg_kelvin",
    "brightness_i4_max_kelvin",
    "brightness_i5_avg_kelvin",
    "brightness_i5_max_kelvin",
    "confidence_l_detections",
    "confidence_n_detections",
    "confidence_h_detections",
    "type_0_detections",
    "type_1_detections",
    "type_2_detections",
    "type_3_detections",
    "day_detections",
    "night_detections",
]


class DailyCatalogPoint(StrictModel):
    date_utc: date
    count: int | None = Field(default=None, ge=0)
    coverage_status: Literal[
        "observations_present", "zero_detections_verified", "known_satellite_gap", "unknown"
    ]

    @model_validator(mode="after")
    def count_matches_coverage(self) -> "DailyCatalogPoint":
        if self.coverage_status in {"known_satellite_gap", "unknown"} and self.count is not None:
            raise ValueError("unavailable coverage requires null count")
        if self.coverage_status == "zero_detections_verified" and self.count != 0:
            raise ValueError("verified zero requires zero count")
        return self


class CatalogAnalyticsResult(StrictModel):
    operation: CatalogOperation
    metric: CatalogMetric
    value: int | float | None = Field(allow_inf_nan=False)
    unit: Literal["detections", "MW", "K"]
    sample_count: int | None = Field(default=None, ge=0)
    product_id: str
    filters: Filters
    is_complete: bool
    coverage_issues: list[CoverageIssue]
    series: list[DailyCatalogPoint] | None = None
    peak_dates: list[date] | None = None
    source: SourceInfo

    @model_validator(mode="after")
    def identity_is_consistent(self) -> "CatalogAnalyticsResult":
        if self.value is not None and self.value < 0:
            raise ValueError("catalog metric cannot be negative")
        expected_unit = (
            "MW"
            if self.metric.startswith("frp_")
            else "K"
            if self.metric.startswith("brightness_")
            else "detections"
        )
        if self.unit != expected_unit:
            raise ValueError("catalog unit disagrees with metric")
        allowed = {
            "daily_counts": {"satellite_hotspot_detections"},
            "observation_stats": {
                "frp_avg_mw",
                "frp_max_mw",
                "zero_frp_detections",
                "brightness_i4_avg_kelvin",
                "brightness_i4_max_kelvin",
                "brightness_i5_avg_kelvin",
                "brightness_i5_max_kelvin",
            },
            "category_counts": {
                "confidence_l_detections",
                "confidence_n_detections",
                "confidence_h_detections",
                "type_0_detections",
                "type_1_detections",
                "type_2_detections",
                "type_3_detections",
                "day_detections",
                "night_detections",
            },
        }
        if self.metric not in allowed[self.operation]:
            raise ValueError("catalog metric disagrees with operation")
        if self.is_complete != (not self.coverage_issues):
            raise ValueError("coverage completeness disagrees with issues")
        if self.operation == "daily_counts" and self.series is None:
            raise ValueError("daily counts require a series")
        if self.operation != "daily_counts" and self.series is not None:
            raise ValueError("only daily counts may have a series")
        if self.value is None and self.sample_count not in {None, 0}:
            raise ValueError("null metric cannot have positive sample count")
        if self.operation == "daily_counts" and self.series is not None:
            expected_days = (self.filters.date_to - self.filters.date_from).days + 1
            if len(self.series) != expected_days or expected_days > 366:
                raise ValueError("daily series must cover the requested range")
            for offset, point in enumerate(self.series):
                if point.date_utc != self.filters.date_from + timedelta(days=offset):
                    raise ValueError("daily series dates must be contiguous")
            available = [point for point in self.series if point.count is not None]
            expected_value = sum(point.count for point in available) if available else None
            expected_peaks = (
                [
                    point.date_utc
                    for point in available
                    if point.count == max(row.count for row in available)
                ]
                if available
                else None
            )
            if (
                self.value != expected_value
                or self.peak_dates != expected_peaks
                or self.sample_count != expected_value
            ):
                raise ValueError("daily total or peaks do not reconcile")
        if self.operation == "category_counts" and self.value is not None:
            if self.sample_count is None or self.value > self.sample_count:
                raise ValueError("category count exceeds sample count")
        return self

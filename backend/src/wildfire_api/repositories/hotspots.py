from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal, Protocol


@dataclass(frozen=True, slots=True)
class ProductRecord:
    product_id: str
    display_name: str


@dataclass(frozen=True, slots=True)
class ProvinceRecord:
    province_code: str
    display_name: str


@dataclass(frozen=True, slots=True)
class ObservationRecord:
    observation_id: str
    product_id: str
    province_code: str
    acquired_at_utc: datetime
    latitude: float
    longitude: float
    confidence_code: Literal["l", "n", "h"]
    frp_mw: float
    daynight_code: Literal["D", "N"]


@dataclass(frozen=True, slots=True)
class CoverageRecord:
    date_utc: date
    coverage_status: Literal[
        "observations_present", "known_satellite_gap", "zero_detections_verified", "unknown"
    ]
    observation_count: int | None
    evidence_url: str | None
    note: str | None


@dataclass(frozen=True, slots=True)
class ProvinceCountRecord:
    province_code: str
    province_name: str
    province_order: int
    detection_count: int


@dataclass(frozen=True, slots=True)
class RepositoryMetadata:
    products: tuple[ProductRecord, ...]
    provinces: tuple[ProvinceRecord, ...]
    date_min: date
    date_max: date
    known_unavailable_dates: tuple[date, ...]
    source_attribution: str
    source_url: str
    dataset_version: str
    data_freshness: datetime | None
    data_status: Literal["mock", "verified"]


class DailyCountRecord(Protocol):
    date_utc: date
    detection_count: int


class ObservationStatsRecord(Protocol):
    detection_count: int
    avg_frp_mw: float
    max_frp_mw: float
    zero_frp_count: int
    avg_i4_kelvin: float
    max_i4_kelvin: float
    avg_i5_kelvin: float
    max_i5_kelvin: float


class CategoryCountRecord(Protocol):
    detection_count: int
    confidence_l: int
    confidence_n: int
    confidence_h: int
    type_0: int
    type_1: int
    type_2: int
    type_3: int
    day_count: int
    night_count: int


class HotspotRepository(Protocol):
    """Read-only boundary implemented later by parameterized ClickHouse queries."""

    async def metadata(self) -> RepositoryMetadata: ...

    async def daily_counts(
        self,
        *,
        product_id: str,
        date_from: date,
        date_to: date,
        scope_mode: str,
        province_codes: tuple[str, ...],
    ) -> tuple[DailyCountRecord, ...]: ...

    async def observation_stats(
        self,
        *,
        product_id: str,
        date_from: date,
        date_to: date,
        scope_mode: str,
        province_codes: tuple[str, ...],
    ) -> ObservationStatsRecord | None: ...

    async def category_counts(
        self,
        *,
        product_id: str,
        date_from: date,
        date_to: date,
        scope_mode: str,
        province_codes: tuple[str, ...],
    ) -> CategoryCountRecord | None: ...

    async def count_by_month(
        self,
        *,
        product_id: str,
        province_codes: tuple[str, ...],
        date_from: date,
        date_to: date,
    ) -> dict[str, int]: ...

    async def count_by_year(
        self,
        *,
        product_id: str,
        province_code: str,
        years: tuple[int, ...],
    ) -> dict[int, int]: ...

    async def coverage(
        self,
        *,
        product_id: str,
        date_from: date,
        date_to: date,
    ) -> tuple[CoverageRecord, ...]: ...

    async def count_by_province(
        self,
        *,
        product_id: str,
        province_codes: tuple[str, ...],
        date_from: date,
        date_to: date,
    ) -> tuple[tuple[ProvinceCountRecord, ...], int]: ...

    async def observations(
        self,
        *,
        product_id: str,
        province_code: str,
        date_from: date,
        date_to: date,
        limit: int,
    ) -> tuple[list[ObservationRecord], bool]: ...

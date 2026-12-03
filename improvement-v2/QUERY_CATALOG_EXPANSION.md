# QUERY_CATALOG expansion — design proposal

**Status:** local implementation for the three high-priority aggregates; no data release or production change. **Target:** more useful chatbot analytics using the existing fixed, parameterized query catalog and the four published `analytics_*_v1` views. Metric meanings and response types are checked against the versioned data contract, generated OpenAPI, automated tests, and read-only local parity. No external approval is claimed.

## Current boundary and coverage

The [query catalog](../backend/src/wildfire_api/repositories/clickhouse.py) has **nine** entries. The ClickHouse client checks exact parameter names, sends typed `{name:Type}` parameters, sets `readonly=2`, and caps time and rows. The repository validates returned rows. A catalog entry alone does **not** expose a chatbot operation: routing, typed slots, service logic, response contract, and tests are also required.

| Existing entry | View | Current result and consumer | Chat coverage |
|---|---|---|---|
| `PROVINCES` | `analytics_provinces_v1` | Supported province codes/names and attribution; metadata | Filter reference; no province-count chat intent |
| `COVERAGE_WINDOW` | `analytics_daily_coverage_v1` | Earliest/latest published date; metadata | Scope validation |
| `KNOWN_GAPS` | `analytics_daily_coverage_v1` | Known missing days; metadata | Caveats, not a count of zero detections |
| `LATEST_BATCH` | `analytics_ingestion_batches_v1` | Source URL and publication time; metadata | Source attribution |
| `COVERAGE` | `analytics_daily_coverage_v1` | Daily status, counts, and evidence; service | Completeness for analytics and map answers |
| `MONTHLY_COUNTS` | `analytics_hotspot_observations_v1` | Detection count by UTC month; summary | Province total and monthly trend; service sums available months |
| `YEARLY_COUNTS` | `analytics_hotspot_observations_v1` | One province's selected yearly counts | Supported year comparison, subject to published years |
| `PROVINCE_COUNTS` | `analytics_provinces_v1` + `analytics_hotspot_observations_v1` | Up to 38 province totals plus unassigned exclusion count | Multi-province totals, comparisons, rankings, zero-count provinces |
| `OBSERVATIONS` | `analytics_hotspot_observations_v1` | Bounded detection points and attributes | Map/GeoJSON; not unrestricted row export |

The production release checked for this plan is **`legacy-v1.0.0`**, so its published window is **2023 UTC**; the additive `v11` physical tables do not establish that 2024–2025 is active. Always read live metadata before claiming a larger window. The [data contract](../data/contracts/hotspot_data_contract_v1.0.0.md), [semantic catalog](../data/contracts/hotspot_semantic_catalog_v1.0.0.json), and [release migration](../data/clickhouse/migrations/003_d08_multiyear_release.sql) define the current boundaries.

## What the published columns can mean

Only the four published views are query sources for the backend. The `de_*` physical tables and release-control tables remain Data Engineering owned.

| View and grain | Columns and types relevant to questions | Meaning and limitations |
|---|---|---|
| `analytics_hotspot_observations_v1`: one exact-deduplicated detection | Identity/provenance: `contract_version`, `observation_id`, `product_id`, `source_product`, `collection_version`, `processing_stream`, `satellite_code`, `satellite_name`, `instrument`, `ingestion_batch_id`, `source_record_hash` (`String`/`FixedString`/`LowCardinality(String)`), `source_row_number` (`UInt64`); time `acquired_at_utc` (`DateTime64` UTC); point `latitude`, `longitude` (`Float64`); numeric `brightness_i4_kelvin`, `brightness_i5_kelvin`, `scan_km`, `track_km`, `frp_mw` (`Float32`); categories `confidence_code`, `confidence_label`, `daynight_code` (low-cardinality strings), `hotspot_type_code` (`UInt8`); geography `province_code` (`Nullable(FixedString(2))`), `province_name`, `boundary_source_id` (nullable strings), `geo_assignment_status`, `geo_assignment_method` (low-cardinality strings); `quality_flags` (array of low-cardinality strings). | Count means **detections**, never confirmed incidents or burned area. FRP is MW, brightness is Kelvin, scan/track are km. Confidence is categorical, not probability. Type codes are source categories, not verified fire causes. Latitude/longitude are points; there is no district geometry or burned-area polygon. Province fields are null when assignment is not unique. Product/satellite/instrument columns currently identify **one** approved VIIRS S-NPP product, so cross-satellite comparisons are unavailable. |
| `analytics_daily_coverage_v1`: product/day | `contract_version`, `product_id`, `coverage_status` (strings), `date_utc` (`Date`), `observation_count` (`Nullable(UInt64)`), `evidence_url`, `note`, `ingestion_batch_id` (nullable strings). | `observations_present`, independently `zero_detections_verified`, `known_satellite_gap`, or `unknown`. A gap/unknown is **not zero**. Coverage is product/day, not a separate province-specific sensor-coverage measure. |
| `analytics_provinces_v1`: supported province reference | `contract_version`, `province_code`, `province_name`, `source_code`, `source_name`, `boundary_source_id`, `snapshot`, `commit`, `crs`, `source_sha256`, `canonical_sha256`, `license`, `license_url`, `required_attribution` (strings), `is_supported` (`Bool`). | The active boundary snapshot defines the 38-province reference universe and attribution. It has no polygon geometry in this view. Counting these rows answers “how many supported province references are in this dataset,” not an unrestricted current-government administrative fact. |
| `analytics_ingestion_batches_v1`: published source batch | `contract_version`, `ingestion_batch_id`, `product_id`, `source_url`, `source_artifact_sha256`, `transform_version`, `provenance_manifest_path`, `publication_status` (strings); `source_bytes`, `source_row_count`, `canonical_row_count`, `duplicate_excess_rows`, `rejected_row_count` (`UInt64`); `retrieved_at_utc`, `coverage_start_utc`, `coverage_end_utc`, `published_at_utc` (`DateTime64` UTC); `provider_last_modified_utc` (nullable UTC timestamp). | Links observations via `ingestion_batch_id`; the published views select the active release. Return public URL, hash, times, and reconciliation counts only. Do not expose server-local `provenance_manifest_path`. |

`analytics_hotspot_observations_v1` is joined to **published active** ingestion batches; coverage and provinces have their own published-batch joins. Across active releases, validate `contract_version`, product, and time before aggregating. Province totals exclude `geo_assignment_status != 'assigned'`; country-wide detection totals may include those observations and therefore need an explicit different scope and exclusion explanation.

## Likely user questions and support today

| Category | Example questions | Today | Proposed treatment |
|---|---|---|---|
| Hotspot count / trend | “How many detections in Aceh in 2023?” “Which month peaked?” | Province total/monthly trend supported; daily peak not directly | `DAILY_COUNTS` for day-level questions |
| Province comparison / ranking | “Riau versus Aceh?” “Top five provinces?” | Supported by `PROVINCE_COUNTS` | Reuse; no new count-ranking SQL |
| FRP | “Average/max FRP in Riau?” “How many had zero FRP?” “FRP distribution?” | Raw `frp_mw` appears in bounded map rows; no aggregate chat result | `OBSERVATION_STATS`, `FRP_BANDS`, `PROVINCE_FRP_STATS` |
| Satellite / instrument | “VIIRS versus MODIS?” “Which satellite detected more?” | **Cannot compare:** one approved product, one satellite/instrument | Explicitly decline; identity metadata can state VIIRS S-NPP |
| Confidence / type / day-night | “How many high-confidence detections?” “Day versus night?” “Type 0 versus 1?” | Raw categories only in observations | `CATEGORY_COUNTS`; explain type and confidence semantics |
| Yearly / monthly | “2023 versus 2024?” “Monthly average FRP?” | `YEARLY_COUNTS` exists; published 2023 release cannot answer 2024 yet | Reuse yearly when active coverage permits; `MONTHLY_ATTRIBUTE_STATS` for FRP/brightness |
| Brightness / footprint | “Average I4 brightness?” “Maximum I5?” “Typical scan width?” | Stored but not aggregated for chat | `OBSERVATION_STATS` (brightness); footprint later only if demand justifies it |
| Geography / spatial | “Show points in Aceh.” “How many detections inside this box?” | Province points/map supported; arbitrary box count absent | `BBOX_COUNTS` only for bounded, validated coordinates; no district/polygon inference |
| Province reference | “How many supported provinces?” “What boundary is used?” | `PROVINCES` and metadata contain answer; chat routing does not | Add a separate reference-data intent over existing metadata, **not** a hotspot-count substitution |
| Coverage / quality / provenance | “Which dates are missing?” “How many unassigned?” “How many source duplicates?” | Coverage/gaps and one exclusion count exist; flag/batch breakdown absent | Reuse coverage; `QUALITY_COUNTS` and `BATCH_QA` |

Unsupported from these data: confirmed fire incidents, burned area/hectares, severity, cause, forecasts, population/infrastructure impact, district geometry, sensor coverage by province, cross-product or cross-satellite comparisons, and unsupported years. An FRP aggregate describes measured radiative power of detections; it is not total fire energy or burned area. A count by confidence or type is not a probability of fire.

## Proposed fixed catalog queries

**Design notation:** In the SQL sketches below, `SCOPE` means a **literal predicate copied into each fixed template at implementation**, never runtime SQL concatenation:

```sql
product_id = {product_id:String}
AND acquired_at_utc >= toDateTime({date_from:Date}, 'UTC')
AND acquired_at_utc < toDateTime(addDays({date_to:Date}, 1), 'UTC')
AND ({scope_mode:String} = 'country'
     OR ({scope_mode:String} = 'province_set'
         AND geo_assignment_status = 'assigned'
         AND has({province_codes:Array(String)}, province_code)))
```

Every observation query below requires `product_id`, `date_from`, `date_to`, `scope_mode`, and `province_codes`. **Optional semantic scope** is either explicit country scope (`scope_mode=country`, empty province list) or a validated 1–38 province set (`scope_mode=province_set`); the query parameters themselves are always present. The server must derive scope from the question, never silently substitute dashboard province/date filters for a different subject. Validate product, active metadata window, UTC inclusive dates, existing 366-day request bound, province codes, scope/list consistency, and result cardinality. Apply `COVERAGE` to every numeric answer; wholly unavailable ranges return null, partial ranges carry excluded dates and a subtotal warning. `count=0` with complete coverage is a real zero.

### High priority

**`DAILY_COUNTS` — daily detections and peak day.** Questions: “How many hotspots each day in Aceh in September?” / “Which day had the most detections?” Source: observation view, `acquired_at_utc`, `product_id`, province assignment. Required parameters: common scope above; optional: none. Output: `contract_version`, `date_utc`, `detection_count` (at most 366 rows). SQL design:

```sql
SELECT contract_version, toDate(acquired_at_utc) AS date_utc,
       count() AS detection_count
FROM analytics_hotspot_observations_v1 WHERE SCOPE
GROUP BY contract_version, date_utc ORDER BY date_utc FORMAT JSON
```

The service fills missing dates from `COVERAGE`, then computes peaks with deterministic ties. Do not infer zero on gap/unknown days. Preserve separate country versus province scope.

**`OBSERVATION_STATS` — count plus FRP and brightness statistics.** Questions: “What was the average or maximum FRP in Riau?” / “What was the average I4 brightness in 2023?” Source: observation view, `frp_mw`, `brightness_i4_kelvin`, `brightness_i5_kelvin`, time/geography. Required parameters: common scope; optional: none. Output: `contract_version`, `detection_count`, `avg_frp_mw`, `max_frp_mw`, `zero_frp_count`, `avg_i4_kelvin`, `max_i4_kelvin`, `avg_i5_kelvin`, `max_i5_kelvin` (one row per contract version, expected one active). SQL design:

```sql
SELECT contract_version, count() AS detection_count,
       avg(frp_mw) AS avg_frp_mw, max(frp_mw) AS max_frp_mw,
       countIf(frp_mw = 0) AS zero_frp_count,
       avg(brightness_i4_kelvin) AS avg_i4_kelvin,
       max(brightness_i4_kelvin) AS max_i4_kelvin,
       avg(brightness_i5_kelvin) AS avg_i5_kelvin,
       max(brightness_i5_kelvin) AS max_i5_kelvin
FROM analytics_hotspot_observations_v1 WHERE SCOPE
GROUP BY contract_version FORMAT JSON
```

Validate finite nonnegative FRP, finite Kelvin values, and `zero_frp_count <= detection_count`. An empty/wholly unavailable range yields **null**, not an `avg()` NaN or `max()` default. State that these are properties of detections, not fire severity or ambient temperature.

**`CATEGORY_COUNTS` — one scan for confidence, type, and day/night.** Questions: “How many high-confidence detections?” / “Were there more night detections?” / “How many type-0 hotspots?” Source: observation view, `confidence_code`, `hotspot_type_code`, `daynight_code`. Required parameters: common scope; optional: none. Output: total count; counts for `l/n/h`, types `0/1/2/3`, and `D/N` (one row per contract version). SQL design:

```sql
SELECT contract_version, count() AS detection_count,
       countIf(confidence_code='l') AS confidence_l,
       countIf(confidence_code='n') AS confidence_n,
       countIf(confidence_code='h') AS confidence_h,
       countIf(hotspot_type_code=0) AS type_0,
       countIf(hotspot_type_code=1) AS type_1,
       countIf(hotspot_type_code=2) AS type_2,
       countIf(hotspot_type_code=3) AS type_3,
       countIf(daynight_code='D') AS day_count,
       countIf(daynight_code='N') AS night_count
FROM analytics_hotspot_observations_v1 WHERE SCOPE
GROUP BY contract_version FORMAT JSON
```

Each category family must sum to `detection_count`; percentages use that denominator. `confidence_code` is not a probability. Type labels require source-backed semantic definitions and automated checks before display; numeric type codes must not become “confirmed fires.”

### Medium priority

**`MONTHLY_ATTRIBUTE_STATS` — monthly FRP/brightness trend.** Questions: “How did average FRP change by month?” / “Which month had the highest average I4 brightness?” Source: observation view, timestamp, FRP, I4/I5. Required parameters: common scope; optional: none. Output: `contract_version`, `period` (UTC `YYYY-MM`), `detection_count`, `avg_frp_mw`, `max_frp_mw`, `avg_i4_kelvin`, `avg_i5_kelvin` (cap at 13 rows for a 366-day interval). SQL design: `SELECT contract_version, formatDateTime(toStartOfMonth(acquired_at_utc),'%Y-%m') AS period, count() AS detection_count, avg(frp_mw) AS avg_frp_mw, max(frp_mw) AS max_frp_mw, avg(brightness_i4_kelvin) AS avg_i4_kelvin, avg(brightness_i5_kelvin) AS avg_i5_kelvin FROM analytics_hotspot_observations_v1 WHERE SCOPE GROUP BY contract_version, period ORDER BY period FORMAT JSON`. Rank means only with sample count shown; missing/partial months carry coverage state.

**`PROVINCE_FRP_STATS` — FRP comparison across provinces.** Questions: “Which province had the highest average FRP?” / “Compare average FRP in Aceh and Riau.” Source: observation view plus province names from `analytics_provinces_v1`; `province_code`, `frp_mw`. Required: `product_id`, `date_from`, `date_to`, validated `province_codes` (empty means all 38, explicitly requested); optional: none. Output: `contract_version`, `province_code`, `province_name`, `detection_count`, `avg_frp_mw`, `max_frp_mw` (cap 38). SQL design: aggregate `count(), avg(frp_mw), max(frp_mw)` by `contract_version, province_code` over assigned observations and the typed date/product filters; **left join from** `analytics_provinces_v1` so covered zero-count provinces remain visible; order by canonical province code. Use `PROVINCE_COUNTS` style exclusion reporting. Zero-count provinces have null FRP statistics, not zero FRP. A province mean is not a national mean; show `detection_count` and deterministic ties.

**`FRP_BANDS` — bounded distribution.** Questions: “How are FRP values distributed?” / “How many detections had zero FRP or at least the selected MW threshold?” Source: observation view, `frp_mw`. Required parameters: common scope plus server-owned `low_mw`, `high_mw` (`Float32`, `0 < low < high`); optional: none. Output: `contract_version`, `detection_count`, `zero_count`, `positive_below_low`, `low_to_below_high`, `at_or_above_high` (one row). SQL design: `SELECT contract_version, count() AS detection_count, countIf(frp_mw=0) AS zero_count, countIf(frp_mw>0 AND frp_mw<{low_mw:Float32}) AS positive_below_low, countIf(frp_mw>={low_mw:Float32} AND frp_mw<{high_mw:Float32}) AS low_to_below_high, countIf(frp_mw>={high_mw:Float32}) AS at_or_above_high FROM analytics_hotspot_observations_v1 WHERE SCOPE GROUP BY contract_version FORMAT JSON`. Define versioned breakpoints and descriptive labels with source evidence and tests before implementation; bands are **not** severity classes. Validate their sum equals the total.

**`QUALITY_COUNTS` — assignment and quality-flag breakdown.** Questions: “How many detections were not assigned to one province?” / “How many zero-FRP flags?” Source: observation view, `geo_assignment_status`, `quality_flags`, `frp_mw`. Required: `product_id`, dates; optional: explicit country scope only (no province list, because unassigned rows have null province). Output: total, assigned, unassigned, multiple-match, zero-FRP, and count per approved flag (one row). SQL design: `SELECT count() AS detection_count, countIf(geo_assignment_status='assigned') AS assigned_count, countIf(geo_assignment_status='unassigned') AS unassigned_count, countIf(geo_assignment_status='multiple_match') AS multiple_match_count, countIf(has(quality_flags,'zero_frp')) AS zero_frp_flag_count, ... countIf(has(quality_flags,'geo_unassigned')) ... FROM analytics_hotspot_observations_v1 WHERE product_id={product_id:String} AND acquired_at_utc>=toDateTime({date_from:Date},'UTC') AND acquired_at_utc<toDateTime(addDays({date_to:Date},1),'UTC') FORMAT JSON`. Expand `...` into a fixed list of approved flags before coding. Flags overlap: never sum flag counts into a total. Distinguish missing province assignment from missing satellite coverage.

**`BATCH_QA` — published source provenance and reconciliation.** Questions: “Where did these data come from?” / “How many rows were duplicates in the published source?” Source: `analytics_ingestion_batches_v1`, `source_url`, `source_artifact_sha256`, `source_row_count`, `canonical_row_count`, `duplicate_excess_rows`, `rejected_row_count`, `coverage_start_utc`, `coverage_end_utc`, `published_at_utc`. Required: `product_id`, `date_from`, `date_to`; optional: none. Output: those public fields plus `ingestion_batch_id` and `contract_version` (cap 12 batches). SQL design: `SELECT contract_version, ingestion_batch_id, source_url, source_artifact_sha256, source_row_count, canonical_row_count, duplicate_excess_rows, rejected_row_count, coverage_start_utc, coverage_end_utc, published_at_utc FROM analytics_ingestion_batches_v1 WHERE product_id={product_id:String} AND coverage_start_utc < toDateTime(addDays({date_to:Date},1),'UTC') AND coverage_end_utc >= toDateTime({date_from:Date},'UTC') ORDER BY published_at_utc DESC, ingestion_batch_id LIMIT 12 FORMAT JSON`. Report overlap, never claim row counts are filtered observation counts; omit internal manifest paths. Validate reconciliation and active-release identity.

### Low priority

**`BBOX_COUNTS` — count observed points inside an explicit rectangle.** Questions: “How many detection points lie inside these coordinates?” / “Compare points inside this mapped box.” Source: observation view, `latitude`, `longitude`, time/product. Required: `product_id`, dates, `min_lat`, `max_lat`, `min_lon`, `max_lon` (`Float64`); optional: none. Output: `contract_version`, `detection_count` (one row). SQL design: `SELECT contract_version, count() AS detection_count FROM analytics_hotspot_observations_v1 WHERE product_id={product_id:String} AND acquired_at_utc>=toDateTime({date_from:Date},'UTC') AND acquired_at_utc<toDateTime(addDays({date_to:Date},1),'UTC') AND latitude BETWEEN {min_lat:Float64} AND {max_lat:Float64} AND longitude BETWEEN {min_lon:Float64} AND {max_lon:Float64} GROUP BY contract_version FORMAT JSON`. Require finite ordered coordinates within supported bounds and an explicit rectangle; cap date span/area; apply product-day coverage. A bounding box is not a district, province polygon, or burned area. Defer until a user journey needs it.

## Routing, contracts, and resource rules

- Extend the deterministic operation allowlist and typed slots for each locally validated result, including metric identity and units. Route by requested **subject + operation**: “how many provinces?” clarifies until a reference-data chat result is defined; it must never invoke a hotspot-count query using dashboard filters. “Which satellite had more?” is unsupported with one product. Preserve deterministic denials and safe fallback on ambiguity; no model-generated SQL or inferred filter values.
- Preserve fixed query names and literal SQL, exact parameter sets, read-only serving grants on the four views, row validators, request timeouts, and API/trace provenance. Validate a new chat shape or metric with Pydantic, generated OpenAPI, contract fixtures, and frontend compatibility tests before local enablement; do not silently relabel `satellite_hotspot_detections` as FRP or brightness.
- Validate coverage **per requested product/day** before interpreting any aggregate. Surface partial dates, unavailable nulls, UTC dates, explicit scope, unassigned exclusions, and source/version. Country values and sums of assigned province values may differ. Do not compare product versions or years absent from active metadata.
- On the shared 2-vCPU/4-GB VPS, prefer one bounded scan per question; reuse `COVERAGE` and metadata; cap date span, group cardinality, and output rows; allow at most one analytics operation per simple request. Use partition-prunable `acquired_at_utc` ranges, avoid raw-row exports and expensive exact quantiles, and measure CPU, ClickHouse peak memory, query latency, swap, and portfolio health on a small fixed question set before release.

## Implementation order and focused verification

1. **Safety and routing first:** add subject-aware count routing and explicit reference-data handling; regress “how many provinces in Indonesia?” so no hotspot query runs. Add clear unsupported cases for confirmed fires, burned area, causes, forecasts, and cross-satellite comparisons.
2. **High-value aggregates:** implement `DAILY_COUNTS`, `OBSERVATION_STATS`, `CATEGORY_COUNTS`, repository row models, service coverage handling, typed operation IDs, and response contracts. Check SQL against the active view schema and read-only credentials.
3. **Selective depth:** add `MONTHLY_ATTRIBUTE_STATS`, `PROVINCE_FRP_STATS`, `FRP_BANDS`, `QUALITY_COUNTS`, `BATCH_QA` only where versioned questions and tests demonstrate demand. Define and verify FRP breakpoints, type labels, confidence, and quality claims against source contracts before implementation. Defer `BBOX_COUNTS`.
4. **Tests:** exact and paraphrased English/Indonesian questions for each operation; Aceh/Riau comparisons; zero and unassigned rows; boundary dates, July 26–27 gaps, wholly unavailable/partial periods; tie and low-sample ranking; zero FRP; overlapping flags; unsupported MODIS comparison, province-count subject, hectares/severity/causes/forecasts; ambiguous place/date; SQL-injection text; wrong parameter set, invalid row type, overflow and timeout. Assert **zero forbidden calls**, no generated SQL, result/metric/coverage/citation provenance, and unchanged existing analytics/RAG routes.
5. **Release gate:** focused live read-only parity against versioned reference queries and published data; inspect query plan and bounded CPU/RAM/latency on the target VPS, swap, and portfolio health. Local implementation and tests do not authorize deployment. Keep the old catalog path available for rollback.

`DAILY_COUNTS`, `OBSERVATION_STATS`, and `CATEGORY_COUNTS` are implemented as fixed queries and locally checked against the published legacy v1.0 views. Medium-priority queries remain conditional and `BBOX_COUNTS` remains deferred. The local parity check does not establish production performance or authorize deployment.

import { describe, expect, it } from "vitest";
import oldContract from "../../../../docs/fixtures/api_contract_v1.0.0.fixture.json";
import { validateChat } from "./validation";

const filters = { province_codes: ["14"], date_from: "2023-09-01", date_to: "2023-09-30" };
const source = { provider: "NASA FIRMS", dataset_version: "hotspot-data-contract-v1.0.0",
  data_status: "verified", url: "https://firms.modaps.eosdis.nasa.gov/", attribution: "NASA FIRMS" };

function response() {
  return {
    ...structuredClone(oldContract.chat), mode: "analytics", answer: "FRP average: 5.5 MW.",
    filters, metrics: [{ name: "frp_avg_mw", value: 5.5, unit: "MW" }],
    chart: null, map: null, citations: [], execution_trace: null,
    catalog_analytics: { operation: "observation_stats", metric: "frp_avg_mw", value: 5.5,
      unit: "MW", sample_count: 2, product_id: "VNP14IMG.002_SNPP_FIRMS_SP",
      filters, is_complete: true, coverage_issues: [], series: null, peak_dates: null, source },
  };
}

describe("fixed catalog chat result", () => {
  it("accepts the typed FRP result and preserves its unit", () => {
    expect(validateChat(response()).catalog_analytics?.unit).toBe("MW");
  });

  it("rejects a metric or unit that disagrees with the typed result", () => {
    const wrong = response();
    wrong.metrics[0].value = 5.6;
    expect(() => validateChat(wrong)).toThrow(/invalid chat/i);
    const wrongUnit = response();
    wrongUnit.catalog_analytics.unit = "detections";
    expect(() => validateChat(wrongUnit)).toThrow(/invalid chat/i);
  });
});

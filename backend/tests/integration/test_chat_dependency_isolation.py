from fastapi.testclient import TestClient

from wildfire_api.core.config import Settings
from wildfire_api.core.errors import dependency_unavailable
from wildfire_api.main import create_app
from wildfire_api.rag.models import RetrievedPassage
from wildfire_api.repositories.mock import MockHotspotRepository


class UnavailableAnalyticsRepository:
    def __init__(self) -> None:
        self.metadata_calls = 0

    async def metadata(self):  # type: ignore[no-untyped-def]
        self.metadata_calls += 1
        raise dependency_unavailable("Analytics database is unavailable.")


class NasaRetriever:
    def __init__(self) -> None:
        self.queries: list[str] = []

    def retrieve(self, query: str, *, limit: int = 5) -> list[RetrievedPassage]:
        self.queries.append(query)
        return [
            RetrievedPassage(
                chunk_id="a" * 64,
                document_id="nasa-frp",
                title="NASA FIRMS attributes",
                url="https://www.earthdata.nasa.gov/data/tools/firms",
                section="Fire radiative power",
                text=(
                    "FRP means fire radiative power and measures pixel integrated "
                    "radiative power in megawatts."
                ),
                content_hash="b" * 64,
                retrieved_at="2026-11-22T00:00:00Z",
                untrusted_content=True,
            )
        ]


def _request(message: str) -> dict[str, object]:
    return {
        "message": message,
        "product_id": "MOCK_ONLY",
        "context": {
            "province_code": "MOCK-WEST",
            "date_from": "2023-09-01",
            "date_to": "2023-09-30",
        },
    }


def _settings() -> Settings:
    return Settings(
        environment="test",
        log_level="WARNING",
        analytics_backend="mock",
        semantic_routing_mode="disabled",
        embedding_provider="hashing",
        agent_model_provider="extractive",
    )


def test_rag_and_readiness_during_analytics_outage() -> None:
    repository = UnavailableAnalyticsRepository()
    retriever = NasaRetriever()
    with TestClient(
        create_app(settings=_settings(), repository=repository, rag_retriever=retriever)
    ) as client:
        rag = client.post("/api/v1/chat", json=_request("What does FRP mean?"))
        assert rag.status_code == 200
        assert rag.json()["mode"] == "rag"
        assert rag.json()["citations"]
        assert repository.metadata_calls == 0
        assert retriever.queries == ["What does FRP mean?"]

        unsupported = client.post(
            "/api/v1/chat", json=_request("Predict burned area next year.")
        )
        assert unsupported.status_code == 200
        assert unsupported.json()["mode"] == "unsupported"
        assert repository.metadata_calls == 0
        assert retriever.queries == ["What does FRP mean?"]

        analytics = client.post(
            "/api/v1/chat",
            json=_request("How many hotspot detections were recorded in September 2023?"),
        )
        assert analytics.status_code == 503
        assert analytics.json()["error"]["code"] == "DEPENDENCY_UNAVAILABLE"

        combined = client.post(
            "/api/v1/chat",
            json=_request(
                "How many hotspot detections were recorded in September 2023 "
                "and what does FRP mean?"
            ),
        )
        assert combined.status_code == 200
        assert combined.json()["mode"] == "combined"
        assert combined.json()["metrics"] is None
        assert combined.json()["citations"]
        assert combined.json()["execution_trace"]["status"] == "partial"

        metadata = client.get("/api/v1/metadata")
        assert metadata.status_code == 503
        assert client.get("/api/v1/health").status_code == 200
        readiness = client.get("/api/v1/ready")
        assert readiness.status_code == 503
        assert readiness.json()["dependencies"] == {
            "analytics": "unavailable",
            "rag": "configured",
        }
        assert "Analytics database" not in readiness.text


def test_analytics_and_readiness_when_dependencies_available() -> None:
    with TestClient(
        create_app(
            settings=_settings(),
            repository=MockHotspotRepository(),
            rag_retriever=NasaRetriever(),
        )
    ) as client:
        analytics = client.post(
            "/api/v1/chat",
            json=_request("How many hotspot detections were recorded in September 2023?"),
        )
        assert analytics.status_code == 200
        assert analytics.json()["mode"] == "analytics"
        combined = client.post(
            "/api/v1/chat",
            json=_request(
                "How many hotspot detections were recorded in September 2023 "
                "and what does FRP mean?"
            ),
        )
        assert combined.status_code == 200
        assert combined.json()["mode"] == "combined"
        assert combined.json()["metrics"]
        assert combined.json()["citations"]
        assert combined.json()["execution_trace"]["status"] == "complete"
        readiness = client.get("/api/v1/ready")
        assert readiness.status_code == 200
        assert readiness.json()["dependencies"] == {
            "analytics": "available",
            "rag": "configured",
        }


def test_unknown_product_stays_rejected_without_database_access() -> None:
    repository = UnavailableAnalyticsRepository()
    with TestClient(
        create_app(settings=_settings(), repository=repository, rag_retriever=NasaRetriever())
    ) as client:
        payload = _request("What does FRP mean?")
        payload["product_id"] = "UNKNOWN"
        response = client.post("/api/v1/chat", json=payload)
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "INVALID_FILTER"
        assert repository.metadata_calls == 0

"""Integration tests for the API layer.

These tests exercise the full HTTP contract without external LLM calls.
LLM calls should be mocked in integration tests.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.intely_agent.api.app import create_app


@pytest.fixture
def client() -> TestClient:
    app = create_app()
    return TestClient(app)


class TestHealthEndpoint:
    def test_health_check(self, client: TestClient) -> None:
        resp = client.get("/api/v2/agentic/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "ok"
        assert data["service"] == "intely-agent"


class TestCreateIntegration:
    def test_create_rejects_short_request(self, client: TestClient) -> None:
        """Requests < 10 chars should be rejected by validation."""
        resp = client.post(
            "/api/v2/agentic/create",
            json={"tenant_id": "t1", "user_request": "short"},
        )
        assert resp.status_code == 422  # Pydantic validation error

    def test_create_accepts_valid_request_shape(self, client: TestClient) -> None:
        """Valid request shape should be accepted (will fail at LLM call without keys)."""
        resp = client.post(
            "/api/v2/agentic/create",
            json={
                "tenant_id": "t1",
                "user_request": "Connect my scheduling app to Epic for appointment sync",
            },
        )
        # Will be 500 because LLM keys aren't configured in tests
        # but the request should pass validation (not 422)
        assert resp.status_code != 422

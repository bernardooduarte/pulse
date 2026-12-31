from __future__ import annotations

from collections.abc import Iterator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from pulse_api.application.poll_service import PollService
from pulse_api.domain.entities import Poll
from pulse_api.interface.main import app
from pulse_api.interface.v1.polls import get_poll_service
from tests.unit.test_poll_service import InMemoryPollRepository


@pytest.fixture
def repository() -> InMemoryPollRepository:
    return InMemoryPollRepository()


@pytest.fixture
def client(repository: InMemoryPollRepository) -> Iterator[TestClient]:
    app.dependency_overrides[get_poll_service] = lambda: PollService(repository)
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_create_fetch_and_vote(client: TestClient) -> None:
    created = client.post(
        "/api/v1/polls", json={"question": "Tabs or spaces?", "options": ["Tabs", "Spaces"]}
    )
    assert created.status_code == 201
    poll = created.json()
    assert poll["totalVotes"] == 0

    voted = client.post(
        f"/api/v1/polls/{poll['id']}/votes", json={"optionId": poll["options"][1]["id"]}
    )
    assert voted.status_code == 200

    fetched = client.get(f"/api/v1/polls/{poll['id']}").json()
    assert [option["votes"] for option in fetched["options"]] == [0, 1]
    assert fetched["totalVotes"] == 1


def test_missing_poll_is_404(client: TestClient) -> None:
    assert client.get(f"/api/v1/polls/{uuid4()}").status_code == 404
    vote = client.post(f"/api/v1/polls/{uuid4()}/votes", json={"optionId": str(uuid4())})
    assert vote.status_code == 404


def test_option_from_another_poll_is_400(client: TestClient) -> None:
    poll = client.post(
        "/api/v1/polls", json={"question": "Tabs or spaces?", "options": ["Tabs", "Spaces"]}
    ).json()
    vote = client.post(f"/api/v1/polls/{poll['id']}/votes", json={"optionId": str(uuid4())})
    assert vote.status_code == 400


async def test_vote_on_a_closed_poll_is_409(
    client: TestClient, repository: InMemoryPollRepository
) -> None:
    poll = Poll.create("Tabs or spaces?", ["Tabs", "Spaces"])
    poll.is_closed = True
    await repository.add(poll)

    vote = client.post(
        f"/api/v1/polls/{poll.id}/votes", json={"optionId": str(poll.options[0].id)}
    )

    assert vote.status_code == 409


def test_a_single_option_is_rejected(client: TestClient) -> None:
    response = client.post("/api/v1/polls", json={"question": "Tabs?", "options": ["Tabs"]})
    assert response.status_code == 422


def test_health_answers_with_a_request_id(client: TestClient) -> None:
    response = client.get("/health")
    assert response.json() == {"status": "ok"}
    assert response.headers["X-Request-Id"]

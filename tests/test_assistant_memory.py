from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.db.models  # noqa: F401
from app.assistant.memory import extract_explicit_memory
from app.assistant.memory_models import AssistantConversation, AssistantMessage
from app.assistant.routes import provider
from app.auth.neon import AuthenticatedUser, require_argentai_owner
from app.db.base import Base
from app.db.session import get_db
from app.main import app


@pytest.fixture
def client_and_engine():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[require_argentai_owner] = lambda: AuthenticatedUser(
        id="owner-test",
        email="owner@example.test",
    )
    with TestClient(app) as client:
        yield client, factory
    app.dependency_overrides.clear()
    engine.dispose()


def test_memory_capture_requires_an_explicit_complete_instruction():
    assert extract_explicit_memory("Remember this") is None
    assert (
        extract_explicit_memory("Remember that I prefer evidence first.")
        == "I prefer evidence first."
    )
    assert (
        extract_explicit_memory("Remember this: keep the 2:1 rule.")
        == "keep the 2:1 rule."
    )


@pytest.mark.parametrize("provider_reply", ["Hello from Argentai"])
def test_chat_persists_owner_conversation_and_can_retrieve_it(
    client_and_engine,
    monkeypatch,
    provider_reply,
):
    async def fake_complete(messages, evidence_context=None):
        assert messages[-1].role == "user"
        return provider_reply, "test-model"

    monkeypatch.setattr(provider, "complete", fake_complete)
    client, factory = client_and_engine

    response = client.post(
        "/api/v1/assistant/chat",
        json={"messages": [{"role": "user", "content": "Hello"}]},
    )
    assert response.status_code == 200
    payload = response.json()
    assert payload["conversation_persisted"] is True
    conversation_id = payload["conversation_id"]
    UUID(conversation_id)

    detail = client.get(f"/api/v1/assistant/conversations/{conversation_id}")
    assert detail.status_code == 200
    messages = detail.json()["conversation"]["messages"]
    assert [item["role"] for item in messages] == ["user", "assistant"]
    assert messages[0]["content"] == "Hello"
    assert messages[1]["content"] == provider_reply

    with factory() as session:
        saved = session.scalars(
            select(AssistantMessage).where(
                AssistantMessage.conversation_id == UUID(conversation_id)
            )
        ).all()
        assert len(saved) == 2


def test_chat_reuses_saved_context_and_delete_removes_conversation(
    client_and_engine,
    monkeypatch,
):
    received = []

    async def fake_complete(messages, evidence_context=None):
        received.append(messages)
        return "Second answer", "test-model"

    monkeypatch.setattr(provider, "complete", fake_complete)
    client, _ = client_and_engine

    first = client.post(
        "/api/v1/assistant/chat",
        json={"messages": [{"role": "user", "content": "Remember this context"}]},
    )
    conversation_id = first.json()["conversation_id"]

    second = client.post(
        "/api/v1/assistant/chat",
        json={
            "conversation_id": conversation_id,
            "messages": [
                {"role": "user", "content": "Remember this context"},
                {"role": "assistant", "content": "First answer"},
                {"role": "user", "content": "What did I ask you to remember?"},
            ],
        },
    )
    assert second.status_code == 200
    assert [item.content for item in received[1]] == [
        "Remember this context",
        "Second answer",
        "What did I ask you to remember?",
    ]

    deleted = client.delete(
        f"/api/v1/assistant/conversations/{conversation_id}"
    )
    assert deleted.status_code == 204
    missing = client.get(
        f"/api/v1/assistant/conversations/{conversation_id}"
    )
    assert missing.status_code == 404


def test_conversation_is_not_visible_to_another_owner(
    client_and_engine,
    monkeypatch,
):
    async def fake_complete(messages, evidence_context=None):
        return "Private answer", "test-model"

    monkeypatch.setattr(provider, "complete", fake_complete)
    client, _ = client_and_engine
    created = client.post(
        "/api/v1/assistant/chat",
        json={"messages": [{"role": "user", "content": "Private"}]},
    )
    conversation_id = created.json()["conversation_id"]

    app.dependency_overrides[require_argentai_owner] = lambda: AuthenticatedUser(
        id="different-user",
        email="other@example.test",
    )
    response = client.get(
        f"/api/v1/assistant/conversations/{conversation_id}"
    )
    assert response.status_code == 404

def test_market_question_receives_sourced_database_context(
    client_and_engine,
    monkeypatch,
):
    captured = {}

    async def fake_complete(messages, evidence_context=None):
        captured["evidence_context"] = evidence_context
        return "No current quote is stored.", "test-model"

    monkeypatch.setattr(provider, "complete", fake_complete)
    client, _ = client_and_engine
    response = client.post(
        "/api/v1/assistant/chat",
        json={"messages": [{"role": "user", "content": "Analyze EUR/USD"}]},
    )
    assert response.status_code == 200
    assert "No stored market, news" in captured["evidence_context"]

def test_chat_checks_memory_schema_before_calling_provider(
    client_and_engine,
    monkeypatch,
):
    called = False

    async def fake_complete(messages, evidence_context=None):
        nonlocal called
        called = True
        return "Should not run", "test-model"

    monkeypatch.setattr(provider, "complete", fake_complete)
    client, factory = client_and_engine
    engine = factory.kw["bind"]
    AssistantMessage.__table__.drop(engine)
    AssistantConversation.__table__.drop(engine)

    response = client.post(
        "/api/v1/assistant/chat",
        json={"messages": [{"role": "user", "content": "Hello"}]},
    )
    assert response.status_code == 503
    assert called is False

def test_expired_conversations_are_purged_on_history_access(
    client_and_engine,
    monkeypatch,
):
    async def fake_complete(messages, evidence_context=None):
        return "Saved answer", "test-model"

    monkeypatch.setattr(provider, "complete", fake_complete)
    client, factory = client_and_engine
    created = client.post(
        "/api/v1/assistant/chat",
        json={"messages": [{"role": "user", "content": "Hello"}]},
    )
    conversation_id = UUID(created.json()["conversation_id"])

    with factory() as session:
        conversation = session.get(AssistantConversation, conversation_id)
        conversation.expires_at = datetime.now(UTC) - timedelta(days=1)
        session.commit()

    history = client.get("/api/v1/assistant/conversations")
    assert history.status_code == 200
    assert history.json()["count"] == 0

    with factory() as session:
        assert session.get(AssistantConversation, conversation_id) is None
        messages = session.scalars(
            select(AssistantMessage).where(
                AssistantMessage.conversation_id == conversation_id
            )
        ).all()
        assert messages == []


def test_explicit_memory_is_saved_and_retrieved_in_a_new_conversation(
    client_and_engine,
    monkeypatch,
):
    captured = []

    async def fake_complete(messages, evidence_context=None):
        captured.append(evidence_context)
        return "I can help with that.", "test-model"

    monkeypatch.setattr(provider, "complete", fake_complete)
    client, _ = client_and_engine

    saved = client.post(
        "/api/v1/assistant/chat",
        json={
            "messages": [
                {
                    "role": "user",
                    "content": "Remember that my preferred risk limit is 0.25 percent.",
                }
            ]
        },
    )
    assert saved.status_code == 200
    assert (
        "Saved to your private Argentai memory journal."
        in saved.json()["message"]
    )

    memories = client.get("/api/v1/assistant/memories")
    assert memories.status_code == 200
    assert memories.json()["count"] == 1
    assert "0.25 percent" in memories.json()["memories"][0]["content"]

    follow_up = client.post(
        "/api/v1/assistant/chat",
        json={
            "messages": [
                {"role": "user", "content": "What is my preferred risk limit?"}
            ]
        },
    )
    assert follow_up.status_code == 200
    assert "0.25 percent" in captured[-1]


def test_saved_memory_is_private_and_can_be_archived(
    client_and_engine,
    monkeypatch,
):
    async def fake_complete(messages, evidence_context=None):
        return "Saved.", "test-model"

    monkeypatch.setattr(provider, "complete", fake_complete)
    client, _ = client_and_engine
    created = client.post(
        "/api/v1/assistant/chat",
        json={
            "messages": [
                {
                    "role": "user",
                    "content": "Remember that my journal label is private-note.",
                }
            ]
        },
    )
    assert created.status_code == 200
    memory_id = client.get("/api/v1/assistant/memories").json()["memories"][0]["id"]

    app.dependency_overrides[require_argentai_owner] = lambda: AuthenticatedUser(
        id="different-user",
        email="other@example.test",
    )
    assert client.get("/api/v1/assistant/memories").json()["count"] == 0
    assert client.delete(f"/api/v1/assistant/memories/{memory_id}").status_code == 404

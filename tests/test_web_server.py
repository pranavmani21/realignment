"""Server smoke tests over a real (in-process) WebSocket via TestClient.

Uses spectate + random bots so no LLM and no human input is needed — the
whole game streams by itself.
"""

from fastapi.testclient import TestClient

from realignment.web.server import app

client = TestClient(app)


def test_index_serves():
    response = client.get("/")
    assert response.status_code == 200
    assert "REALIGNMENT" in response.text


def test_spectated_random_game_streams_to_completion():
    with client.websocket_connect("/ws") as ws:
        ws.send_json({"type": "new_game", "seed": 11,
                      "bots": "random", "spectate": True})
        hello = ws.receive_json()
        assert hello["type"] == "hello"
        assert hello["you"] is None
        assert hello["seed"] == 11

        winner = None
        for _ in range(2000):  # generous cap; random games end well before this
            msg = ws.receive_json()
            if msg["type"] == "game_over":
                winner = msg["winner"]
                break
        assert winner in ("crimson", "azure")

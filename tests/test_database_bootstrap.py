from src.databases.bootstrap import close_shared_data_clients, initialize_shared_data_clients


def test_initialize_shared_data_clients_prewarms_milvus(monkeypatch):
    calls: list[str] = []

    monkeypatch.setattr(
        "src.databases.bootstrap.MilvusDB.get_client",
        lambda: calls.append("milvus"),
    )

    initialize_shared_data_clients()

    assert calls == ["milvus"]


def test_close_shared_data_clients_closes_milvus(monkeypatch):
    calls: list[str] = []

    monkeypatch.setattr(
        "src.databases.bootstrap.MilvusDB.close",
        lambda: calls.append("milvus"),
    )

    close_shared_data_clients()

    assert calls == ["milvus"]

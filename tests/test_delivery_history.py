from src.storage.manager import StorageManager


def test_delivery_history_persists_and_is_language_specific(tmp_path):
    storage = StorageManager(str(tmp_path))
    assert storage.delivered_urls("en") == set()
    storage.mark_delivered("en", ["https://example.com/a"])
    storage.mark_delivered("en", ["https://example.com/a", "https://example.com/b"])
    reopened = StorageManager(str(tmp_path))
    assert reopened.delivered_urls("en") == {"https://example.com/a", "https://example.com/b"}
    assert reopened.delivered_urls("vi") == set()

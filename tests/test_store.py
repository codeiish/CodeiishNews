from datetime import timedelta

from app.store import SentStore
from tests.helpers import NOW, item


def test_each_chat_has_its_own_memory_that_survives_restart(tmp_path):
    path = tmp_path / "data" / "news.db"
    SentStore(path).mark_sent(1, [item(1)], NOW)
    assert SentStore(path).sent_keys(1, NOW) == set(item(1).keys)
    assert SentStore(path).sent_keys(2, NOW) == frozenset()


def test_marking_twice_is_fine_and_old_rows_go_away(tmp_path):
    store = SentStore(tmp_path / "n.db")
    store.mark_sent(1, [item(1)], NOW)
    store.mark_sent(1, [item(1)], NOW)
    store.mark_sent(1, [item(2)], NOW + timedelta(days=31))
    assert store.sent_keys(1, NOW + timedelta(days=31)) == set(item(2).keys)


def test_a_weekly_title_is_new_again_after_a_few_days_but_its_address_is_not(tmp_path):
    store = SentStore(tmp_path / "n.db")
    store.mark_sent(1, [item(1)], NOW)
    assert store.sent_keys(1, NOW + timedelta(days=7)) == {item(1).keys[0]}


def test_title_without_letters_does_not_match_others():
    assert len(item(1, title="???").keys) == 1

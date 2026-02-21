"""Tests for core.event_bus module."""

from dataclasses import dataclass

from wintermux.core.event_bus import EventBus


@dataclass
class FakeEvent:
    value: int


@dataclass
class OtherEvent:
    name: str


class TestEventBus:
    def test_subscribe_and_publish(self):
        bus = EventBus()
        received = []
        bus.subscribe(FakeEvent, lambda e: received.append(e.value))
        bus.publish(FakeEvent(value=42))
        assert received == [42]

    def test_no_cross_type_dispatch(self):
        bus = EventBus()
        received = []
        bus.subscribe(FakeEvent, lambda e: received.append(e))
        bus.publish(OtherEvent(name="x"))
        assert received == []

    def test_multiple_handlers(self):
        bus = EventBus()
        a, b = [], []
        bus.subscribe(FakeEvent, lambda e: a.append(e.value))
        bus.subscribe(FakeEvent, lambda e: b.append(e.value))
        bus.publish(FakeEvent(value=1))
        assert a == [1]
        assert b == [1]

    def test_handler_deduplication(self):
        bus = EventBus()
        received = []

        def handler(e):
            received.append(e.value)

        bus.subscribe(FakeEvent, handler)
        bus.subscribe(FakeEvent, handler)  # duplicate
        bus.publish(FakeEvent(value=5))
        assert received == [5]  # only once

    def test_unsubscribe(self):
        bus = EventBus()
        received = []

        def handler(e):
            received.append(e.value)

        bus.subscribe(FakeEvent, handler)
        bus.unsubscribe(FakeEvent, handler)
        bus.publish(FakeEvent(value=99))
        assert received == []

    def test_unsubscribe_nonexistent(self):
        bus = EventBus()
        # Should not raise
        bus.unsubscribe(FakeEvent, lambda e: None)

    def test_unsubscribe_cleans_empty_lists(self):
        bus = EventBus()

        def handler(e):
            pass

        bus.subscribe(FakeEvent, handler)
        bus.unsubscribe(FakeEvent, handler)
        assert FakeEvent not in bus._handlers

    def test_publish_with_no_subscribers(self):
        bus = EventBus()
        # Should not raise
        bus.publish(FakeEvent(value=0))

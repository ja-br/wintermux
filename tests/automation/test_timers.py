"""Tests for TimerScheduler."""

import asyncio

import pytest

from wintermux.automation.models import TimerDef
from wintermux.automation.timers import TimerScheduler


class TestTimerLifecycle:
    def test_load_and_list(self):
        fired = []
        sched = TimerScheduler(on_fire=lambda t: fired.append(t.name))
        sched.load([
            TimerDef(name="a", interval_seconds=10.0),
            TimerDef(name="b", interval_seconds=20.0),
        ])
        assert len(sched.timers) == 2

    def test_add_timer(self):
        sched = TimerScheduler(on_fire=lambda t: None)
        sched.add(TimerDef(name="x", interval_seconds=5.0))
        assert len(sched.timers) == 1

    def test_remove_timer(self):
        sched = TimerScheduler(on_fire=lambda t: None)
        sched.load([TimerDef(name="x", interval_seconds=5.0)])
        assert sched.remove("x") is True
        assert len(sched.timers) == 0

    def test_remove_not_found(self):
        sched = TimerScheduler(on_fire=lambda t: None)
        assert sched.remove("nope") is False

    def test_enable_timer(self):
        sched = TimerScheduler(on_fire=lambda t: None)
        sched.load([TimerDef(name="x", interval_seconds=5.0, enabled=False)])
        assert sched.enable("x", True) is True
        assert sched.timers[0].enabled is True

    def test_enable_not_found(self):
        sched = TimerScheduler(on_fire=lambda t: None)
        assert sched.enable("nope", True) is False

    def test_group_enable_disable(self):
        sched = TimerScheduler(on_fire=lambda t: None)
        sched.load([
            TimerDef(name="a", interval_seconds=5.0, group="combat"),
            TimerDef(name="b", interval_seconds=5.0, group="combat"),
            TimerDef(name="c", interval_seconds=5.0, group="social"),
        ])
        sched.enable_group("combat", False)
        assert sched.timers[0].enabled is False
        assert sched.timers[1].enabled is False
        assert sched.timers[2].enabled is True

    def test_config_timers(self):
        sched = TimerScheduler(on_fire=lambda t: None)
        sched.load([
            TimerDef(name="cfg", interval_seconds=5.0, origin="config"),
            TimerDef(name="scr", interval_seconds=5.0, origin="script"),
        ])
        assert len(sched.config_timers()) == 1


class TestActiveWhenDisconnected:
    def test_survives_stop_all_disconnecting(self):
        """Timer with active_when_disconnected=True stays running on disconnect."""
        sched = TimerScheduler(on_fire=lambda t: None)
        sched.load([
            TimerDef(name="persist", interval_seconds=5.0, active_when_disconnected=True),
            TimerDef(name="normal", interval_seconds=5.0),
        ])
        # Manually add handles to simulate running timers
        import asyncio
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            # No loop — simulate handles directly
            class FakeHandle:
                cancelled = False
                def cancel(self):
                    self.cancelled = True
            h1 = FakeHandle()
            h2 = FakeHandle()
            sched._handles["persist"] = h1
            sched._handles["normal"] = h2

            sched.stop_all(disconnecting=True)

            assert not h1.cancelled  # persist survives
            assert h2.cancelled  # normal stopped
            assert "persist" in sched._handles
            assert "normal" not in sched._handles

    def test_stop_all_without_disconnecting_stops_all(self):
        """stop_all() without disconnecting flag stops everything."""
        sched = TimerScheduler(on_fire=lambda t: None)
        sched.load([
            TimerDef(name="persist", interval_seconds=5.0, active_when_disconnected=True),
        ])
        class FakeHandle:
            cancelled = False
            def cancel(self):
                self.cancelled = True
        h = FakeHandle()
        sched._handles["persist"] = h

        sched.stop_all()  # no disconnecting flag

        assert h.cancelled
        assert len(sched._handles) == 0


class TestTimerFiring:
    @pytest.mark.asyncio
    async def test_timer_fires_after_interval(self):
        fired = []
        sched = TimerScheduler(on_fire=lambda t: fired.append(t.name))
        sched.load([TimerDef(name="fast", interval_seconds=0.01)])
        sched.start_all()
        await asyncio.sleep(0.05)
        sched.stop_all()
        assert "fast" in fired

    @pytest.mark.asyncio
    async def test_one_shot_disables_after_fire(self):
        fired = []
        sched = TimerScheduler(on_fire=lambda t: fired.append(t.name))
        sched.load([TimerDef(name="once", interval_seconds=0.01, one_shot=True)])
        sched.start_all()
        await asyncio.sleep(0.05)
        sched.stop_all()
        assert "once" in fired
        assert sched.timers[0].enabled is False

    @pytest.mark.asyncio
    async def test_stop_all_cancels(self):
        fired = []
        sched = TimerScheduler(on_fire=lambda t: fired.append(t.name))
        sched.load([TimerDef(name="x", interval_seconds=1.0)])
        sched.start_all()
        sched.stop_all()
        await asyncio.sleep(0.05)
        assert fired == []

    @pytest.mark.asyncio
    async def test_reset_all(self):
        fired = []
        sched = TimerScheduler(on_fire=lambda t: fired.append(t.name))
        sched.load([TimerDef(name="x", interval_seconds=0.01)])
        sched.start_all()
        await asyncio.sleep(0.03)
        sched.reset_all()
        # Should have fired at least once before reset
        count_before = len(fired)
        assert count_before >= 1
        await asyncio.sleep(0.03)
        sched.stop_all()
        # And fired again after reset
        assert len(fired) > count_before

    @pytest.mark.asyncio
    async def test_disabled_timer_not_started(self):
        fired = []
        sched = TimerScheduler(on_fire=lambda t: fired.append(t.name))
        sched.load([TimerDef(name="off", interval_seconds=0.01, enabled=False)])
        sched.start_all()
        await asyncio.sleep(0.05)
        sched.stop_all()
        assert fired == []

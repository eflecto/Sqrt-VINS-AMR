"""Safety and motion semantics tests; no ROS or hardware needed."""
from dataclasses import replace
import math

import pytest

from sirius_motors.control import ControlConfig, DriveController


def channels(forward=992, turn=992, enable=1811):
    values = [992] * 16
    values[0], values[2], values[4] = turn, forward, enable
    return values


def update(controller, values=None, at=0.0, **overrides):
    kwargs = dict(channels=channels() if values is None else values, valid=True,
                  channels_fresh=True, uplink_quality=100, received_at=at,
                  source_fresh=True)
    kwargs.update(overrides)
    controller.update(**kwargs)


def armed(**parameters):
    parameters.setdefault('enable_channel', 5)
    controller = DriveController(ControlConfig(**parameters))
    update(controller)
    assert controller.step(0.0) == (0, 0, 'ready')
    return controller


@pytest.mark.parametrize('forward,turn,expected', [
    (1811, 992, (1000, 1000, 'straight')),
    (172, 992, (-1000, -1000, 'straight')),
    (992, 1811, (1000, -1000, 'turn')),
    (992, 172, (-1000, 1000, 'turn')),
    (1811, 1811, (1000, 200, 'arc')),
    (1811, 172, (200, 1000, 'arc')),
    (172, 1811, (-200, -1000, 'arc')),
    (172, 172, (-1000, -200, 'arc')),
])
def test_straight_arc_and_pivot(forward, turn, expected):
    controller = armed()
    update(controller, channels(forward, turn), at=0.02)
    assert controller.step(0.02) == expected


def test_steering_sweep_with_steady_throttle():
    controller = armed()
    results = []
    for tick, steer in enumerate((992, 1100, 1400, 1811, 1400, 1100, 992), 1):
        now = tick * 0.02
        update(controller, channels(1400, steer), at=now)
        left, right, _ = controller.step(now)
        assert 0 < right <= left <= 1000
        results.append((left, right))
    assert results == results[::-1]
    assert all(a[0] < b[0] and a[1] > b[1] for a, b in zip(results[:3], results[1:4]))


def test_mixed_commands_respect_custom_limits():
    for forward_limit, turn_limit, expected in (
        (0, 1000, (0, 0, 'ready')),
        (150, 0, (150, 150, 'straight')),
        (150, 10, (150, 131, 'arc')),
    ):
        controller = armed(max_forward_command=forward_limit, max_turn_command=turn_limit)
        update(controller, channels(1811, 1811), at=0.02)
        assert controller.step(0.02) == expected


def test_no_movement_before_neutral_and_after_uart_recovery():
    controller = DriveController(ControlConfig())
    update(controller, channels(forward=1811))
    assert controller.step(0.0) == (0, 0, 'neutral_required')
    update(controller, at=0.02)
    assert controller.step(0.02) == (0, 0, 'ready')
    update(controller, channels(forward=1811), at=0.04)
    assert controller.step(0.04)[0] == 1000
    assert controller.step(0.05, ports_ready=False) == (0, 0, 'uart_unavailable')
    assert controller.step(0.06) == (0, 0, 'neutral_required')
    update(controller, at=0.07)
    assert controller.step(0.07) == (0, 0, 'ready')


def test_explicit_disarm_requires_neutral():
    controller = armed()
    update(controller, channels(forward=1811), at=0.01)
    assert controller.step(0.01)[0] == 1000
    controller.disarm('write_failure')
    assert controller.step(0.02) == (0, 0, 'neutral_required')


@pytest.mark.parametrize('overrides,reason', [
    ({'valid': False}, 'invalid_rc'),
    ({'channels_fresh': False}, 'invalid_rc'),
    ({'uplink_quality': 0}, 'invalid_link_quality'),
    ({'uplink_quality': -1}, 'invalid_link_quality'),
    ({'uplink_quality': 101}, 'invalid_link_quality'),
    ({'source_fresh': False}, 'stale_source'),
    ({'received_at': math.nan}, 'invalid_clock'),
    ({'channels': [992] * 15}, 'invalid_channels'),
    ({'channels': [992] * 17}, 'invalid_channels'),
    ({'channels': None}, 'invalid_channels'),
    ({'channels': [2048] * 16}, 'invalid_channels'),
    ({'channels': [-1] * 16}, 'invalid_channels'),
    ({'channels': [992.0] * 16}, 'invalid_channels'),
])
def test_bad_rc_stops_and_requires_neutral_on_recovery(overrides, reason):
    controller = armed()
    update(controller, channels(forward=1811), at=0.01)
    assert controller.step(0.01)[0] == 1000
    update(controller, channels(forward=1811), at=0.02, **overrides)
    assert controller.step(0.02) == (0, 0, reason)
    update(controller, channels(forward=1811), at=0.03)
    assert controller.step(0.03) == (0, 0, 'neutral_required')


def test_invalid_frame_between_timer_ticks_still_disarms():
    controller = armed()
    update(controller, channels(forward=1811), at=0.01)
    controller.step(0.01)
    update(controller, at=0.02, valid=False)
    update(controller, channels(forward=1811), at=0.03)
    assert controller.step(0.03) == (0, 0, 'neutral_required')


def test_local_receive_timeout_with_healthy_timer():
    controller = armed()
    update(controller, channels(forward=1811), at=0.01)
    for now in (0.05, 0.10, 0.15, 0.20, 0.25):
        assert controller.step(now)[0] == 1000
    assert controller.step(0.27) == (0, 0, 'rc_timeout')
    update(controller, channels(forward=1811), at=0.28)
    assert controller.step(0.28) == (0, 0, 'neutral_required')


def test_timer_gap_even_if_a_new_rc_sample_has_arrived():
    controller = armed()
    update(controller, channels(forward=1811), at=1.0)
    assert controller.step(1.0) == (0, 0, 'timer_gap')
    assert controller.step(1.01) == (0, 0, 'neutral_required')


def test_backward_clock_and_future_receipt():
    controller = armed()
    assert controller.step(-0.01) == (0, 0, 'clock_jump')
    update(controller, at=0.02)
    assert controller.step(0.0) == (0, 0, 'clock_jump')


def test_no_data_and_invalid_clock():
    controller = DriveController(ControlConfig())
    assert controller.step(0.0) == (0, 0, 'no_rc')
    assert controller.step(math.inf) == (0, 0, 'invalid_clock')


def test_enable_switch_disarms_without_automatic_restart():
    controller = armed()
    update(controller, channels(forward=1811, enable=172), at=0.02)
    assert controller.step(0.02) == (0, 0, 'disabled')
    update(controller, channels(forward=1811), at=0.03)
    assert controller.step(0.03) == (0, 0, 'neutral_required')


def test_optional_enable_switch_and_independent_axis_signs():
    controller = armed(enable_channel=0, forward_sign=-1, turn_sign=-1)
    update(controller, channels(forward=1811, enable=0), at=0.02)
    assert controller.step(0.02) == (-1000, -1000, 'straight')
    update(controller, channels(turn=1811, enable=0), at=0.03)
    assert controller.step(0.03) == (-1000, 1000, 'turn')


def test_deadband_and_rescaled_linear_response():
    controller = armed(deadband=0.1, max_forward_command=1000)
    update(controller, channels(forward=1073, turn=911), at=0.01)
    assert controller.step(0.01) == (0, 0, 'ready')
    update(controller, channels(forward=1442), at=0.02)
    expected = round(((1442 - 992) / (1811 - 992) - 0.1) / 0.9 * 1000)
    assert controller.step(0.02) == (expected, expected, 'straight')


@pytest.mark.parametrize('value,expected', [(0, -1000), (2047, 1000)])
def test_legal_crsf_extremes_are_clamped_to_command_limit(value, expected):
    controller = armed(max_forward_command=1000)
    update(controller, channels(forward=value), at=0.02)
    assert controller.step(0.02) == (expected, expected, 'straight')


@pytest.mark.parametrize('changes', [
    {'forward_channel': 0}, {'turn_channel': 17}, {'enable_channel': -1},
    {'turn_channel': 3}, {'enable_channel': 3}, {'forward_channel': True},
    {'rc_min': 992}, {'rc_center': 1811}, {'rc_max': 2048},
    {'enable_threshold': -1}, {'enable_threshold': 2048},
    {'deadband': 1.0}, {'deadband': -0.1}, {'deadband': math.nan},
    {'rc_timeout_sec': 0}, {'rc_timeout_sec': math.inf},
    {'max_forward_command': 1001}, {'max_turn_command': -1},
    {'arc_min_inner_ratio': 0}, {'arc_min_inner_ratio': 1.1}, {'arc_min_inner_ratio': math.nan},
    {'max_turn_command': 1.5}, {'forward_sign': 0}, {'turn_sign': True},
])
def test_configuration_rejects_unsafe_or_ambiguous_values(changes):
    with pytest.raises(ValueError):
        replace(ControlConfig(), **changes)

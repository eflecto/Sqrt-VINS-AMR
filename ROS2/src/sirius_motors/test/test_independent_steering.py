import pytest
from sirius_motors.control import ControlConfig, DriveController


def command(n, forward=992, turn=992, at=.02):
    rc = [992] * 16
    rc[2], rc[0] = forward, turn
    n.update(rc, True, True, 100, at)
    return n.step(at)


def controller(**kwargs):
    n = DriveController(ControlConfig(independent_steering=True, **kwargs))
    assert command(n, at=0.) == (0, 0, 'ready')
    return n


@pytest.mark.parametrize('forward,turn,expected', [
    (1811, 992, (1000, 1000, 'straight')),
    (172, 992, (-1000, -1000, 'straight')),
    (992, 1811, (1000, -1000, 'turn')),
    (992, 172, (-1000, 1000, 'turn')),
    (1811, 1811, (1000, 0, 'arc')),
    (1811, 172, (0, 1000, 'arc')),
    (172, 1811, (0, -1000, 'arc')),
    (172, 172, (-1000, 0, 'arc')),
])
def test_full_stick_commands(forward, turn, expected):
    assert command(controller(), forward, turn) == expected


def test_small_throttle_does_not_remove_pivot_authority():
    # Just outside the forward deadband: retain almost full pivot commands.
    left, right, _ = command(controller(), 1059, 1811)
    assert left == 1000 and right < -990
    left, right, _ = command(controller(), 1200, 1811)
    assert left == 1000 and right < -600


def test_limits_hold_in_every_quadrant():
    for forward in (0, 172, 600, 992, 1200, 1811, 2047):
        for turn in (0, 172, 600, 992, 1200, 1811, 2047):
            left, right, _ = command(controller(max_forward_command=300,
                                                max_turn_command=150), forward, turn)
            assert -300 <= left <= 300 and -300 <= right <= 300


def test_neutral_and_fault_interlocks_still_apply():
    n = DriveController(ControlConfig(independent_steering=True))
    assert command(n, 1200, 1811, 0.) == (0, 0, 'neutral_required')
    assert command(n, at=.02) == (0, 0, 'ready')
    assert command(n, 1200, 1811, .04)[1] < 0
    assert n.step(.05, ports_ready=False) == (0, 0, 'uart_unavailable')
    assert command(n, 1200, 1811, .06) == (0, 0, 'neutral_required')
    command(n, at=.08)
    command(n, 1200, 1811, .10)
    for at in (.15, .20, .25, .30):
        n.step(at)
    assert n.step(.36) == (0, 0, 'rc_timeout')


def test_zero_limits_disable_output():
    assert command(controller(max_forward_command=0, max_turn_command=0),
                   1811, 1811) == (0, 0, 'ready')


def test_saturating_one_side_preserves_the_other_command():
    cfg = dict(rc_max=1992, deadband=0)
    assert command(controller(**cfg), 1792, 1592) == (1000, 200, 'arc')

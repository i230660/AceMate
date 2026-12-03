"""Stage 5: smoothing + hysteresis + 30 s timer (FR-4.4).

Feed one classifier output per time window. A nudge fires only after the
smoothed signal has stayed in the disengaged state for `nudge_after_s`
continuous seconds, so a single look-away cannot trigger it.
"""
import math


class NudgeMachine:
    def __init__(self, tau_s=3.0, enter=0.6, exit=0.4, nudge_after_s=30.0, cooldown_s=60.0):
        assert exit < enter
        self.tau_s, self.enter, self.exit = tau_s, enter, exit
        self.nudge_after_s, self.cooldown_s = nudge_after_s, cooldown_s
        self.reset()

    def reset(self):
        self.smoothed = 0.0        # EMA of p(disengaged)
        self.disengaged = False    # hysteresis state
        self.timer_s = 0.0         # continuous time in the disengaged state
        self.cooldown_left_s = 0.0

    def update(self, p_disengaged, dt_s):
        """p_disengaged in [0,1] (a hard 0/1 label also works), dt_s = seconds
        since the previous update. Returns True on the update a nudge fires."""
        self.smoothed += (1 - math.exp(-dt_s / self.tau_s)) * (p_disengaged - self.smoothed)
        if self.disengaged and self.smoothed <= self.exit:
            self.disengaged = False
        elif not self.disengaged and self.smoothed >= self.enter:
            self.disengaged = True

        self.cooldown_left_s = max(0.0, self.cooldown_left_s - dt_s)
        self.timer_s = self.timer_s + dt_s if self.disengaged else 0.0
        if self.timer_s >= self.nudge_after_s and self.cooldown_left_s == 0.0:
            self.timer_s = 0.0
            self.cooldown_left_s = self.cooldown_s
            return True
        return False

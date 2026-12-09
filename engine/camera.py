"""Critically damped orbit camera and 6-DOF free-fly controls.

The camera is pure Python and can be unit tested without a window.  Spring
steps use the closed-form critically damped solution, so a focus change never
overshoots its target, whatever the frame rate.
"""
from __future__ import annotations

import math

from engine import mathutil as m


def _crit_step(x, v, goal, omega, dt):
    """One exact critically damped spring step (no overshoot for v=0)."""
    d = x - goal
    decay = math.exp(-omega * dt)
    return (goal + (d + (v + omega * d) * dt) * decay,
            (v - omega * (v + omega * d) * dt) * decay)


class Camera:
    """An orbit camera with damped transitions and a free-fly mode."""

    def __init__(self, fov=55.0, omega=5.5):
        self.fov = float(fov)
        self.omega = float(omega)
        # Orrery state
        self.target = (0.0, 0.0, 0.0)
        self.target_goal = (0.0, 0.0, 0.0)
        self.target_vel = [0.0, 0.0, 0.0]
        self.yaw = 0.55
        self.yaw_goal = 0.55
        self.yaw_vel = 0.0
        self.pitch = 0.38
        self.pitch_goal = 0.38
        self.pitch_vel = 0.0
        self.distance = 3.0
        self.distance_goal = 3.0
        self.distance_vel = 0.0
        self.min_distance = 1e-6
        self.max_distance = 4000.0
        # Free-fly state
        self.free_fly = False
        self.fly_pos = (0.0, 0.0, 3.0)
        self.fly_yaw = 0.55
        self.fly_pitch = -0.38
        self.fly_roll = 0.0
        self.speed_multiplier = 1.0
        self.speed_base = 1.0
        self._saved = None

    # -- orbit helpers ---------------------------------------------------
    def focus(self, target, distance=None):
        self.target_goal = tuple(float(c) for c in target)
        if distance is not None:
            self.distance_goal = m.clamp(float(distance), self.min_distance, self.max_distance)
            self.distance_vel = 0.0
        for axis in range(3):
            self.target_vel[axis] = 0.0

    def track(self, target):
        """Follow a moving body without resetting spring velocity."""
        self.target_goal = tuple(float(c) for c in target)

    def reset_view(self, yaw=0.55, pitch=0.38, distance=3.0):
        self.yaw_goal = yaw
        self.pitch_goal = m.clamp(pitch, -1.45, 1.45)
        self.distance_goal = m.clamp(distance, self.min_distance, self.max_distance)
        self.yaw_vel = self.pitch_vel = self.distance_vel = 0.0

    def orbit(self, dx, dy):
        self.yaw_goal += dx * 0.009
        self.pitch_goal = m.clamp(self.pitch_goal + dy * 0.009, -1.45, 1.45)

    def zoom(self, factor):
        self.distance_goal = m.clamp(self.distance_goal * float(factor),
                                     self.min_distance, self.max_distance)

    def set_limits(self, near, far):
        self.min_distance = max(float(near), 1e-9)
        self.max_distance = max(float(far), self.min_distance * 10)

    # -- simulation ------------------------------------------------------
    def update(self, dt):
        dt = m.clamp(float(dt), 0.0, 0.1)
        if dt <= 0 or self.free_fly:
            return
        target = list(self.target)
        for axis in range(3):
            goal = self.target_goal[axis]
            target[axis], self.target_vel[axis] = _crit_step(
                target[axis], self.target_vel[axis], goal, self.omega, dt)
        self.target = tuple(target)
        self.yaw, self.yaw_vel = _crit_step(self.yaw, self.yaw_vel, self.yaw_goal, self.omega, dt)
        self.pitch, self.pitch_vel = _crit_step(self.pitch, self.pitch_vel,
                                                self.pitch_goal, self.omega, dt)
        self.distance, self.distance_vel = _crit_step(
            self.distance, self.distance_vel, self.distance_goal, self.omega * 1.15, dt)

    # -- transforms ------------------------------------------------------
    @property
    def offset(self):
        cp = math.cos(self.pitch)
        return (cp * math.sin(self.yaw) * self.distance,
                math.sin(self.pitch) * self.distance,
                cp * math.cos(self.yaw) * self.distance)

    @property
    def position(self):
        if self.free_fly:
            return self.fly_pos
        return m.add(self.target, self.offset)

    @property
    def forward(self):
        if self.free_fly:
            return m.camera_basis(self.fly_yaw, self.fly_pitch, self.fly_roll)[0]
        return m.normalize(m.sub(self.target, self.position))

    def basis(self):
        if self.free_fly:
            return m.camera_basis(self.fly_yaw, self.fly_pitch, self.fly_roll)
        # Keep the horizon level; roll is only used in free flight.
        forward = m.normalize(m.sub(self.target, self.position))
        right = m.normalize(m.cross(forward, (0.0, 1.0, 0.0)))
        up = m.normalize(m.cross(right, forward))
        return forward, right, up

    def view(self):
        forward, _, up = self.basis()
        eye = self.position
        return m.look_at(eye, m.add(eye, forward), up)

    def projection(self, aspect, near=1e-4, far=1e6):
        return m.perspective(self.fov, aspect, near, far)

    def distance_to(self, point):
        return m.length(m.sub(self.position, point))

    # -- free flight -----------------------------------------------------
    def set_free_fly(self, enabled):
        enabled = bool(enabled)
        if enabled == self.free_fly:
            return
        if enabled:
            self.fly_pos = self.position
            self.fly_yaw = self.yaw + math.pi
            self.fly_pitch = -self.pitch
            self.fly_roll = 0.0
            self.free_fly = True
        else:
            forward = self.forward
            keep = m.clamp(self.distance, 0.5, 50.0)
            self.target_goal = m.add(self.fly_pos, m.mul(forward, keep))
            self.target = self.target_goal
            self.yaw_goal = self.fly_yaw - math.pi
            self.pitch_goal = -self.fly_pitch
            self.yaw = self.yaw_goal
            self.pitch = m.clamp(self.pitch_goal, -1.45, 1.45)
            self.distance_goal = keep
            self.distance = keep
            self.yaw_vel = self.pitch_vel = self.distance_vel = 0.0
            self.target_vel = [0.0, 0.0, 0.0]
            self.free_fly = False

    def fly_step(self, dt, keys, look=(0.0, 0.0), wheel=0.0, nearest=1.0):
        """Move in free flight.  Speed grows with the logarithmic nearest distance."""
        if not self.free_fly:
            return
        dt = m.clamp(float(dt), 0.0, 0.1)
        if wheel:
            self.speed_multiplier = m.clamp(self.speed_multiplier * (1.18 ** float(wheel)), 0.02, 400.0)
        self.fly_yaw += look[0] * 0.0045
        self.fly_pitch = m.clamp(self.fly_pitch - look[1] * 0.0045, -1.5, 1.5)
        forward, right, up = m.camera_basis(self.fly_yaw, self.fly_pitch, self.fly_roll)
        nearest = max(float(nearest), 1e-6)
        base = 0.16 * self.speed_base * (1.0 + math.log1p(nearest * 12.0))
        speed = base * self.speed_multiplier * (4.0 if "shift" in keys else 1.0)
        move = [0.0, 0.0, 0.0]
        for key, vector in (("w", forward), ("s", m.mul(forward, -1)),
                            ("d", right), ("a", m.mul(right, -1))):
            if key in keys:
                for i in range(3):
                    move[i] += vector[i]
        if any(move):
            step = m.mul(m.normalize(move), speed * dt)
            self.fly_pos = m.add(self.fly_pos, step)
        if "q" in keys:
            self.fly_roll -= 0.9 * dt
        if "e" in keys:
            self.fly_roll += 0.9 * dt

    def fly_speed(self, nearest):
        nearest = max(float(nearest), 1e-6)
        return 0.16 * self.speed_base * (1.0 + math.log1p(nearest * 12.0)) * self.speed_multiplier

    def roll_to(self, angle):
        """Set free-flight roll, used by tests and Q/E arcs."""
        self.fly_roll = float(angle)

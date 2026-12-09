"""Vector and 4x4 matrix helpers (column-major, OpenGL convention)."""
from __future__ import annotations

import math


# -- vectors ---------------------------------------------------------------
def vec3(x=0.0, y=0.0, z=0.0):
    return (float(x), float(y), float(z))


def add(a, b):
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def mul(a, s):
    return (a[0] * s, a[1] * s, a[2] * s)


def dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def cross(a, b):
    return (a[1] * b[2] - a[2] * b[1],
            a[2] * b[0] - a[0] * b[2],
            a[0] * b[1] - a[1] * b[0])


def length(a):
    return math.sqrt(dot(a, a))


def normalize(a, fallback=(0.0, 0.0, 1.0)):
    n = length(a)
    if n < 1e-12:
        return fallback
    return (a[0] / n, a[1] / n, a[2] / n)


def lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t,
            a[1] + (b[1] - a[1]) * t,
            a[2] + (b[2] - a[2]) * t)


def clamp(value, low, high):
    return low if value < low else high if value > high else value


def smoothstep(edge0, edge1, x):
    t = clamp((x - edge0) / (edge1 - edge0) if edge1 != edge0 else 0.0, 0.0, 1.0)
    return t * t * (3 - 2 * t)


# -- matrices --------------------------------------------------------------
def identity():
    return (1.0, 0.0, 0.0, 0.0,
            0.0, 1.0, 0.0, 0.0,
            0.0, 0.0, 1.0, 0.0,
            0.0, 0.0, 0.0, 1.0)


def multiply(a, b):
    """Matrix product a*b in column-major layout."""
    out = [0.0] * 16
    for col in range(4):
        for row in range(4):
            out[col * 4 + row] = sum(a[k * 4 + row] * b[col * 4 + k] for k in range(4))
    return tuple(out)


def translation(x, y=None, z=None):
    if y is None:
        x, y, z = x
    return (1.0, 0.0, 0.0, 0.0,
            0.0, 1.0, 0.0, 0.0,
            0.0, 0.0, 1.0, 0.0,
            float(x), float(y), float(z), 1.0)


def scaling(x, y=None, z=None):
    if y is None:
        if isinstance(x, (tuple, list)):
            x, y, z = x
        else:
            y = z = x
    return (float(x), 0.0, 0.0, 0.0,
            0.0, float(y), 0.0, 0.0,
            0.0, 0.0, float(z), 0.0,
            0.0, 0.0, 0.0, 1.0)


def rotation_x(angle):
    c, s = math.cos(angle), math.sin(angle)
    return (1, 0, 0, 0,
            0, c, s, 0,
            0, -s, c, 0,
            0, 0, 0, 1)


def rotation_y(angle):
    c, s = math.cos(angle), math.sin(angle)
    return (c, 0, -s, 0,
            0, 1, 0, 0,
            s, 0, c, 0,
            0, 0, 0, 1)


def rotation_z(angle):
    c, s = math.cos(angle), math.sin(angle)
    return (c, s, 0, 0,
            -s, c, 0, 0,
            0, 0, 1, 0,
            0, 0, 0, 1)


def transform_point(m, v):
    x, y, z = v
    return (m[0] * x + m[4] * y + m[8] * z + m[12],
            m[1] * x + m[5] * y + m[9] * z + m[13],
            m[2] * x + m[6] * y + m[10] * z + m[14])


def transform_vec4(m, v):
    """Transform a 4-component point or vector (default w=1)."""
    x, y, z, w = (tuple(v) + (1.0,))[:4] if len(v) < 4 else tuple(v)[:4]
    return (m[0] * x + m[4] * y + m[8] * z + m[12] * w,
            m[1] * x + m[5] * y + m[9] * z + m[13] * w,
            m[2] * x + m[6] * y + m[10] * z + m[14] * w,
            m[3] * x + m[7] * y + m[11] * z + m[15] * w)


def transform_dir(m, v):
    x, y, z = v
    return (m[0] * x + m[4] * y + m[8] * z,
            m[1] * x + m[5] * y + m[9] * z,
            m[2] * x + m[6] * y + m[10] * z)


def look_at(eye, target, up=(0.0, 1.0, 0.0)):
    f = normalize(sub(target, eye))
    s = normalize(cross(f, up), (1.0, 0.0, 0.0))
    u = cross(s, f)
    return (s[0], u[0], -f[0], 0.0,
            s[1], u[1], -f[1], 0.0,
            s[2], u[2], -f[2], 0.0,
            -dot(s, eye), -dot(u, eye), dot(f, eye), 1.0)


def perspective(fov_y_deg, aspect, near, far):
    f = 1.0 / math.tan(math.radians(fov_y_deg) / 2.0)
    aspect = max(aspect, 1e-6)
    return (f / aspect, 0.0, 0.0, 0.0,
            0.0, f, 0.0, 0.0,
            0.0, 0.0, (far + near) / (near - far), -1.0,
            0.0, 0.0, (2 * far * near) / (near - far), 0.0)


def perspective_inverse(fov_y_deg, aspect, near, far):
    """Inverse of :func:`perspective`, used by full-screen ray shaders."""
    f = 1.0 / math.tan(math.radians(fov_y_deg) / 2.0)
    aspect = max(aspect, 1e-6)
    return (aspect / f, 0.0, 0.0, 0.0,
            0.0, 1.0 / f, 0.0, 0.0,
            0.0, 0.0, 0.0, (near - far) / (2 * far * near),
            0.0, 0.0, -1.0, (far + near) / (2 * far * near))


def camera_basis(yaw, pitch, roll=0.0):
    """Return (forward, right, up) for yaw around +Y, pitch, then roll."""
    cp = math.cos(pitch)
    forward = (cp * math.sin(yaw), math.sin(pitch), cp * math.cos(yaw))
    right = (math.cos(yaw), 0.0, -math.sin(yaw))
    up = cross(right, forward)
    if roll:
        c, s = math.cos(roll), math.sin(roll)
        right2 = add(mul(right, c), mul(up, s))
        up2 = add(mul(up, c), mul(right, -s))
        right, up = right2, up2
    return normalize(forward), normalize(right), normalize(up)


def view_rotation(yaw, pitch, roll=0.0):
    f, r, u = camera_basis(yaw, pitch, roll)
    return (r[0], u[0], -f[0], 0.0,
            r[1], u[1], -f[1], 0.0,
            r[2], u[2], -f[2], 0.0,
            0.0, 0.0, 0.0, 1.0)


def inverse_affine(m):
    """Inverse of an affine matrix with a general (possibly non-uniform) 3x3."""
    a, b, c = m[0], m[4], m[8]
    d, e, f = m[1], m[5], m[9]
    g, h, i = m[2], m[6], m[10]
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    if abs(det) < 1e-20:
        return identity()
    inv = 1.0 / det
    r00 = (e * i - f * h) * inv
    r01 = (c * h - b * i) * inv
    r02 = (b * f - c * e) * inv
    r10 = (f * g - d * i) * inv
    r11 = (a * i - c * g) * inv
    r12 = (c * d - a * f) * inv
    r20 = (d * h - e * g) * inv
    r21 = (b * g - a * h) * inv
    r22 = (a * e - b * d) * inv
    tx, ty, tz = m[12], m[13], m[14]
    return (r00, r10, r20, 0.0,
            r01, r11, r21, 0.0,
            r02, r12, r22, 0.0,
            -(r00 * tx + r01 * ty + r02 * tz),
            -(r10 * tx + r11 * ty + r12 * tz),
            -(r20 * tx + r21 * ty + r22 * tz), 1.0)


def normal_matrix(model):
    """Mat3 for normals as a 9-tuple; uniform scale keeps this simple."""
    sx = math.sqrt(model[0] ** 2 + model[1] ** 2 + model[2] ** 2) or 1.0
    sy = math.sqrt(model[4] ** 2 + model[5] ** 2 + model[6] ** 2) or 1.0
    sz = math.sqrt(model[8] ** 2 + model[9] ** 2 + model[10] ** 2) or 1.0
    return (model[0] / sx, model[1] / sx, model[2] / sx,
            model[4] / sy, model[5] / sy, model[6] / sy,
            model[8] / sz, model[9] / sz, model[10] / sz)

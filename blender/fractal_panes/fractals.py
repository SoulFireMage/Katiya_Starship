# SPDX-License-Identifier: GPL-3.0-or-later
"""The fractals. Each takes a point and returns three numbers about it:

    v      smooth colour coordinate
    line   distance to the nearest line of the design, in pattern units
    body   1 inside the solid shape, 0 outside

To add one: write it here, list it in DRAW, and give it a row in core.STYLES.

Blender unrolls every loop, so an iteration is a real cost: count the nodes inside.
There is no 'break' either. A point that has finished must hold still instead.
"""
import math

from .maths import (absolute, atan2, clamp, cos, dot, equal, floor, fract, high, length, less, ln, low, madd, mix,
                    more, node, pingpong, plug, power, repeat, sin, smoothstep, split, sqrt, turn, v, when, xyz, X)

FAR = 1e4       # squared radius at which a point has escaped


def _escape(kind):
    """z -> z^n + c and its folded cousins."""
    julia = kind in {"Julia", "Phoenix"}

    def draw(p, times, n, seed):
        x0, y0, _ = split(p)
        sx, sy, _ = split(seed)
        cx, cy = (sx, sy) if julia else (x0, y0)
        grow = 0.0 if julia else 1.0

        def square(x, y, x2, y2, _r2):
            if kind == "Tricorn":
                y = -y
            xy = x * y
            if kind == "Burning Ship":
                xy = absolute(xy)
            return x2 - y2 + cx, madd(xy, 2.0, 0.0 if kind == "Phoenix" else cy)

        def any_power(x, y, _x2, _y2, r2):
            if kind == "Burning Ship":
                x, y = absolute(x), absolute(y)
            angle = atan2(-y if kind == "Tricorn" else y, x) * n
            r = power(high(r2, 1e-20), n * 0.5)
            return madd(r, cos(angle), cx), madd(r, sin(angle), cy)

        def run(step, slope):
            # Two vectors carry everything, so that no number has a chain of its own through the
            # loop. Cycles would keep every link of such a chain, and run out of room.
            def body(z, w, last):
                x, y, count = split(z)
                dz, trap, _ = split(w)
                x2, y2 = x * x, y * y
                r2 = x2 + y2
                live = less(r2, FAR)
                nx, ny = step(x, y, x2, y2, r2)
                state = {}
                if kind == "Phoenix":
                    lx, ly, _ = split(last)
                    nx, ny = madd(lx, cy, nx), madd(ly, cy, ny)
                    state["last"] = mix(last, z, live)
                stretch = low(madd(dz, slope(r2), grow), 1e18)
                state.update(z=mix(z, xyz(nx, ny, count + 1.0), live), w=mix(w, xyz(stretch, low(trap, r2)), live))
                return state

            start = dict(z=xyz(x0, y0), w=(1.0, FAR, 0.0))
            if kind == "Phoenix":
                start["last"] = (0.0, 0.0, 0.0)
                return repeat(times, body, **start)
            return repeat(times, lambda **s: body(last=None, **s), **start)

        # Squaring needs no trigonometry, so it gets a path of its own.
        end = run(square, lambda r2: sqrt(r2) * 2.0)
        if kind != "Phoenix":
            end = when(equal(n, 2.0), end, run(any_power, lambda r2: power(high(r2, 1e-20), (n - 1.0) * 0.5) * n))

        x, y, count = split(end["z"])
        dz, trap, _ = split(end["w"])
        r2 = high(madd(x, x, y * y), 1e-12)
        body = less(r2, FAR)
        log_r = ln(r2) * 0.5
        rate = ln(2.0) if kind == "Phoenix" else ln(n)
        steps = count - ln(high(log_r, 1e-3) / math.log(100.0)) / rate
        outside = ln(1.0 + high(steps, 0.0)) * 0.45
        inside = sqrt(sqrt(trap))
        away = sqrt(r2) * log_r / high(dz, 1e-12)
        return mix(outside, inside, body), away * (1.0 - body), body

    return draw


def newton(p, times, n, seed):
    """Root-finding basins of z^n = 1."""
    n = high(floor(n + 0.5), 3.0)
    sx, sy, _ = split(seed)
    ax, ay = madd(sx, 0.5, 1.0), sy * 0.5

    def body(z):        # the count rides in z's third place; see _escape
        x, y, count = split(z)
        angle = atan2(y, x) * (1.0 - n)
        r = power(high(madd(x, x, y * y), 1e-9), (1.0 - n) * 0.5)
        # The step (z^n - 1) / (n z^(n-1)) is (z - z^(1-n)) / n.
        dx, dy = (x - r * cos(angle)) / n, (y - r * sin(angle)) / n
        move = xyz(ax * dx - ay * dy, ax * dy + ay * dx)
        size = high(length(move), 1e-9)
        # Fades from 1 to 0 as the point settles, so the count has no steps in it.
        settled = clamp(madd(ln(size), 1 / math.log(1000), 1.0))
        return dict(z=xyz(x, y, count + settled) - move)

    px, py, _ = split(p)
    x, y, count = split(repeat(times, body, z=xyz(px, py))["z"])
    turns = atan2(y, x) / math.tau * n + 0.5 + n
    root = f_mod(floor(turns), n)
    return madd(count, 0.06, root / n), power(math.e, high(count - 1.5, 0.0) * -0.5) * 0.35, less(f_mod(root, 2.0), 0.5)


def f_mod(a, b):
    return a - b * floor(madd(a, 1.0, 1e-4) / b)


def apollonian(p, times, _n, seed):
    """Circle packing by repeated inversion."""
    s = clamp(madd(split(seed)[0], 0.35, 1.15), 0.8, 1.9)

    def body(z, k, trap):
        z = madd(v('FRACTION', madd(z, (0.5,) * 3, (0.5, 0.5, 0.0))), (2.0,) * 3, (-1.0, -1.0, 0.0))
        r2 = high(dot(z, z), 1e-9)
        blow = s / r2
        return dict(z=z * blow, k=k * blow, trap=low(trap, r2))

    end = repeat(low(times, 12), body, z=p, k=1.0, trap=1e9)
    x, y, _ = split(end["z"])
    k, trap = end["k"], end["trap"]
    return (madd(sqrt(trap), 0.8, ln(k) * 0.06), low(absolute(x), absolute(y)) * 0.5 / k, less(trap, 0.12))


def hyperbolic(p, times, n, seed):
    """Regular {n, q} tiling of the Poincare disc; the outside is its mirror image."""
    n = clamp(floor(n + 0.5), 3.0, 12.0)
    # Hyperbolic only when (n-2)(q-2) > 4; push q up until it is.
    q = high(floor(split(seed)[0] + 0.5), floor(4.0 / (n - 2.0)) + 3.0)
    cq, sn = cos(math.pi / q), sin(math.pi / n)
    root = sqrt(high(cq * cq - sn * sn, 1e-6))
    centre, rad, half = xyz(cq / root, 0.0), sn / root, math.pi / n
    r2 = high(dot(p, p), 1e-9)
    invert = 1.0 / high(r2, 1.0)

    def from_edge(z):
        x, y, _ = split(z)
        angle = pingpong(atan2(y, x), half)
        r = length(z)
        away = xyz(r * cos(angle), r * sin(angle)) - centre
        return away, dot(away, away)

    def body(z, k, flips):
        away, d2 = from_edge(z)
        inside = rad * rad / high(d2, 1e-12)
        flip = high(inside, 1.0)        # 1 once the point has reached the middle tile
        return dict(z=away * flip + centre, k=k * flip,
                    flips=flips + more(inside, 1.0))

    end = repeat(low(times, 40), body, z=p * invert, k=invert, flips=0.0)
    _, d2 = from_edge(end["z"])
    flips = end["flips"]
    return (madd(flips, 0.13, length(end["z"]) * 0.5), high(sqrt(d2) - rad, 0.0) / end["k"],
            less(f_mod(flips, 2.0), 0.5))


def kaleidoscope(p, times, n, seed):
    """Mirror, turn, enlarge, repeat: snowflakes, lace, Sierpinski relatives."""
    grow = clamp(n, 1.2, 4.0)
    sx, sy, spin = split(seed)
    back = xyz(madd(sx, 0.5, 0.9), madd(sy, 0.5, 0.35)) * (1.0 - grow)
    finer = power(grow, -0.7)       # finer generations are drawn finer still, or they clot

    def body(z, w, k, trap, near):
        x, y, _ = split(absolute(z))
        z = turn(xyz(high(x, y), low(x, y)), spin) * grow + back
        r, w = length(z), w * finer
        gap = low(absolute(split(z)[1]), absolute(r - 0.7) * 0.8)
        return dict(z=z, w=w, k=k * grow, trap=low(trap, r), near=low(near, gap * w))

    end = repeat(low(times, 14), body, z=p, w=1.0, k=1.0, trap=1e9, near=1e9)
    r = length(end["z"])
    return madd(end["trap"], 0.6, ln(1.0 + r) * 0.1), end["near"], high(less(r, 1.6), less(end["trap"], 0.35))


def hull(p, times, _n, seed):
    """Randomly subdivided plates: hull panelling, circuitry."""
    density, variant, _ = split(seed)
    split_at = clamp(madd(density, 0.3, 0.62), 0.1, 0.95)

    def body(fine, level, keep, tag, edge):
        q = p * fine
        noise = node("ShaderNodeTexWhiteNoise", noise_dimensions='4D')
        plug(noise.inputs["Vector"], v('FLOOR', q))
        plug(noise.inputs["W"], madd(level, 17.0, variant * 31.0))
        roll = X(noise.outputs["Value"])
        x, y, _ = split(absolute(v('FRACTION', q) - (0.5, 0.5, 0.0)))
        rim = (0.5 - high(x, y)) / fine
        stop = more(roll, split_at) * more(level, 0.5)
        return dict(fine=fine * 2.0, level=level + 1.0, tag=mix(tag, roll, keep), edge=mix(edge, rim, keep),
                    keep=keep * (1.0 - stop))

    end = repeat(low(times, 7), body, fine=1.0, level=0.0, keep=1.0, tag=0.0, edge=0.0)
    return end["tag"] * 3.7, end["edge"], less(fract(end["tag"] * 7.0), 0.49)


def nebula(p, times, n, seed):
    """Cloud folded through itself."""
    sx, sy, sz = split(seed)
    p = madd(xyz(sx, sy), (7.0,) * 3, p) + xyz(0.0, 0.0, sz)
    octaves = clamp(times, 1.0, 8.0) - 1.0

    def cloud(at, scale, detail):
        made = node("ShaderNodeTexNoise", noise_dimensions='3D', normalize=False)
        for name, value in (("Vector", at), ("Scale", scale), ("Detail", detail), ("Roughness", 0.5),
                            ("Lacunarity", 2.03)):
            plug(made.inputs[name], value)
        return made.outputs

    for _ in range(2):
        p = p + X(cloud(p, 1.0, low(octaves, 3.0))["Color"]) * (n * 0.275)
    height = X(cloud(p, 1.5, octaves)[0])
    value = madd(height, 0.45, 0.5)
    return value, absolute(height) * 0.2, smoothstep(0.45, 0.6, value)


DRAW = {
    "Mandelbrot": _escape("Mandelbrot"), "Julia": _escape("Julia"), "Burning Ship": _escape("Burning Ship"),
    "Tricorn": _escape("Tricorn"), "Phoenix": _escape("Phoenix"), "Newton": newton, "Apollonian": apollonian,
    "Hyperbolic": hyperbolic, "Kaleidoscope": kaleidoscope, "Hull Plating": hull, "Nebula": nebula,
}

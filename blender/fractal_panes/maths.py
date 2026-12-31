# SPDX-License-Identifier: GPL-3.0-or-later
"""Write node graphs as arithmetic.

    with drawing(tree):
        r = length(p)
        out = mix(red, blue, smoothstep(0, 1, r))

Every operation adds one ordinary shader node to the tree and returns a handle
to its output. Sums of plain numbers are done here and add nothing.
"""
import math
from contextlib import contextmanager

import bpy

_tree = None
_VECTOR_TYPES = {'VECTOR', 'RGBA'}


@contextmanager
def drawing(tree):
    global _tree
    before, _tree = _tree, tree
    try:
        yield
        for i, node in enumerate(tree.nodes):
            node.location = (190 * (i % 24), -170 * (i // 24))
    finally:
        _tree = before


class X:
    """A node output that understands + - * /."""
    __slots__ = ("socket",)

    def __init__(self, socket):
        self.socket = socket

    def __add__(self, b): return _two('ADD', self, b)
    def __radd__(self, b): return _two('ADD', b, self)
    def __sub__(self, b): return _two('SUBTRACT', self, b)
    def __rsub__(self, b): return _two('SUBTRACT', b, self)
    def __mul__(self, b): return _times(self, b)
    def __rmul__(self, b): return _times(self, b)
    def __truediv__(self, b): return _times(self, 1.0 / b) if _number(b) else _over(self, b)
    def __rtruediv__(self, b): return _over(b, self)
    def __neg__(self): return _times(self, -1.0)


def _number(a):
    return isinstance(a, (int, float))


def _vector(a):
    return a.socket.type in _VECTOR_TYPES if isinstance(a, X) else isinstance(a, tuple)


def node(kind, **settings):
    made = _tree.nodes.new(kind)
    made.hide = True
    for key, value in settings.items():
        setattr(made, key, value)
    return made


def plug(socket, value):
    if isinstance(value, X):
        _tree.links.new(value.socket, socket)
    elif socket.type in _VECTOR_TYPES and _number(value):
        socket.default_value = (value,) * 3 + ((1.0,) if socket.type == 'RGBA' else ())
    elif socket.type == 'RGBA' and len(value) == 3:
        socket.default_value = (*value, 1.0)
    else:
        socket.default_value = value


def apply(made, *args, out=0):
    for socket, value in zip(made.inputs, args):
        plug(socket, value)
    return X(made.outputs[out])


def f(op, *args):
    return apply(node("ShaderNodeMath", operation=op), *args)


def v(op, *args):
    return apply(node("ShaderNodeVectorMath", operation=op), *args)


def _two(op, a, b):
    return v(op, a, b) if _vector(a) or _vector(b) else f(op, a, b)


def _times(a, b):
    if _number(b) and b == 1.0:
        return a
    if _vector(a) != _vector(b):
        a, b = (a, b) if _vector(a) else (b, a)
        made = node("ShaderNodeVectorMath", operation='SCALE')
        plug(made.inputs[0], a)
        plug(made.inputs["Scale"], b)
        return X(made.outputs[0])
    return _two('MULTIPLY', a, b)


def _over(a, b):
    if _vector(a) and not _vector(b):
        return _times(a, f('DIVIDE', 1.0, b))
    return _two('DIVIDE', a, b)


def madd(a, b, c):
    """a * b + c in one node."""
    return (v if any(map(_vector, (a, b, c))) else f)('MULTIPLY_ADD', a, b, c)


def _scalar(op, number):
    return lambda *args: number(*args) if all(map(_number, args)) else f(op, *args)


sqrt, sin, cos = _scalar('SQRT', math.sqrt), _scalar('SINE', math.sin), _scalar('COSINE', math.cos)
floor, fract = _scalar('FLOOR', math.floor), _scalar('FRACT', lambda a: a - math.floor(a))
atan2, power = _scalar('ARCTAN2', math.atan2), _scalar('POWER', pow)


def absolute(a): return v('ABSOLUTE', a) if _vector(a) else f('ABSOLUTE', a)
def low(a, b): return _two('MINIMUM', a, b)
def high(a, b): return _two('MAXIMUM', a, b)
def clamp(a, bottom=0.0, top=1.0): return low(high(a, bottom), top)
def ln(a): return f('LOGARITHM', a, math.e)
def less(a, b): return f('LESS_THAN', a, b)
def more(a, b): return f('GREATER_THAN', a, b)
def equal(a, b): return f('COMPARE', a, b, 0.001)
def pingpong(a, size): return f('PINGPONG', a, size)
def dot(a, b): return apply(node("ShaderNodeVectorMath", operation='DOT_PRODUCT'), a, b, out="Value")
def length(a): return apply(node("ShaderNodeVectorMath", operation='LENGTH'), a, out="Value")
def cross(a, b): return v('CROSS_PRODUCT', a, b)
def normalize(a): return v('NORMALIZE', a)
def xyz(x, y, z=0.0): return apply(node("ShaderNodeCombineXYZ"), x, y, z)
def average(a): return dot(a, (1 / 3, 1 / 3, 1 / 3))


def split(a):
    made = node("ShaderNodeSeparateXYZ")
    plug(made.inputs[0], a)
    return tuple(X(s) for s in made.outputs)


def turn(a, angle):
    """Rotate about Z."""
    made = node("ShaderNodeVectorRotate", rotation_type='Z_AXIS')
    plug(made.inputs["Vector"], a)
    plug(made.inputs["Angle"], angle)
    return X(made.outputs[0])


def mix(a, b, t):
    kind = 'VECTOR' if _vector(a) or _vector(b) else 'FLOAT'
    made = node("ShaderNodeMix", data_type=kind, clamp_factor=False)
    plug(made.inputs[0], t)
    ends = [s for s in made.inputs if s.enabled and s.name in "AB"]
    plug(ends[0], a)
    plug(ends[1], b)
    return X(next(s for s in made.outputs if s.enabled))


def smoothstep(start, end, a):
    made = node("ShaderNodeMapRange", interpolation_type='SMOOTHSTEP')
    for name, value in (("Value", a), ("From Min", start), ("From Max", end)):
        plug(made.inputs[name], value)
    return X(made.outputs[0])


def tint(colour, amount):
    """colour ** amount."""
    return apply(node("ShaderNodeGamma"), colour, amount)


def group(tree, **inputs):
    made = node("ShaderNodeGroup", node_tree=tree)
    for name, value in inputs.items():
        plug(made.inputs[name], value)
    return {s.name: X(s) for s in made.outputs}


def _kind(value):
    if isinstance(value, X) and value.socket.type in {'SHADER', 'BUNDLE'}:
        return value.socket.type
    return 'VECTOR' if _vector(value) else 'FLOAT'


def _zone(times, start, body):
    first, last = node("GeometryNodeRepeatInput"), node("GeometryNodeRepeatOutput")
    first.pair_with_output(last)
    last.repeat_items.clear()
    for name, value in start.items():
        last.repeat_items.new(_kind(value), name)
    plug(first.inputs["Iterations"], times)
    for name, value in start.items():
        plug(first.inputs[name], value)
    for name, value in body({name: X(first.outputs[name]) for name in start}).items():
        plug(last.inputs[name], value)
    return {name: X(last.outputs[name]) for name in start}


def repeat(times, body, **start):
    """Loop. body takes the state as keywords and returns the new state as a dict."""
    return _zone(times, start, lambda state: body(**state))


def when(condition, then, otherwise):
    """Pick between dicts of values by a number, running only the one picked.

    A loop that runs once or not at all is an 'if'. (The Switch node would do, but
    shaders only gained it after 5.0.) The condition must not vary over the surface.
    Cycles drops the other branch altogether. EEVEE still compiles both, which is
    slow for anything big: use choose() there.
    """
    return _zone(condition, otherwise, lambda _state: then)


def choose(menu, options):
    """Pick a value by menu. Settled before compiling, so what is not picked costs nothing anywhere.

    A menu may feed only one of these. To steer several nodes by one menu, put this
    in a group of its own and use that group each time.
    """
    made = node("GeometryNodeMenuSwitch", data_type=_kind(next(iter(options.values()))))
    made.enum_items.clear()
    for name in options:
        made.enum_items.new(name)
    plug(made.inputs[0], menu)
    for name, value in options.items():
        plug(made.inputs[name], value)
    return X(made.outputs[0])

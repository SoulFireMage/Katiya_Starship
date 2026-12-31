# SPDX-License-Identifier: GPL-3.0-or-later
"""What happens inside each node group. Sockets are listed in core.GROUPS.

Panes run front to back. One wire, "Light", goes down the stack as a bundle:

    Through   light still getting past the panes so far, by colour
    Matt      paint seen so far that scatters light
    Shiny     paint seen so far that mirrors it
    Glow      light given off so far
    Rough     roughness, weighted by how much shiny paint it belongs to
    Height    raised or cut relief, for Etch

Only the Base turns these into real shaders, so eight panes cost no more
reflections than one.
"""
import math

from .maths import (X, absolute, apply, average, choose, clamp, cos, cross, dot, f, floor, fract, group, high, length,
                    ln, madd, mix, more, node, normalize, plug, smoothstep, split, sqrt, tint, turn, v,
                    when, xyz)

LIGHT = (("Through", 'RGBA'), ("Matt", 'RGBA'), ("Shiny", 'RGBA'), ("Glow", 'RGBA'), ("Rough", 'FLOAT'), ("Height", 'FLOAT'))
WAVES = (1 / 640, 1 / 540, 1 / 450)     # red, green and blue, per nanometre
RELIEF = 0.04
HELD = ("Fractal Panes", "Fractal Panes Turned")    # the UV maps core.hold() makes


FRAME = (("Place", 'VECTOR'), ("U", 'VECTOR'), ("W", 'VECTOR'))


def pack(kinds, **values):
    made = node("NodeCombineBundle")
    for name, kind in kinds:
        made.bundle_items.new(kind, name)
        plug(made.inputs[name], values.get(name, 0.0))
    return X(made.outputs[0])


def unpack(kinds, bundle):
    made = node("NodeSeparateBundle")
    for name, kind in kinds:
        made.bundle_items.new(kind, name)
    plug(made.inputs[0], bundle)
    return {name: X(made.outputs[name]) for name, _ in kinds}


def _facing():
    """Cosine between the surface and the eye, whichever side is seen."""
    place = node("ShaderNodeNewGeometry").outputs
    return clamp(absolute(dot(X(place["Normal"]), X(place["Incoming"]))))


def film(nanometres, facing, index):
    """Interference tint of a thin film, at three wavelengths."""
    bent = sqrt(1.0 - (1.0 - facing * facing) / (index * index))
    path = nanometres * bent * index * (4.0 * math.pi)
    return 0.5 - v('COSINE', xyz(*(path * w for w in WAVES))) * 0.5


def sharpen(spot, view, swing):
    """The same spot, put back exactly on its view ray.

    Cycles rounds off where a ray lands, which shows as jagged steps when the
    camera is very close. The ray's direction is far more exact, so slide the spot
    sideways onto the line from the camera. Rays that did not start at the camera's
    centre (reflections, depth of field, orthographic views) miss by much more than
    rounding could explain, and are left alone.
    """
    eye, origin = (swing('POINT', xyz(0.0, 0.0, 0.0), start, 'OBJECT') for start in ('CAMERA', 'WORLD'))
    along = swing('VECTOR', view, 'WORLD', 'OBJECT')
    exact = eye + along * (dot(spot - eye, along) / high(dot(along, along), 1e-20))
    rounding = (length(spot) + length(eye) + length(origin)) * 2.5e-7
    return mix(spot, exact, more(rounding, length(exact - spot)))


def slab(i):
    """Where we are on the surface (Coord), and which way the view ray runs beneath it (Ray).

    A pane at depth d is looked up at Coord + Ray.xy * d. Ray.z is the length of
    glass crossed per unit of depth.
    """
    place, coords = node("ShaderNodeNewGeometry").outputs, node("ShaderNodeTexCoord").outputs
    normal, view = X(place["Normal"]), X(place["Incoming"])
    # Blender flips the normal toward the viewer. Undo that, so the pattern
    # stays put when a pane is seen from behind.
    outward = normal * (1.0 - X(place["Backfacing"]) * 2.0)

    def swing(kind, a, start, end):
        return apply(node("ShaderNodeVectorTransform", vector_type=kind, convert_from=start, convert_to=end), a)

    def flat(axis):
        axis = swing('VECTOR', axis, 'OBJECT', 'WORLD')
        return normalize(axis - outward * dot(outward, axis))

    spot = sharpen(X(coords["Object"]), view, swing)

    def lay(u, w):
        at = spot
        return pack(FRAME, Place=xyz(dot(at, u), dot(at, w)), U=flat(u), W=flat(w))

    nx, ny, nz = split(swing('NORMAL', outward, 'WORLD', 'OBJECT'))
    ax, ay, az = absolute(nx), absolute(ny), absolute(nz)
    top = more(az, high(ax, ay))
    side = (1.0 - top) * more(ax, ay)
    end = 1.0 - top - side
    sign = lambda a: more(a, 0.0) * 2.0 - 1.0
    box = lay(xyz(top * sign(nz) - end * sign(ny), side * sign(nx)), xyz(0.0, top, side + end))
    along = X(node("ShaderNodeTangent", direction_type='UV_MAP').outputs[0])
    uv = pack(FRAME, Place=X(coords["UV"]), U=along, W=cross(outward, along))
    # Two maps, one turned a quarter: their tangents give both directions even on a mirrored half.
    held = pack(FRAME, Place=X(node("ShaderNodeUVMap", uv_map=HELD[0]).outputs[0]), **{
        axis: X(node("ShaderNodeTangent", direction_type='UV_MAP', uv_map=name).outputs[0]) for axis, name in zip("UW", HELD)})
    at = unpack(FRAME, choose(i["Projection"], {
        "Box": box, "UV Map": uv, "Flat": lay((1.0, 0.0, 0.0), (0.0, 1.0, 0.0)), "Moving Mesh": held}))

    # Snell: bend the view ray into the slab.
    eta = 1.0 / high(i["IOR"], 1.0)
    facing = clamp(dot(view, normal))
    deep = high(sqrt(high(1.0 - eta * eta * (1.0 - facing * facing), 0.0)), 0.15)
    slide = -eta / deep
    spun = -i["Rotation"]
    size = high(i["Scale"], 1e-6)
    rx, ry, _ = split(turn(xyz(dot(view, at["U"]) * slide, dot(view, at["W"]) * slide), spun))
    white = pack(LIGHT, Through=1.0)
    return {"Light": white, "Coord": turn(at["Place"] - i["Shift"], spun) / size, "Ray": xyz(rx, ry, 1.0 / deep)}


def fractal(draw):
    def build(i):
        value, line, body = draw(i["Point"], i["Iterations"], i["Power"], i["Seed"])
        return {"Value": value, "Line": line, "Body": body}
    return build


def chooser(i, styles):
    """Any of the fractals, by name. styles: name -> node group."""
    out = {name: group(tree, **{k: i[k] for k in ("Point", "Iterations", "Power", "Seed")})
           for name, tree in styles.items()}
    mark = choose(i["Style"], {name: xyz(o["Value"], o["Line"], o["Body"]) for name, o in out.items()})
    return dict(zip(("Value", "Line", "Body"), split(mark)))


def cover(i):
    """How much of the pane is painted here, and how much lies in the paint's shadow."""
    value, line, body, amount = i["Value"], i["Line"], i["Body"], i["Amount"]
    soft = high(i["Softness"], 1e-4)
    wide = soft + 0.25
    edge = amount * 0.2
    stripe = absolute(fract(madd(value, i["Bands"], i["Phase"])) - 0.5) * 2.0

    def lines(s): return 1.0 - smoothstep(edge, madd(s, 0.2, edge), line)
    def shapes(s): return high(body, 1.0 - smoothstep(0.0, s * 0.2, line))
    def bands(s): return 1.0 - smoothstep(amount - s * 0.5, madd(s, 0.5, amount), stripe)
    def veil(s): return smoothstep(1.0 - amount - s, 1.0 - amount + s, value)

    def both(kind): return xyz(kind(soft), kind(wide))
    paint, shade, _ = split(choose(i["Coverage"], {
        "Lines": both(lines), "Shapes": both(shapes), "Bands": both(bands), "Veil": both(veil),
        "Cut-out": xyz(smoothstep(edge, madd(soft, 0.2, edge), line), smoothstep(edge - 0.05, edge, line)),
        "Full Sheet": (1.0, 1.0, 0.0)}))
    return {"Paint": paint, "Shade": shade}


def pane(i, fractal_group, cover_group):
    """One sheet of glass with one fractal on it."""
    light = unpack(LIGHT, i["Light"])
    through = light["Through"]
    dx, dy, thick = split(i["Ray"])
    size = high(i["Scale"], 1e-6)
    p = turn(i["Coord"] + xyz(dx, dy) * i["Depth"] - i["Shift"], -i["Rotation"]) / size

    # Bend the plane before drawing on it.
    flow = node("ShaderNodeTexNoise", noise_dimensions='3D', normalize=False)
    for name, value in (("Vector", p), ("Scale", 1.3), ("Detail", 0.0)):
        plug(flow.inputs[name], value)
    melted = p + X(flow.outputs["Color"]) * i["Flow"] * (0.35, 0.35, 0.0)
    q = when(more(i["Flow"], 0.0), dict(q=melted), dict(q=p))["q"]
    q = when(more(absolute(i["Twist"]), 0.0), dict(q=turn(q, i["Twist"] * ln(high(length(q), 1e-6)))), dict(q=q))["q"]
    stretch = sqrt(madd(i["Twist"], i["Twist"], 1.0))
    x, y, _ = split(q)
    folded = f('PINGPONG', f('ARCTAN2', y, x), math.pi / high(floor(i["Symmetry"]), 1.0))
    q = when(more(i["Symmetry"], 1.999), dict(q=xyz(cos(folded), f('SINE', folded)) * length(q)), dict(q=q))["q"]
    zoom = high(i["Zoom"], 1e-6)
    q = q / zoom + i["Centre"]

    mark = group(fractal_group, Point=q, **{k: i[k] for k in ("Style", "Iterations", "Power", "Seed")})
    value = mark["Value"]
    line = mark["Line"] * zoom / stretch        # back to pattern units, so line width survives zoom
    covered = group(cover_group, Value=value, Line=line, Body=mark["Body"],
                    **{k: i[k] for k in ("Coverage", "Amount", "Softness", "Bands", "Phase")})
    painted, shaded = covered["Paint"], covered["Shade"]
    alpha = clamp(painted * i["Opacity"])

    # Three colours, round and round.
    t = fract(madd(value, i["Bands"], i["Phase"])) * 3.0
    colour = mix(i["Color A"], i["Color B"], smoothstep(0.0, 1.0, t))
    colour = mix(colour, i["Color C"], smoothstep(1.0, 2.0, t))
    colour = mix(colour, i["Color A"], smoothstep(2.0, 3.0, t))
    hue = node("ShaderNodeHueSaturation")
    plug(hue.inputs["Hue"], i["Hue Shift"] + 0.5)
    plug(hue.inputs["Color"], colour)
    colour = X(hue.outputs[0])

    # Paint is seen through the glass above it, there and back.
    fade = tint(i["Glass Tint"], i["Density"] * i["Depth"] * (1.0 + thick))
    seen = through * fade * alpha
    opaque = 1.0 - clamp(i["Stain"])
    facing = _facing()
    metal, pearl = clamp(i["Metallic"]), clamp(i["Pearl"]) * 0.75
    sheen = when(more(pearl, 0.0), dict(c=film(i["Film"] * madd(value, 0.5, 0.75), facing, 1.5) * pearl),
                 dict(c=(0.0, 0.0, 0.0)))["c"]
    keep = 1.0 - sheen          # pearl takes its share of the light first; the body gets the rest
    rim = mix(colour, 1.0, f('POWER', 1.0 - facing, 5.0))
    shiny = seen * opaque * (keep * rim * metal + sheen)
    # A stained mark filters what lies behind it; a painted one hides it.
    passed = through * ((1.0 - alpha) + colour * (alpha * i["Stain"]))
    shade = clamp(shaded * i["Shadow"] * i["Opacity"] * opaque)
    # Relief needs the slope of everything above it, which triples their cost. Skip it when flat.
    height = choose(i["Edges"], {"Flat": light["Height"], "Etched": madd(
        average(through) * alpha, i["Etch"] * i["Scale"] * RELIEF, light["Height"])})
    return {
        "Light": pack(
            LIGHT, Through=passed * (1.0 - shade),
            Matt=light["Matt"] + seen * opaque * (1.0 - metal) * keep * colour,
            Shiny=light["Shiny"] + shiny,
            Glow=light["Glow"] + seen * i["Glow"] * colour,
            Rough=madd(average(shiny), i["Roughness"], light["Rough"]),
            Height=height),
        "Color": colour, "Alpha": alpha, "Value": value}


def blend(a, b, t):
    made = node("ShaderNodeMixShader")
    plug(made.inputs[0], t)
    for socket, shader in zip(list(made.inputs)[1:], (a, b)):
        if shader is not None:
            plug(socket, shader)
    return X(made.outputs[0])


def add(a, b):
    return apply(node("ShaderNodeAddShader"), a, b)


def base(i):
    """What lies under the deepest pane. Also where all the paint above becomes real shaders."""
    light = unpack(LIGHT, i["Light"])
    thick = i["Density"] * i["Depth"]
    path = split(i["Ray"])[2]
    there_and_back = light["Through"] * tint(i["Glass Tint"], thick * (1.0 + path))
    metal = clamp(i["Metallic"])

    # Pressed relief, with the slope held to something a tool could cut.
    normal = X(node("ShaderNodeNewGeometry").outputs["Normal"])
    bump = node("ShaderNodeBump")
    for name, value in (("Strength", 1.0), ("Distance", 1.0), ("Height", light["Height"] * i["Size"])):
        plug(bump.inputs[name], value)
    bent = X(bump.outputs[0])
    slope = bent / high(dot(bent, normal), 0.05) - normal
    bent = normalize(normal + slope / high(length(slope) / 0.8, 1.0))

    def lobes(matt, shiny, rough):
        diffuse, glossy, glow = (node(f"ShaderNode{k}") for k in ("BsdfDiffuse", "BsdfAnisotropic", "Emission"))
        plug(diffuse.inputs["Color"], matt)
        plug(diffuse.inputs["Normal"], bent)
        plug(glossy.inputs["Color"], shiny)
        plug(glossy.inputs["Roughness"], clamp(rough / high(average(shiny), 1e-5)))
        plug(glossy.inputs["Normal"], bent)
        plug(glow.inputs["Color"], light["Glow"])
        return add(add(X(diffuse.outputs[0]), X(glossy.outputs[0])), X(glow.outputs[0]))

    mirror = there_and_back * i["Color"] * metal
    solid = lobes(light["Matt"] + there_and_back * i["Color"] * (1.0 - metal), light["Shiny"] + mirror,
                  madd(average(mirror), i["Roughness"], light["Rough"]))
    paint = lobes(light["Matt"], light["Shiny"], light["Rough"])
    clear = node("ShaderNodeBsdfTransparent")
    plug(clear.inputs[0], light["Through"] * tint(i["Glass Tint"], thick * path))
    own = add(paint, blend(None, i["Backing"], average(there_and_back)))
    # EEVEE compiles a material several times over if it could be transparent at all, so
    # solid glass must not so much as contain the possibility. Hence a menu, not a slider at 0.
    return {"Shader": choose(i["Behind"], {
        "Solid": solid,
        "See-through": blend(solid, add(paint, X(clear.outputs[0])), i["See Through"]),
        "Own Shader": blend(solid, own, i["Use Backing"])})}


def surface(i):
    """The polished, or frosted, top face of the slab."""
    fresnel = node("ShaderNodeFresnel")
    plug(fresnel.inputs["IOR"], high(i["IOR"], 1.001))
    bare = X(fresnel.outputs[0]) * clamp(i["Gloss"])
    sheen = film(i["Film"], _facing(), high(i["IOR"], 1.001)) * (clamp(i["Pearl"]) * 0.6)
    colour = sheen * (1.0 - bare) + xyz(bare, bare, bare)
    much = average(colour)
    glossy = node("ShaderNodeBsdfAnisotropic")
    plug(glossy.inputs["Color"], colour / high(much, 1e-5))
    plug(glossy.inputs["Roughness"], i["Roughness"])
    return {"Shader": blend(i["Stack"], X(glossy.outputs[0]), much)}

"""Panda3D offscreen renderer for the four interactive projection scenes.

The game simulations stay in their existing wall coordinates. Panda3D renders
the stage, light, water and 3D game objects; the nature scenes can composite
their detailed sprite layers over that result before it reaches the Pygame UI.
"""
import math

import pygame

import config


class Scene3D:
    def __init__(self):
        from panda3d.core import loadPrcFileData
        loadPrcFileData("spatial-arcade", "window-type offscreen\naudio-library-name null\n"
                        f"win-size {config.W} {config.H}\n"
                        "sync-video false\nframebuffer-srgb false\nnotify-level-device fatal\n")
        from direct.showbase.ShowBase import ShowBase
        from panda3d.core import AmbientLight, DirectionalLight, OrthographicLens, Vec4

        self.width, self.height = config.W, config.H
        self.base = ShowBase(windowType="offscreen")
        self.base.disableMouse()
        self.base.setBackgroundColor(0.008, 0.018, 0.025, 1)
        lens = OrthographicLens()
        lens.setFilmSize(18.0, 18.0 * self.height / self.width)
        lens.setNearFar(0.1, 80)
        self.base.cam.node().setLens(lens)
        self.base.camera.setPos(0, -28, 5)
        self.base.camera.lookAt(0, 0, 5)
        from direct.filter.CommonFilters import CommonFilters
        self.filters = CommonFilters(self.base.win, self.base.cam)
        self.has_bloom = self.filters.setBloom(size="small", intensity=0.65,
                                                blend=(0.22, 0.22, 0.22, 0))
        ambient = AmbientLight("soft-fill")
        ambient.setColor(Vec4(.62, .65, .63, 1))
        self.base.render.setLight(self.base.render.attachNewNode(ambient))
        key = DirectionalLight("warm-key")
        key.setColor(Vec4(.9, .82, .67, 1))
        key_np = self.base.render.attachNewNode(key)
        key_np.setHpr(-35, -50, 0)
        self.base.render.setLight(key_np)
        self.root = self.base.render.attachNewNode("projection-stage")
        self.mode = None
        self.entities = []
        self._water_nodes = []
        self._ripple_nodes = []
        self._food_nodes = []
        self._pappus_template = None
        self._koi_tails = []
        self._butterfly_wings = []
        self.surface = pygame.Surface((self.width, self.height))
        self._make_stage()

    def _world(self, x, y, depth=0):
        return (18.0 * (float(x) / self.width - .5), depth,
                18.0 * self.height / self.width * (.5 - float(y) / self.height) + 5.0)

    def _make_stage(self):
        from panda3d.core import Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat, GeomVertexWriter, Shader
        data = GeomVertexData("shaded-scene-backdrop", GeomVertexFormat.getV3t2(), Geom.UHStatic)
        vertices = GeomVertexWriter(data, "vertex")
        texcoords = GeomVertexWriter(data, "texcoord")
        for point, uv in (((-9, 1.4, -.0625), (0, 0)), ((9, 1.4, -.0625), (1, 0)),
                          ((9, 1.4, 10.0625), (1, 1)), ((-9, 1.4, 10.0625), (0, 1))):
            vertices.addData3f(*point)
            texcoords.addData2f(*uv)
        triangles = GeomTriangles(Geom.UHStatic)
        triangles.addVertices(0, 1, 2)
        triangles.addVertices(0, 2, 3)
        geom = Geom(data)
        geom.addPrimitive(triangles)
        geom_node = GeomNode("shaded-scene-backdrop")
        geom_node.addGeom(geom)
        plane = self.root.attachNewNode(geom_node)
        plane.setTwoSided(True)
        plane.setLightOff()
        vertex = """#version 130
in vec4 p3d_Vertex;
in vec2 p3d_MultiTexCoord0;
uniform mat4 p3d_ModelViewProjectionMatrix;
out vec2 uv;
void main() { gl_Position = p3d_ModelViewProjectionMatrix * p3d_Vertex; uv = p3d_MultiTexCoord0; }
"""
        fragment = """#version 130
in vec2 uv;
uniform float time;
uniform float sceneMode;
out vec4 fragColor;
void main() {
  vec2 p = uv * vec2(18.0, 10.125);
  float water = pow(max(0.0, sin(p.x*1.3 + sin(p.y*1.7 + time*.22) + time*.18) * sin(p.y*1.5 - p.x*.42 + time*.13)), 12.0);
  float canopy = pow(max(0.0, sin(p.x*.7 + sin(p.y*.43 + time*.08))), 9.0) * (.35 + .65 * sin(p.y*.42 + time*.06));
  float rain = .5 + .5 * sin(p.x*.22 + p.y*.31 + time*.11);
  float warm = .5 + .5 * sin(p.x*.32 - p.y*.23 + time*.09);
  vec3 c = vec3(.032,.061,.070);
  c += (sceneMode < .5 ? water * vec3(.066,.13,.10) : vec3(0.0));
  c += (sceneMode > .5 && sceneMode < 1.5 ? canopy * vec3(.036,.070,.047) : vec3(0.0));
  c += (sceneMode > 1.5 && sceneMode < 2.5 ? rain * vec3(.012,.028,.038) : vec3(0.0));
  c += (sceneMode > 2.5 ? warm * vec3(.040,.030,.015) : vec3(0.0));
  fragColor = vec4(c, 1.0);
}
"""
        self.background_plane = plane
        self.background_plane.setShader(Shader.make(Shader.SL_GLSL, vertex, fragment))
        self.background_plane.setShaderInput("time", 0.0)
        self.background_plane.setShaderInput("sceneMode", 0.0)

    def _sphere(self, parent, scale, color, pos=(0, 0, 0), shininess=24):
        from panda3d.core import Material, Vec4
        node = self.base.loader.loadModel("models/misc/sphere")
        node.reparentTo(parent)
        node.setScale(*scale)
        node.setPos(*pos)
        node.setColor(*color, 1)
        mat = Material()
        mat.setShininess(shininess)
        mat.setSpecular(Vec4(.34, .34, .31, 1))
        node.setMaterial(mat, 1)
        return node

    def _mesh(self, parent, vertices, triangles, colors, name="organic-mesh"):
        """Create a lit, vertex-coloured triangle mesh from procedural points."""
        from panda3d.core import Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat, GeomVertexWriter

        normals = [[0.0, 0.0, 0.0] for _ in vertices]
        for a, b, c in triangles:
            p, q, r = vertices[a], vertices[b], vertices[c]
            u = (q[0] - p[0], q[1] - p[1], q[2] - p[2])
            v = (r[0] - p[0], r[1] - p[1], r[2] - p[2])
            n = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
            for index in (a, b, c):
                normals[index][0] += n[0]
                normals[index][1] += n[1]
                normals[index][2] += n[2]
        data = GeomVertexData(name, GeomVertexFormat.getV3n3c4(), Geom.UHStatic)
        vw, nw, cw = (GeomVertexWriter(data, column) for column in ("vertex", "normal", "color"))
        for i, point in enumerate(vertices):
            nx, ny, nz = normals[i]
            length = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
            vw.addData3f(*point)
            nw.addData3f(nx / length, ny / length, nz / length)
            cw.addData4f(*colors[i], 1)
        prim = GeomTriangles(Geom.UHStatic)
        for triangle in triangles:
            prim.addVertices(*triangle)
        geom = Geom(data)
        geom.addPrimitive(prim)
        node = GeomNode(name)
        node.addGeom(geom)
        result = parent.attachNewNode(node)
        result.setTwoSided(True)
        return result

    def _fin_mesh(self, parent, outline, color, name):
        vertices = [(0, 0, 0)] + list(outline)
        colors = [color] * len(vertices)
        triangles = [(0, i, i + 1) for i in range(1, len(vertices) - 1)]
        return self._mesh(parent, vertices, triangles, colors, name)

    def _bezier(self, p0, p1, p2, p3, steps=6):
        points = []
        for i in range(1, steps + 1):
            t = i / steps
            u = 1 - t
            points.append((u**3 * p0[0] + 3*u*u*t*p1[0] + 3*u*t*t*p2[0] + t**3*p3[0],
                           u**3 * p0[1] + 3*u*u*t*p1[1] + 3*u*t*t*p2[1] + t**3*p3[1]))
        return points

    def _wing_mesh(self, parent, side, size, color, fore=True):
        if fore:
            curves = (((0, 0), (.10, .30), (.53, .70), (.79, .56)),
                      ((.79, .56), (.93, .48), (.89, .25), (.75, .18)),
                      ((.75, .18), (.59, .07), (.30, .07), (0, 0)))
        else:
            curves = (((0, 0), (.20, -.02), (.51, .05), (.54, -.31)),
                      ((.54, -.31), (.57, -.51), (.39, -.64), (.25, -.52)),
                      ((.25, -.52), (.12, -.43), (.03, -.20), (0, 0)))
        outline2 = []
        for curve in curves:
            outline2.extend(self._bezier(*curve))
        outline = [(side * x * size, 0, z * size) for x, z in outline2]
        center = (side * size * (.31 if fore else .23), 0, size * (.22 if fore else -.20))
        vertices = [center] + outline
        triangles = [(0, i, i + 1) for i in range(1, len(vertices) - 1)]
        triangles.append((0, len(vertices) - 1, 1))
        inner = tuple(min(1.0, c * 1.19) for c in color)
        colors = [inner] + [tuple(c * (.82 + .18 * math.sin(i / len(outline) * math.pi)) for c in color)
                            for i in range(len(outline))]
        return self._mesh(parent, vertices, triangles, colors, "curved-butterfly-wing")

    def _koi_body(self, parent, base, accent, size):
        # Cross-sections taper cleanly into a narrow peduncle and broaden at the
        # shoulders. Orange markings occupy irregular areas of the visible flank.
        stations = [(-.76, .07), (-.60, .15), (-.36, .25), (-.08, .31),
                    (.18, .27), (.40, .21), (.57, .15), (.68, .10)]
        sides = 20
        vertices, colors, triangles = [], [], []
        for ri, (x, radius) in enumerate(stations):
            for j in range(sides):
                a = math.tau * j / sides
                y = math.sin(a) * radius * .64
                z = math.cos(a) * radius
                vertices.append((x, y, z))
                visible_top = math.sin(a) < -.12 and math.cos(a) > -.34
                patch = visible_top and (1 <= ri <= 2 or ri == 4 or (ri == 6 and j % 3 == 0))
                shade = .90 + .10 * math.sin(ri * 3.1 + j * 1.7)
                source = accent if patch else base
                colors.append(tuple(min(1.0, c * shade) for c in source))
        for ri in range(len(stations) - 1):
            for j in range(sides):
                a = ri * sides + j
                b = ri * sides + (j + 1) % sides
                c = (ri + 1) * sides + (j + 1) % sides
                d = (ri + 1) * sides + j
                # Face the normals toward the camera-visible flank (-Y).
                triangles.extend(((a, c, b), (a, d, c)))
        self._mesh(parent, vertices, triangles, colors, "tapered-koi-body")

        # Small, non-repeating patches sit on the shoulder and back like the
        # natural red markings of a kohaku koi.
        self._sphere(parent, (.19, .025, .12), accent, (-.37, -.145, .16), 10)
        self._sphere(parent, (.15, .022, .105), tuple(min(1.0, c * .90) for c in accent),
                     (.13, -.135, .17), 10)

        tail = parent.attachNewNode("flexing-caudal-fin")
        tail.setX(-.68)
        fin_col = tuple(min(1, c * .88) for c in accent)
        self._fin_mesh(tail, [(-.17, 0, .34), (-.08, 0, .105), (-.31, 0, 0),
                              (-.08, 0, -.105), (-.17, 0, -.34)], fin_col, "forked-tail")
        self._koi_tails.append(tail)
        # Dorsal fin and paired pectoral fins give a recognizable fish outline.
        self._fin_mesh(parent, [(-.12, 0, .25), (.02, 0, .46), (.19, 0, .24)],
                       tuple(min(1, c * .80) for c in accent), "dorsal-fin")
        for side in (-1, 1):
            self._fin_mesh(parent, [(.25, 0, .03), (.04, side * .26, -.06), (.13, side * .25, -.20)],
                           tuple(min(1, c * .82) for c in accent), "pectoral-fin")
            self._sphere(parent, (.055, .035, .055), (.055, .045, .033), (.53, side * .13, .10), 58)
            self._sphere(parent, (.018, .012, .018), (.95, .89, .72), (.55, side * .155, .115), 60)
        from panda3d.core import LineSegs
        details = LineSegs("koi-gills-mouth-and-scale-ridge")
        details.setThickness(1.15)
        details.setColor(.36, .27, .17, .8)
        for side in (-1, 1):
            details.moveTo(.39, side * .205, .20)
            details.drawTo(.32, side * .218, .03)
            details.drawTo(.38, side * .20, -.14)
            details.moveTo(.43, side * .18, .055)
            details.drawTo(-.52, side * .06, .035)
        details.moveTo(.64, -.11, -.025)
        details.drawTo(.68, 0, -.04)
        details.drawTo(.64, .11, -.025)
        parent.attachNewNode(details.create())

    def _reset_entities(self, mode):
        self.mode = mode
        for node in self.entities:
            node.removeNode()
        self.entities = []
        for node in self._water_nodes + self._ripple_nodes + self._food_nodes:
            node.removeNode()
        self._water_nodes, self._ripple_nodes, self._food_nodes = [], [], []
        self._koi_tails = []
        self._butterfly_wings = []
        if self._pappus_template is not None:
            self._pappus_template.removeNode()
            self._pappus_template = None

    def _build_scene(self, game):
        key = game.key
        self._reset_entities(key)
        # These two scenes already have detailed, pre-rendered translucent
        # sprites. Keep those assets as the foreground layer over the 3D stage
        # instead of covering them with coarser geometry.
        if key in ("butterflies", "dandelion"):
            return
        if key == "neon_pond":
            for i, koi in enumerate(game.koi):
                group = self.root.attachNewNode("koi")
                base_col = tuple(c / 255 for c in koi.cols[1])
                self._koi_body(group, base_col, tuple(c / 255 for c in koi.cols[0]), koi.size)
                self.entities.append(group)
            from panda3d.core import LineSegs
            for _, _, size, _ in game.pads:
                leaf = self.root.attachNewNode("lily-pad")
                radius = size * 18 / config.W
                angles = [.32 + (math.tau - .64) * i / 24 for i in range(25)]
                outline = [(math.cos(a) * radius, 0, math.sin(a) * radius * .70) for a in angles]
                vertices = [(0, 0, 0)] + outline
                triangles = [(0, i, i + 1) for i in range(1, len(vertices) - 1)]
                colors = [(.15, .38, .20)] + [(.075 + .04 * (i % 3), .24 + .025 * (i % 4), .13)
                                               for i in range(len(outline))]
                self._mesh(leaf, vertices, triangles, colors, "notched-lily-pad")
                veins = LineSegs("lily-pad-veins")
                veins.setThickness(1.1)
                veins.setColor(.27, .43, .25, .75)
                for a in (.55, 1.05, 1.55, 2.05, 2.55, 3.10, 3.65, 4.2, 4.75, 5.3):
                    veins.moveTo(0, -.008, 0)
                    veins.drawTo(math.cos(a) * radius * .84, -.008, math.sin(a) * radius * .59)
                leaf.attachNewNode(veins.create())
                self._water_nodes.append(leaf)
            for _ in range(90):
                ring = LineSegs("water-ripple")
                ring.setThickness(1.5)
                for j in range(33):
                    a = j * math.tau / 32
                    if j == 0:
                        ring.moveTo(math.cos(a), 0, math.sin(a))
                    else:
                        ring.drawTo(math.cos(a), 0, math.sin(a))
                node = self.root.attachNewNode(ring.create())
                node.setColor(.27, .63, .57, .8)
                node.hide()
                self._ripple_nodes.append(node)
            for _ in range(8):
                orb = self._sphere(self.root, (.06, .06, .06), (.82, .73, .36), shininess=55)
                orb.hide()
                self._food_nodes.append(orb)
        elif key == "butterflies":
            from panda3d.core import LineSegs
            for b in game.bf:
                group = self.root.attachNewNode("butterfly")
                wings = []
                palette = ((.42, .70, .73), (.63, .49, .72), (.83, .64, .39), (.45, .62, .45))
                col = palette[b.variant % len(palette)]
                size = max(.12, 116 * b.size * 18 / config.W * .55)
                self._sphere(group, (size * .075, size * .07, size * .30), (.19, .14, .09), (0, -.01, 0), 34)
                self._sphere(group, (size * .085, size * .075, size * .085), (.25, .19, .12), (0, -.015, size * .31), 38)
                antenna = LineSegs("curved-butterfly-antennae")
                antenna.setThickness(1.4)
                antenna.setColor(.48, .38, .25, 1)
                for side in (-1, 1):
                    antenna.moveTo(0, -.015, size * .34)
                    antenna.drawTo(side * size * .10, -.02, size * .51)
                    antenna.drawTo(side * size * .22, -.02, size * .56)
                group.attachNewNode(antenna.create())
                for side in (-1, 1):
                    wing = group.attachNewNode("veined-wing")
                    wings.append(wing)
                    wing.setPos(side * size * .035, 0, size * .05)
                    self._wing_mesh(wing, side, size, col, fore=True)
                    hind_col = tuple(c * .83 for c in col)
                    self._wing_mesh(wing, side, size, hind_col, fore=False)
                    veins = LineSegs("fine-wing-venation")
                    veins.setThickness(1.0)
                    veins.setColor(.94, .86, .69, .90)
                    for vx, vz in ((.18, .17), (.36, .35), (.61, .43), (.72, .30),
                                   (.30, -.14), (.42, -.32), (.22, -.42)):
                        veins.moveTo(0, -.009, size * .03)
                        veins.drawTo(side * size * vx, -.009, size * vz)
                    wing.attachNewNode(veins.create())
                    # Four pale-ringed eyespots make the wing markings readable
                    # at projector distance while keeping the membrane organic.
                    ring = self._sphere(wing, (size * .095, size * .018, size * .095),
                                        (.80, .72, .51), (side * size * .64, -.018, size * .40), 28)
                    self._sphere(wing, (size * .050, size * .014, size * .050),
                                 (.20, .24, .21), (side * size * .64, -.038, size * .40), 34)
                self._butterfly_wings.append(wings)
                self.entities.append(group)
                self.entities.append(group)
        elif key == "physics_rain":
            for i in range(game.N):
                group = self.root.attachNewNode("rain-particle")
                from games.physics_rain import BALL_COLORS
                c = BALL_COLORS[int(game.cidx[i])]
                self._sphere(group, (1, 1, 1), tuple(v / 255 for v in c), shininess=48)
                self.entities.append(group)
        elif key == "dandelion":
            from panda3d.core import LineSegs
            stem = LineSegs("curved-dandelion-stem")
            stem.setThickness(8)
            stem.setColor(.30, .39, .20, 1)
            for i in range(25):
                f = i / 24
                x = -58 * config.SCALE * (1 - f) + 12 * config.SCALE * math.sin(f * math.pi)
                y = self.height + 12 + (game.cy + game.head_r * .14 - self.height) * f
                px, _, pz = self._world(x + game.cx, y)
                if i == 0:
                    stem.moveTo(px, .08, pz)
                else:
                    stem.drawTo(px, .08, pz)
            self.entities.append(self.root.attachNewNode(stem.create()))
            head = self.root.attachNewNode("dandelion-head")
            self._sphere(head, (.19, .13, .19), (.49, .39, .23), shininess=12)
            self.entities.append(head)
            fan = LineSegs("pappus-filaments")
            fan.setThickness(1.1)
            fan.setColor(.78, .81, .70, .66)
            for j in range(14):
                a = math.tau * j / 14
                fan.moveTo(0, 0, 0)
                fan.drawTo(math.cos(a) * .48, math.sin(a) * .13, math.sin(a) * .40)
            self._pappus_template = self.root.attachNewNode(fan.create())
            self._pappus_template.setTransparency(True)
            self._pappus_template.hide()
            for sd in game.seeds:
                group = self.root.attachNewNode("dandelion-seed")
                size = .045 + .012 * sd.scale_idx
                self._sphere(group, (size, size, size * 2), (.68, .52, .31), (0, 0, -.1), 12)
                umbrella = self._pappus_template.copyTo(group)
                umbrella.show()
                umbrella.setPos(0, 0, .04)
                umbrella.setScale(.8 + .1 * sd.scale_idx)
                self.entities.append(group)

    def _sync_pond(self, game):
        for index, (group, koi) in enumerate(zip(self.entities, game.koi)):
            x, _, z = self._world(koi.x, koi.y)
            group.setPos(x, -.12, z)
            group.setH(-math.degrees(koi.h))
            group.setScale(max(.55, koi.size / 25 * 1.3))
            wag = math.sin(game.elapsed * 5.3 + koi.seed) * 18
            self._koi_tails[index].setH(wag)
        for node, pad in zip(self._water_nodes, game.pads):
            fx, fy, _, phase = pad
            x, _, z = self._world(fx * self.width, fy * self.height + math.sin(game.elapsed * .5 + phase) * 4, .24)
            node.setPos(x, .24, z)
            node.setH(math.sin(game.elapsed * .19 + phase) * 9)
        for node, ripple in zip(self._ripple_nodes, game.ripples):
            x, y, radius, max_radius, _ = ripple
            if radius <= 2 or max_radius <= 0:
                node.hide()
                continue
            wx, _, wz = self._world(x, y, -.05)
            rr = max(.015, radius * 18 / self.width)
            node.setPos(wx, -.05, wz)
            node.setScale(rr, 1, rr * self.height / self.width)
            fade = max(.05, 1 - radius / max_radius)
            node.setColorScale(.3, .55, .48, fade)
            node.show()
        for i, node in enumerate(self._food_nodes):
            if i >= len(game.food):
                node.hide()
                continue
            food = game.food[i]
            x, _, z = self._world(food[0], food[1], -.18)
            node.setPos(x, -.18, z + math.sin(game.elapsed * 2 + i) * .035)
            node.show()

    def _sync_butterflies(self, game):
        for group, wings, b in zip(self.entities, self._butterfly_wings, game.bf):
            x, _, z = self._world(b.x, b.y)
            group.setPos(x, -.18 - b.size * .025, z)
            group.setH(-math.degrees(b.ang))
            scale = max(.55, b.size / max(.001, config.SCALE))
            group.setScale(scale)
            flap = math.sin(b.phase) * 48
            wings[0].setH(-14 - flap)
            wings[1].setH(14 + flap)

    def _sync_rain(self, game):
        for i, (group, pos) in enumerate(zip(self.entities, game.pos)):
            x, _, z = self._world(pos[0], pos[1])
            r = max(.035, float(game.rad[i]) * 18 / self.width)
            group.setPos(x, -.12, z)
            group.setScale(r, r, r)
        # Hand-drawn ramps become slim, rounded 3D rails with their original
        # projected location; bright note borders remain on the wall plane.
        for node in self.entities[game.N:]:
            node.removeNode()
        del self.entities[game.N:]
        for stroke in game.strokes:
            pts = stroke["pts"]
            for a, b in zip(pts, pts[1:]):
                pa = self._world(*a, -.04)
                pb = self._world(*b, -.04)
                midpoint = tuple((pa[i] + pb[i]) * .5 for i in range(3))
                rail = self._sphere(self.root, (.5, .035, .035), (.16, .84, .87), midpoint, 60)
                dx, dz = pb[0] - pa[0], pb[2] - pa[2]
                rail.setH(-math.degrees(math.atan2(dz, dx)))
                rail.setXScale(max(.04, math.hypot(dx, dz) * .56))
                self.entities.append(rail)

    def _sync_dandelion(self, game):
        if len(self.entities) < 2:
            return
        self.entities[1].setPos(*self._world(game.cx + game.sway, game.cy, -.2))
        for group, sd in zip(self.entities[2:], game.seeds):
            x = sd.x if sd.detached else game.cx + sd.ox + game.sway
            y = sd.y if sd.detached else game.cy + sd.oy
            group.setPos(*self._world(x, y, -.06 + sd.depth * .025))
            group.setH(-math.degrees(sd.ang))
            group.setColorScale(1, 1, 1, 1 if sd.detached or sd.delay >= 0 else .92)

    def _sync_pointers(self, game):
        for node in self._pointer_nodes:
            node.removeNode()
        self._pointer_nodes = []
        for pointer in game.input.active:
            x, _, z = self._world(pointer.tip[0], pointer.tip[1], -.35)
            bead = self._sphere(self.root, (.09, .045, .09), tuple(c / 255 for c in pointer.color), (x, -.35, z), 65)
            self._pointer_nodes.append(bead)

    def render(self, game):
        if self.mode != game.key:
            self._build_scene(game)
        if game.key == "neon_pond":
            self._sync_pond(game)
        elif game.key == "butterflies":
            self._sync_butterflies(game)
        elif game.key == "physics_rain":
            self._sync_rain(game)
        elif game.key == "dandelion":
            self._sync_dandelion(game)
        self._pointer_nodes = getattr(self, "_pointer_nodes", [])
        self._sync_pointers(game)
        scene_mode = {"neon_pond": 0.0, "butterflies": 1.0,
                      "physics_rain": 2.0, "dandelion": 3.0}[game.key]
        self.background_plane.setShaderInput("time", float(game.elapsed))
        self.background_plane.setShaderInput("sceneMode", scene_mode)
        self.base.graphicsEngine.renderFrame()
        image = self.base.win.getScreenshot()
        raw = image.getRamImageAs("RGB")
        self.surface = pygame.image.frombuffer(raw, (self.width, self.height), "RGB").copy()
        return pygame.transform.flip(self.surface, False, True)

    def close(self):
        if self.base:
            self.base.destroy()
            self.base = None

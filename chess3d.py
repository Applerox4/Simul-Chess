"""3D SIMULTANEOUS chess, split screen (rules in simultaneous_rules.py).

Left half of the window:  White's view of the board
Right half of the window: Black's view of the board

Each turn both players pick a move in their own half. A planned move is shown
only in that player's half (a blue "ghost" piece), so the opponent can't see it.
When both have picked, both moves happen at once.

Install once:   pip install ursina
Run:            python chess3d.py

Controls (each half has its own camera)
  Esc            open the menu (undo, restart, aim dot, controls, main menu, exit)
The game opens on a title screen: Play, Options (aim dot, controls), Exit to desktop.
  Left mouse     click a piece, then click a square   (two clicks)
                 or press on a piece, hold, drag, release on a square
  Right mouse    hold and drag inside a half to rotate that view
  Middle mouse   hold and drag inside a half to pan that view
  Scroll wheel   zoom the half under the mouse
  U / R / D      undo turn / restart / aim dot
Every control except Esc can be changed in Menu -> Controls.
They are saved in controls.json next to this file.
"""
import json
import math
import os
import sys
import time
import traceback

# Where files live. When packaged into Chess.exe, the game's own files are unpacked to a
# temporary folder (BUNDLE_DIR), while settings and logs go next to the .exe (APP_DIR).
FROZEN = getattr(sys, 'frozen', False)
APP_DIR = os.path.dirname(os.path.abspath(sys.executable if FROZEN else __file__))
BUNDLE_DIR = getattr(sys, '_MEIPASS', APP_DIR)
BUNDLED_MODELS_DIR = os.path.join(BUNDLE_DIR, 'piece_models')   # models packed into the .exe


def _log_uncaught(exc_type, exc, tb):
    """Write any error that would close the game to crash_log.txt (the .exe has no terminal)."""
    try:
        with open(os.path.join(APP_DIR, 'crash_log.txt'), 'a', encoding='utf-8') as f:
            f.write(''.join(traceback.format_exception(exc_type, exc, tb)) + '\n')
    except OSError:
        pass
    sys.__excepthook__(exc_type, exc, tb)


sys.excepthook = _log_uncaught

from panda3d.core import BitMask32, Filename, NodePath, PerspectiveLens, Point2, Point3, WindowProperties
from ursina import (
    Ursina, Entity, Text, Button, DirectionalLight, AmbientLight,
    Cylinder, Cone, Vec2, Vec3, application, camera, color, curve, destroy, window,
)
from ursina.shaders import lit_with_shadows_shader

from chess_rules import WHITE, BLACK, opponent
from simultaneous_rules import SimultaneousGame

# ------------------------------------------------------------------ settings
LIGHT_SQUARE = color.hex('#e9d6b0')
DARK_SQUARE = color.hex('#9b6b43')
FRAME_COLOR = color.hex('#4a2f1d')
WHITE_PIECE = color.hex("#bebdb9")
BLACK_PIECE = color.hex('#303036')
SELECTED_COLOR = color.hex('#f2d649')
LAST_MOVE_COLOR = color.hex('#b5c86a')
CHECK_COLOR = color.hex('#e0524f')
MOVE_DOT_COLOR = color.hex('#3c8d5a')
CAPTURE_RING_COLOR = color.hex('#c0392b')
OWN_CAPTURE_RING_COLOR = color.hex('#9b59d0')   # capturing one of your own pieces
TURN_LABEL_COLOR = color.hex('#f2d649')
IDLE_LABEL_COLOR = color.hex('#8a8f99')
READY_LABEL_COLOR = color.hex('#5fd38a')
PLAN_COLOR = color.hex('#5aa9e6')          # marks the piece you plan to move
GHOST_COLORS = {WHITE: color.hex('#a9d8ff'), BLACK: color.hex('#24527d')}
COLLISION_COLOR = color.hex('#f08a3c')     # squares where two pieces destroyed each other

# True:  White can only choose moves in the left half, Black only in the right half.
# False: either side can be moved from either half.
ONLY_OWN_SIDE = True

SHADER = lit_with_shadows_shader

# ---- custom piece models (.obj)
# The game looks in this file's folder (and its sub-folders) for one .obj per piece,
# e.g. models/pawn.obj, Pawn/Pawn.obj or "white pawn.obj". Missing pieces use the
# built-in shapes. The terminal says which file was used for each piece.
USE_CUSTOM_MODELS = True
# If a model loads lying down or facing the wrong way, set its rotation here in
# degrees (x, y, z), e.g. 'knight': (0, 180, 0) or 'pawn': (-90, 0, 0).
# A piece listed here skips the automatic "stand it up" guess.
MODEL_ROTATION_FIX = {}
PIECE_NAMES = {'P': 'pawn', 'R': 'rook', 'N': 'knight', 'B': 'bishop', 'Q': 'queen', 'K': 'king'}
NAME_ALIASES = {'knight': ['horse'], 'rook': ['castle', 'tower']}
PIECE_HEIGHTS = {'P': 1.00, 'R': 1.30, 'N': 1.30, 'B': 1.44, 'Q': 1.41, 'K': 1.65}
MAX_PIECE_WIDTH = 0.8   # a square is 1 wide
SQUARE_TOP = 0.02   # height of the top surface of the squares
LIFT = 0.35         # how high a piece floats while being dragged
SNAP_TIME = 0.12    # seconds for the snap-to-centre animation
RESOLVE_TIME = 0.45 # seconds for both moves to play out at the end of a turn
FOV = 40            # vertical field of view of each camera, in degrees
START_DISTANCE = 15
START_TILT = 52

app = Ursina(borderless=False)
base = application.base
WINDOW_TITLE = 'Chess'   # the name shown on the window's title bar


def set_window_title(title):
    window.title = title
    props = WindowProperties()          # ask the 3D engine directly, which always works
    props.setTitle(title)
    base.win.requestProperties(props)


set_window_title(WINDOW_TITLE)
window.color = color.hex('#1d222b')

sun = DirectionalLight(shadows=True)
sun.look_at(Vec3(1, -2, 1.5))
AmbientLight(color=color.hex('#6a6a74'))


# ------------------------------------------------------------- coordinates
def square_to_world(square, y=SQUARE_TOP):
    """Centre of a board square in 3D space. Board is centred on (0, 0, 0)."""
    return Vec3(square[0] - 3.5, y, square[1] - 3.5)


def world_to_square(point):
    f, r = math.floor(point.x + 4), math.floor(point.z + 4)
    return (f, r) if 0 <= f < 8 and 0 <= r < 8 else None


def base_color(square):
    return LIGHT_SQUARE if (square[0] + square[1]) % 2 else DARK_SQUARE


def mouse_xy():
    """Mouse position over the whole window, -1..1 on both axes (None if outside)."""
    watcher = base.mouseWatcherNode
    if not watcher.hasMouse():
        return None
    m = watcher.getMouse()
    return m.x, m.y


def ray_hits_box(origin, direction, box_min, box_max):
    """Distance along the ray to an axis-aligned box, or None if it misses."""
    t_near, t_far = 0.0, float('inf')
    for i in range(3):
        if abs(direction[i]) < 1e-9:
            if origin[i] < box_min[i] or origin[i] > box_max[i]:
                return None
            continue
        t1 = (box_min[i] - origin[i]) / direction[i]
        t2 = (box_max[i] - origin[i]) / direction[i]
        if t1 > t2:
            t1, t2 = t2, t1
        t_near, t_far = max(t_near, t1), min(t_far, t2)
        if t_near > t_far:
            return None
    return t_near


def ray_hits_plane(origin, direction, y=0.0):
    """Point where the ray crosses the horizontal plane at height y."""
    if abs(direction.y) < 1e-9:
        return None
    t = (y - origin.y) / direction.y
    return origin + direction * t if t > 0 else None


# ------------------------------------------------------------- split screen
class View:
    """One half of the window: a camera orbiting the board."""

    def __init__(self, side, yaw, region, holder, cam_np, lens):
        self.side = side                  # WHITE or BLACK
        self.x0, self.x1 = region         # horizontal part of the window, 0..1
        self.cam_np, self.lens = cam_np, lens
        self.pivot = Entity(rotation=(START_TILT, yaw, 0))
        self.holder = holder
        holder.parent = self.pivot
        holder.position = (0, 0, -START_DISTANCE)
        holder.rotation = (0, 0, 0)
        self.rotating = self.panning = False
        self.last_mouse = None

    def contains(self, mx):
        u = (mx + 1) / 2
        return self.x0 <= u <= self.x1

    def update_lens(self):
        aspect = window.aspect_ratio * (self.x1 - self.x0)
        horizontal = 2 * math.degrees(math.atan(math.tan(math.radians(FOV / 2)) * aspect))
        self.cam_np.node().getLens().setFov(horizontal, FOV)

    def ray(self, mx, my):
        """Mouse ray through this view as (origin, direction) in world space."""
        u = (mx + 1) / 2
        rx = (u - self.x0) / (self.x1 - self.x0) * 2 - 1
        near, far = Point3(), Point3()
        lens = self.cam_np.node().getLens()      # the lens actually used for drawing
        lens.extrude(Point2(rx, my), near, far)
        n = to_world(base.render.getRelativePoint(self.cam_np, near))
        f = to_world(base.render.getRelativePoint(self.cam_np, far))
        return n, f - n

    def on_mouse_move(self, mx, my):
        if self.last_mouse is None:
            self.last_mouse = (mx, my)
            return
        dx, dy = mx - self.last_mouse[0], my - self.last_mouse[1]
        self.last_mouse = (mx, my)
        if self.rotating:
            self.pivot.rotation_y += dx * 220
            self.pivot.rotation_x = max(5, min(89, self.pivot.rotation_x - dy * 120))
        elif self.panning:
            right = self.pivot.right
            forward = Vec3(self.pivot.forward.x, 0, self.pivot.forward.z).normalized()
            speed = -self.holder.z * 0.5
            self.pivot.position -= right * dx * speed + forward * dy * speed

    def zoom(self, amount):
        self.holder.z = max(-40, min(-5, self.holder.z + amount))


# Left half: Ursina's main camera.
base.camNode.getDisplayRegion(0).setDimensions(0, 0.5, 0, 1)
left_view = View(WHITE, 0, (0, 0.5), camera, base.cam, base.camNode.getLens())

# Right half: a second camera.
right_lens = PerspectiveLens()
right_lens.setNearFar(0.1, 1000)
right_cam = base.makeCamera(base.win, sort=-1, displayRegion=(0.5, 1, 0, 1), lens=right_lens,
                            clearDepth=1, camName='black_cam')
right_holder = Entity()
right_cam.reparentTo(right_holder)
right_view = View(BLACK, 180, (0.5, 1), right_holder, right_cam, right_lens)

VIEWS = [left_view, right_view]

# Each camera gets its own "channel", so some objects can be shown in one half only.
VIEW_MASKS = {WHITE: BitMask32.bit(1), BLACK: BitMask32.bit(2)}
base.camNode.setCameraMask(VIEW_MASKS[WHITE])
right_cam.node().setCameraMask(VIEW_MASKS[BLACK])


def make_private(entity, side):
    """Show an object only in `side`'s half of the screen."""
    NodePath.hide(entity, VIEW_MASKS[opponent(side)])
    return entity


def _detect_axis_swap():
    """Check whether engine coordinates need Y and Z swapped to match Ursina's.

    Compares where the engine says the left camera is with where Ursina says it is.
    """
    p = base.render.getRelativePoint(base.cam, Point3(0, 0, 0))
    w = camera.world_position
    direct = abs(p.x - w.x) + abs(p.y - w.y) + abs(p.z - w.z)
    swapped = abs(p.x - w.x) + abs(p.z - w.y) + abs(p.y - w.z)
    return swapped < direct


SWAP_YZ = _detect_axis_swap()


def to_world(p):
    """Engine point -> Ursina world point."""
    return Vec3(p.x, p.z, p.y) if SWAP_YZ else Vec3(p.x, p.y, p.z)


def view_under_mouse(mx):
    return left_view if mx < 0 else right_view


# ------------------------------------------------------------------- board
board_base = Entity(model='cube', color=FRAME_COLOR, scale=(9.2, 0.4, 9.2), y=-0.2, shader=SHADER)
tiles = {}
for f in range(8):
    for r in range(8):
        tiles[(f, r)] = Entity(model='cube', color=base_color((f, r)), scale=(1, SQUARE_TOP, 1),
                               position=(f - 3.5, SQUARE_TOP / 2, r - 3.5), shader=SHADER)


# ------------------------------------------------------------ piece models
def _with_normals(mesh):
    try:
        mesh.generate_normals(smooth=False)
    except Exception:
        pass
    return mesh


def _part(parent, model, col, **kwargs):
    return Entity(parent=parent, model=model, color=col, shader=SHADER, **kwargs)


def _cyl(parent, col, radius, height, y):
    return _part(parent, _with_normals(Cylinder(resolution=24, radius=radius, height=height)), col, y=y)


def _cone(parent, col, radius, height, y):
    return _part(parent, _with_normals(Cone(resolution=24, radius=radius, height=height)), col, y=y)


def build_piece_model(parent, kind, col):
    """Builds a piece out of simple shapes. Returns its height."""
    _cyl(parent, col, 0.33, 0.07, 0)
    _cyl(parent, col, 0.28, 0.06, 0.07)

    if kind == 'P':
        _cone(parent, col, 0.2, 0.42, 0.13)
        _cyl(parent, col, 0.15, 0.04, 0.4)
        _part(parent, 'sphere', col, y=0.53, scale=0.25)
        return 0.66

    if kind == 'R':
        _cyl(parent, col, 0.21, 0.5, 0.13)
        _cyl(parent, col, 0.25, 0.14, 0.63)
        for i in range(4):
            a = math.radians(45 + 90 * i)
            _part(parent, 'cube', col, position=(0.17 * math.cos(a), 0.81, 0.17 * math.sin(a)),
                  scale=0.1, rotation_y=-math.degrees(a))
        return 0.86

    if kind == 'N':   # head faces +z (towards the opponent); black is rotated 180°
        _cyl(parent, col, 0.22, 0.22, 0.13)
        _part(parent, 'cube', col, position=(0, 0.5, -0.03), scale=(0.22, 0.42, 0.3), rotation_x=-12)
        _part(parent, 'cube', col, position=(0, 0.66, 0.12), scale=(0.2, 0.17, 0.4))
        _part(parent, 'cube', col, position=(0.06, 0.8, -0.07), scale=(0.05, 0.1, 0.05))
        _part(parent, 'cube', col, position=(-0.06, 0.8, -0.07), scale=(0.05, 0.1, 0.05))
        return 0.86

    if kind == 'B':
        _cone(parent, col, 0.2, 0.5, 0.13)
        _cyl(parent, col, 0.16, 0.04, 0.52)
        _part(parent, 'sphere', col, y=0.7, scale=(0.24, 0.34, 0.24))
        _part(parent, 'sphere', col, y=0.9, scale=0.08)
        return 0.95

    if kind == 'Q':
        _cone(parent, col, 0.23, 0.6, 0.13)
        _cyl(parent, col, 0.17, 0.05, 0.62)
        _cyl(parent, col, 0.19, 0.12, 0.67)
        for i in range(8):
            a = math.radians(45 * i)
            _part(parent, 'sphere', col, position=(0.16 * math.cos(a), 0.8, 0.16 * math.sin(a)), scale=0.06)
        _part(parent, 'sphere', col, y=0.86, scale=0.13)
        return 0.93

    # King
    _cone(parent, col, 0.24, 0.65, 0.13)
    _cyl(parent, col, 0.18, 0.05, 0.68)
    _cyl(parent, col, 0.2, 0.12, 0.73)
    _part(parent, 'cube', col, y=0.98, scale=(0.06, 0.26, 0.06))
    _part(parent, 'cube', col, y=1.0, scale=(0.18, 0.06, 0.06))
    return 1.11


# ------------------------------------------------------------ custom models
def find_model_files(root):
    """Find one .obj file per piece type under `root`. Returns {kind: path}."""
    candidates = []
    root_depth = root.rstrip(os.sep).count(os.sep)
    for folder, dirs, files in os.walk(root):
        dirs[:] = [d for d in dirs if not d.startswith('.') and d not in ('__pycache__', 'venv', 'build', 'dist')]
        if folder.count(os.sep) - root_depth >= 3:
            dirs[:] = []
        for f in files:
            if f.lower().endswith('.obj'):
                candidates.append(os.path.join(folder, f))
    found = {}
    for kind, name in PIECE_NAMES.items():
        names = [name] + NAME_ALIASES.get(name, [])
        best, best_score = None, 0
        for path in candidates:
            stem = os.path.splitext(os.path.basename(path))[0].lower()
            parent = os.path.basename(os.path.dirname(path)).lower()
            score = 0
            for n in names:
                if stem == n:
                    score = max(score, 4)
                elif parent == n:
                    score = max(score, 3)
                elif n in stem.replace('_', ' ').replace('-', ' ').split():
                    score = max(score, 2)
                elif n in stem or n in parent:
                    score = max(score, 1)
            if name == 'king' and 'kingside' in stem:
                score = 0
            if score > best_score or (score == best_score and score and len(path) < len(best)):
                best, best_score = path, score
        if best:
            found[kind] = best
    return found


def _bounds_in_world(node):
    lo, hi = NodePath.getTightBounds(node, base.render)
    a, b = to_world(lo), to_world(hi)
    return (Vec3(min(a.x, b.x), min(a.y, b.y), min(a.z, b.z)),
            Vec3(max(a.x, b.x), max(a.y, b.y), max(a.z, b.z)))


def prepare_model(kind, path):
    """Load an .obj and work out how to stand it up, size it and centre it on a square."""
    template = base.loader.loadModel(Filename.fromOsSpecific(path), noCache=True)
    if template is None or template.isEmpty():
        raise ValueError('the file loaded but contained nothing')
    name = PIECE_NAMES[kind]
    probe = Entity()
    template.copyTo(probe)
    options = [MODEL_ROTATION_FIX[name]] if name in MODEL_ROTATION_FIX else \
        [(0, 0, 0), (-90, 0, 0), (90, 0, 0), (0, 0, 90)]
    best = None
    for rotation in options:          # guess: pieces are taller than they are wide
        probe.rotation = rotation
        lo, hi = _bounds_in_world(probe)
        size = hi - lo
        tallness = size.y / max(size.x, size.z, 1e-6)
        if best is None or tallness > best[0] + 0.05:
            best = (tallness, rotation, lo, hi)
    destroy(probe)
    _, rotation, lo, hi = best
    size = hi - lo
    if size.y <= 0:
        raise ValueError('the model has no height')
    scale = min(PIECE_HEIGHTS[kind] / size.y, MAX_PIECE_WIDTH / max(size.x, size.z, 1e-6))
    centre_x, centre_z = (lo.x + hi.x) / 2, (lo.z + hi.z) / 2
    offset = Vec3(-centre_x * scale, -lo.y * scale, -centre_z * scale)
    return {'template': template, 'rotation': rotation, 'scale': scale,
            'offset': offset, 'height': size.y * scale}


def load_custom_models():
    if not USE_CUSTOM_MODELS:
        return {}
    # Models next to the game (or the .exe) win; the .exe's packed-in models fill the gaps.
    found = {}
    roots = [APP_DIR] + ([BUNDLED_MODELS_DIR] if FROZEN and os.path.isdir(BUNDLED_MODELS_DIR) else [])
    for root in roots:
        for kind, path in find_model_files(root).items():
            found.setdefault(kind, path)
    models = {}

    def shown(path):
        for root in roots:
            if path.startswith(root):
                return os.path.relpath(path, root)
        return path

    print('Custom piece models:')
    for kind, name in PIECE_NAMES.items():
        path = found.get(kind)
        if not path:
            print(f'  {name:7} not found - using the built-in shape')
            continue
        try:
            models[kind] = prepare_model(kind, path)
            info = models[kind]
            print(f'  {name:7} {shown(path)}  (rotation {info["rotation"]})')
        except Exception as e:
            print(f'  {name:7} could not load {shown(path)}: {e} - using the built-in shape')
    return models


def build_custom_model(parent, info, col):
    part = Entity(parent=parent, shader=SHADER)
    info['template'].copyTo(part)
    part.rotation = info['rotation']
    part.scale = info['scale']
    part.position = info['offset']
    NodePath.setTextureOff(part, 1)      # use the game's white/black colours instead
    NodePath.setMaterialOff(part, 1)
    NodePath.setColor(part, col, 1)
    # Draw both sides of every face. Models exported from CAD programs often have some
    # faces pointing inwards; those faces are skipped otherwise and the piece looks hollow.
    NodePath.setTwoSided(part, True, 1)
    NodePath.setTransparency(part, 0, 1)
    return info['height']


CUSTOM_MODELS = {}   # filled in just before the game starts


class Piece(Entity):
    HALF_WIDTH = 0.33

    def __init__(self, code, square, tint=None):
        super().__init__(position=square_to_world(square))
        self.code = code            # e.g. 'wQ'
        self.square = square
        col = tint or (WHITE_PIECE if code[0] == WHITE else BLACK_PIECE)
        if code[1] in CUSTOM_MODELS:
            self.height = build_custom_model(self, CUSTOM_MODELS[code[1]], col)
        else:
            self.height = build_piece_model(self, code[1], col)
        if code[0] != WHITE:
            self.rotation_y = 180

    def ray_distance(self, origin, direction):
        w = self.HALF_WIDTH
        p = self.position
        return ray_hits_box(origin, direction, Vec3(p.x - w, p.y, p.z - w),
                            Vec3(p.x + w, p.y + self.height, p.z + w))

    def snap_to(self, square, animate=True, duration=SNAP_TIME):
        """Move to the exact centre of a square and stay there."""
        self.square = square
        target = square_to_world(square)
        if animate:
            self.animate_position(target, duration=duration, curve=curve.out_quad)
        else:
            self.position = target


# -------------------------------------------------------------- controller
# ---- remappable controls
# (action, label in the Controls screen, group). Two actions in the same group
# can't share a key; promotion keys only matter while the promotion menu is open.
CONTROL_LIST = [
    ('select', 'Select / move piece', 'board'),
    ('rotate', 'Rotate view (hold)', 'board'),
    ('pan', 'Pan view (hold)', 'board'),
    ('zoom_in', 'Zoom in', 'board'),
    ('zoom_out', 'Zoom out', 'board'),
    ('undo', 'Undo turn', 'board'),
    ('restart', 'Restart game', 'board'),
    ('aim_dot', 'Toggle aim dot', 'board'),
    ('promote_Q', 'Promote: Queen', 'promotion'),
    ('promote_R', 'Promote: Rook', 'promotion'),
    ('promote_B', 'Promote: Bishop', 'promotion'),
    ('promote_N', 'Promote: Knight', 'promotion'),
]
DEFAULT_CONTROLS = {
    'select': 'left mouse', 'rotate': 'right mouse', 'pan': 'middle mouse',
    'zoom_in': 'scroll up', 'zoom_out': 'scroll down',
    'undo': 'u', 'restart': 'r', 'aim_dot': 'd',
    'promote_Q': 'q', 'promote_R': 'r', 'promote_B': 'b', 'promote_N': 'n',
}
HOLD_ACTIONS = {'select', 'rotate', 'pan'}   # need a press AND a release
CONTROLS_FILE = os.path.join(APP_DIR, 'controls.json')
MENU_KEY = 'escape'                          # fixed, so you can never lock yourself out

MENU_BG = color.hex('#1b1f27')
MENU_BUTTON = color.hex('#3a4558')
MENU_BUTTON_ACTIVE = color.hex('#8a6d1f')
MENU_BUTTON_DANGER = color.hex('#5a3a3a')


def load_controls():
    controls = dict(DEFAULT_CONTROLS)
    try:
        with open(CONTROLS_FILE, encoding='utf-8') as f:
            saved = json.load(f)
        controls.update({k: v for k, v in saved.items() if k in DEFAULT_CONTROLS and isinstance(v, str)})
    except (OSError, ValueError):
        pass
    return controls


def save_controls(controls):
    try:
        with open(CONTROLS_FILE, 'w', encoding='utf-8') as f:
            json.dump(controls, f, indent=2)
    except OSError:
        pass


def key_display(name):
    """Readable name for a key, e.g. 'left mouse' -> 'Left mouse', 'u' -> 'U'."""
    names = {'escape': 'Esc', 'space': 'Space', 'enter': 'Enter', 'backspace': 'Backspace',
             'left control': 'Left Ctrl', 'right control': 'Right Ctrl', 'tab': 'Tab'}
    if name in names:
        return names[name]
    return name.upper() if len(name) == 1 else name.capitalize()


def normalize_key(key):
    """Turn an input event into a bindable key name, or None to ignore it."""
    if key in ('scroll up', 'scroll down'):
        return key
    if key.endswith(' up') or key.endswith(' hold') or key in ('double click', MENU_KEY):
        return None
    if key.endswith(' down'):
        return key[:-len(' down')]
    return key

SIDE_NAMES = {WHITE: 'White', BLACK: 'Black'}


def flat_marker(square, col, side, scale=(1, 0.01, 1), y=SQUARE_TOP + 0.004, model='cube'):
    """A marker on a square that only `side` can see."""
    return make_private(Entity(model=model, color=col, scale=scale,
                               position=square_to_world(square, y), shader=SHADER), side)


def vanish(entity, delay=0.0):
    """Sink a lost piece down through the board, then delete it.

    (Never shrink a piece to almost nothing: the 3D engine's maths breaks on
    near-zero sizes and the game crashes with "has_mat()".)
    """
    entity.animate('y', -1.5, duration=0.35, delay=delay, curve=curve.in_quad)
    destroy(entity, delay=delay + 0.4)


class Controller(Entity):
    PROMOTION_CHOICES = [('Q', 'Queen'), ('R', 'Rook'), ('B', 'Bishop'), ('N', 'Knight')]

    def __init__(self):
        super().__init__()
        self.game = SimultaneousGame()
        self.pieces = {}                              # square -> real Piece on the board
        self.plans = {WHITE: None, BLACK: None}       # each side's chosen Move
        self.plan_visuals = {WHITE: [], BLACK: []}    # ghost pieces/markers showing the plan
        self.selection_visuals = []                   # dots for the piece being chosen
        self.selected = None          # real Piece someone is choosing a move for
        self.selected_side = None
        self.active_view = None       # the half that piece was picked in
        self.targets = {}             # possible destination square -> Move
        self.dragging = False
        self.drag_ghost = None        # private copy that follows the mouse while dragging
        self.drag_offset = None
        self.was_selected = False
        self.pending_promotion = None   # (side, start, end) while the menu is open
        self.promotion_ui = []
        self.controls = load_controls()
        self.menu_root = None         # the Esc menu while it is open
        self.menu_screen = None       # 'main' or 'controls'
        self.capturing = None         # action waiting for a new key in the Controls screen
        self.capture_time = 0
        # Test marker (toggle with D): shows where the game thinks the mouse points.
        self.aim_dot = Entity(model='sphere', color=color.hex('#ff3df2'), scale=0.15, enabled=False)
        self.options_return = 'title'  # where Back goes from the Options screen
        self.controls_return = 'main'  # where Back goes from the Controls screen
        self.build_hud()
        self.rebuild()
        self.show_title()              # the game opens on the title screen

    # ---- on-screen text
    def build_hud(self):
        half = window.aspect_ratio / 2
        Entity(parent=camera.ui, model='quad', color=color.black, scale=(0.006, 1))  # divider
        self.labels, self.status = {}, {}
        for side, x in ((WHITE, -half), (BLACK, 0)):
            self.labels[side] = Text(SIDE_NAMES[side].upper(), position=(x + 0.03, 0.47), scale=1.6)
            self.status[side] = Text('', position=(x + 0.03, 0.42), scale=1.1)

    def side_ready(self, side):
        return self.plans[side] is not None or not self.game.has_moves(side)

    # ---- drawing
    def rebuild(self):
        """Recreate every piece from the rules engine's board and forget any plans."""
        self.clear_selection()
        for side in (WHITE, BLACK):
            self.clear_plan(side)
        for piece in self.pieces.values():
            destroy(piece)
        self.pieces = {sq: Piece(code, sq) for sq, code in self.game.board.items()}
        self.refresh()

    def refresh(self):
        game = self.game
        for sq, tile in tiles.items():
            tile.color = base_color(sq)
        last = game.last_turn
        if last:
            for m in last.moves.values():
                if m:
                    tiles[m.start].color = LAST_MOVE_COLOR
                    tiles[m.end].color = LAST_MOVE_COLOR
            for sq in last.collisions:
                tiles[sq].color = COLLISION_COLOR
        for side in (WHITE, BLACK):
            if not game.result and game.king_in_danger(side):
                tiles[game.king_square(side)].color = CHECK_COLOR

        for side in (WHITE, BLACK):
            other = opponent(side)
            if game.result:
                self.labels[side].color = IDLE_LABEL_COLOR
                self.status[side].text = game.result
                continue
            ready = self.side_ready(side)
            self.labels[side].color = READY_LABEL_COLOR if ready else TURN_LABEL_COLOR
            if self.plans[side]:
                mine = 'Move chosen (you can still change it)'
            elif not game.has_moves(side):
                mine = 'No possible moves - you pass'
            else:
                mine = 'Choose your move'
            theirs = 'ready' if self.side_ready(other) else 'still choosing'
            self.status[side].text = f'Turn {game.turn_number}: {mine}\n{SIDE_NAMES[other]} is {theirs}'

    def select(self, piece, side):
        self.clear_selection()
        self.selected, self.selected_side = piece, side
        self.targets = {m.end: m for m in self.game.legal_moves_from(piece.square)}
        vis = [flat_marker(piece.square, SELECTED_COLOR, side)]
        for sq, move in self.targets.items():
            target = self.pieces.get(sq)
            if target:   # ring around a piece that can be captured (purple = your own)
                ring = OWN_CAPTURE_RING_COLOR if target.code[0] == side else CAPTURE_RING_COLOR
                vis.append(flat_marker(sq, ring, side, scale=(0.85, 0.02, 0.85),
                                       y=SQUARE_TOP + 0.012, model='sphere'))
            else:
                vis.append(flat_marker(sq, MOVE_DOT_COLOR, side, scale=(0.26, 0.03, 0.26),
                                       y=SQUARE_TOP + 0.015, model='sphere'))
        self.selection_visuals = vis

    def clear_selection(self):
        self.selected = self.selected_side = None
        self.targets = {}
        for v in self.selection_visuals:
            destroy(v)
        self.selection_visuals = []

    def clear_plan(self, side):
        self.plans[side] = None
        for v in self.plan_visuals[side]:
            destroy(v)
        self.plan_visuals[side] = []

    # ---- mouse picking
    def square_at(self, view, mx, my):
        """The square under the mouse in a view: a piece's square if a piece is hit."""
        origin, direction = view.ray(mx, my)
        best, best_t = None, float('inf')
        for piece in self.pieces.values():
            if piece.enabled:
                t = piece.ray_distance(origin, direction)
                if t is not None and t < best_t:
                    best, best_t = piece.square, t
        if best is not None:
            return best
        point = ray_hits_plane(origin, direction, 0)
        return world_to_square(point) if point is not None else None

    # ---- error safety net: log problems instead of closing the game
    def report_error(self):
        details = traceback.format_exc()
        print(details)
        log_path = os.path.join(APP_DIR, 'crash_log.txt')
        try:
            with open(log_path, 'a', encoding='utf-8') as f:
                f.write(details + '\n')
        except OSError:
            pass
        if not getattr(self, 'error_text', None):
            self.error_text = Text('Something went wrong - details saved in crash_log.txt',
                                   origin=(0, 0), y=-0.3, scale=1.3, color=color.hex('#ff6b6b'))

    def input(self, key):
        try:
            self.handle_input(key)
        except Exception:
            self.report_error()

    def update(self):
        try:
            self.handle_update()
        except Exception:
            self.report_error()

    def pressed(self, key, action):
        bound = self.controls[action]
        return key == bound or key == bound + ' down'

    def released(self, key, action):
        return key == self.controls[action] + ' up'

    def handle_input(self, key):
        if self.capturing:              # Controls screen is waiting for a new key
            self.capture_key(key)
            return
        if key == MENU_KEY:
            if self.pending_promotion:
                self.cancel_promotion()
            elif self.menu_screen:
                self.menu_back()
            else:
                self.open_menu()
            return
        if self.menu_screen:            # the menu blocks everything else
            return
        if self.pending_promotion:      # the promotion menu blocks the board
            for code, _ in self.PROMOTION_CHOICES:
                if self.pressed(key, 'promote_' + code):
                    self.choose_promotion(code)
                    return
            self.camera_input(key)
            return
        if self.pressed(key, 'select'):
            self.on_press()
        elif self.released(key, 'select'):
            self.on_release()
        elif self.pressed(key, 'undo') and not self.dragging:
            self.undo_turn()
        elif self.pressed(key, 'restart') and not self.dragging:
            self.restart_game()
        elif self.pressed(key, 'aim_dot'):
            self.aim_dot.enabled = not self.aim_dot.enabled
        self.camera_input(key)

    def camera_input(self, key):
        pos = mouse_xy()
        if (self.pressed(key, 'rotate') or self.pressed(key, 'pan')) and pos:
            view = view_under_mouse(pos[0])
            view.rotating = self.pressed(key, 'rotate')
            view.panning = self.pressed(key, 'pan')
            view.last_mouse = pos
        elif self.released(key, 'rotate') or self.released(key, 'pan'):
            for view in VIEWS:
                view.rotating = view.panning = False
        elif self.pressed(key, 'zoom_in') and pos:
            view_under_mouse(pos[0]).zoom(1.2)
        elif self.pressed(key, 'zoom_out') and pos:
            view_under_mouse(pos[0]).zoom(-1.2)

    def undo_turn(self):
        if self.game.undo():
            self.rebuild()

    def restart_game(self):
        self.game.reset()
        self.rebuild()

    # ---- Esc menu
    def safe(self, fn):
        """Wrap a button action so an error is logged instead of closing the game."""
        def run():
            try:
                fn()
            except Exception:
                self.report_error()
        return run

    def cancel_drag(self):
        if self.drag_ghost:
            destroy(self.drag_ghost)
        self.drag_ghost = None
        self.dragging = False
        for view in VIEWS:
            view.rotating = view.panning = False

    def clear_menu(self):
        if self.menu_root:
            destroy(self.menu_root)
        self.menu_root = None

    def open_menu(self):
        self.cancel_drag()
        self.show_main_menu()

    def close_menu(self):
        self.capturing = None
        self.clear_menu()
        self.menu_screen = None

    def menu_button(self, root, text, y, action, x=0, width=0.4, height=0.065, col=MENU_BUTTON):
        return Button(text=text, parent=root, x=x, y=y, scale=(width, height), color=col,
                      on_click=self.safe(action))

    def menu_back(self):
        """What Esc does on each menu screen."""
        screen = self.menu_screen
        if screen == 'title':
            return                                   # nowhere to go back to
        if screen == 'options':
            self.show_title() if self.options_return == 'title' else self.show_main_menu()
        elif screen == 'controls':
            self.show_options() if self.controls_return == 'options' else self.show_main_menu()
        else:
            self.close_menu()

    # ---- title screen (shown when the game starts)
    def show_title(self):
        self.cancel_drag()
        self.clear_menu()
        self.menu_screen = 'title'
        root = Entity(parent=camera.ui, z=-5)
        Entity(parent=root, model='quad', color=window.color,          # covers the board
               scale=(window.aspect_ratio * 1.1, 1.1), z=2)
        Text('CHESS', parent=root, origin=(0, 0), y=0.24, scale=5)
        Text('Simultaneous chess for two players', parent=root, origin=(0, 0), y=0.13,
             scale=1.1, color=color.light_gray)
        items = [
            ('Play', self.close_menu, MENU_BUTTON),
            ('Options', lambda: self.show_options('title'), MENU_BUTTON),
            ('Exit to desktop', application.quit, MENU_BUTTON_DANGER),
        ]
        for i, (label, action, col) in enumerate(items):
            self.menu_button(root, label, 0.0 - i * 0.09, action, width=0.42, height=0.07, col=col)
        self.menu_root = root

    # ---- Options screen (from the title screen)
    def show_options(self, back_to=None):
        if back_to:
            self.options_return = back_to
        self.clear_menu()
        self.menu_screen = 'options'
        root = Entity(parent=camera.ui, z=-5)
        if self.options_return == 'title':
            Entity(parent=root, model='quad', color=window.color,
                   scale=(window.aspect_ratio * 1.1, 1.1), z=2)
        Entity(parent=root, model='quad', color=MENU_BG, scale=(0.55, 0.5), z=1)
        Text('Options', parent=root, origin=(0, 0), y=0.18, scale=1.8)
        items = [
            (f'Aim dot: {"On" if self.aim_dot.enabled else "Off"}', self.options_toggle_aim, MENU_BUTTON),
            ('Controls...', lambda: self.show_controls('options'), MENU_BUTTON),
            ('Back', self.menu_back, MENU_BUTTON),
        ]
        for i, (label, action, col) in enumerate(items):
            self.menu_button(root, label, 0.08 - i * 0.08, action, col=col)
        self.menu_root = root

    def options_toggle_aim(self):
        self.aim_dot.enabled = not self.aim_dot.enabled
        self.show_options()

    # ---- in-game menu (Esc)
    def show_main_menu(self):
        self.clear_menu()
        self.menu_screen = 'main'
        root = Entity(parent=camera.ui, z=-5)
        Entity(parent=root, model='quad', color=MENU_BG, scale=(0.55, 0.74), z=1)
        Text('Menu', parent=root, origin=(0, 0), y=0.31, scale=1.8)
        items = [
            ('Resume', self.close_menu, MENU_BUTTON),
            ('Undo turn', self.menu_undo, MENU_BUTTON),
            ('Restart game', self.menu_restart, MENU_BUTTON),
            (f'Aim dot: {"On" if self.aim_dot.enabled else "Off"}', self.menu_toggle_aim, MENU_BUTTON),
            ('Controls...', lambda: self.show_controls('main'), MENU_BUTTON),
            ('Main menu', self.show_title, MENU_BUTTON),
            ('Exit to desktop', application.quit, MENU_BUTTON_DANGER),
        ]
        for i, (label, action, col) in enumerate(items):
            self.menu_button(root, label, 0.21 - i * 0.08, action, col=col)
        self.menu_root = root

    def menu_undo(self):
        self.undo_turn()
        self.close_menu()

    def menu_restart(self):
        self.restart_game()
        self.close_menu()

    def menu_toggle_aim(self):
        self.aim_dot.enabled = not self.aim_dot.enabled
        self.show_main_menu()

    # ---- Controls screen (remapping)
    def show_controls(self, back_to=None):
        if back_to:
            self.controls_return = back_to
        self.clear_menu()
        self.menu_screen = 'controls'
        root = Entity(parent=camera.ui, z=-5)
        if self.controls_return == 'options' and self.options_return == 'title':
            Entity(parent=root, model='quad', color=window.color,
                   scale=(window.aspect_ratio * 1.1, 1.1), z=2)
        Entity(parent=root, model='quad', color=MENU_BG, scale=(0.9, 0.94), z=1)
        Text('Controls', parent=root, origin=(0, 0), y=0.42, scale=1.6)
        Text('Click a control, then press the new key or mouse button.  Esc cancels.',
             parent=root, origin=(0, 0), y=0.375, scale=0.8, color=color.light_gray)
        y = 0.32
        last_group = None
        for action, label, group in CONTROL_LIST:
            if last_group and group != last_group:
                y -= 0.02                   # small gap before the promotion keys
            last_group = group
            Text(label, parent=root, origin=(-0.5, 0), x=-0.38, y=y, scale=0.95)
            waiting = self.capturing == action
            self.menu_button(root, 'Press a key...' if waiting else key_display(self.controls[action]),
                             y, lambda a=action: self.start_capture(a), x=0.2, width=0.3, height=0.042,
                             col=MENU_BUTTON_ACTIVE if waiting else MENU_BUTTON)
            y -= 0.048
        self.menu_button(root, 'Reset to defaults', y - 0.03, self.reset_controls, x=-0.16,
                         width=0.28, height=0.05, col=MENU_BUTTON_DANGER)
        self.menu_button(root, 'Back', y - 0.03, self.menu_back, x=0.16, width=0.28, height=0.05)
        self.menu_root = root

    def start_capture(self, action):
        self.capturing = action
        self.capture_time = time.time()
        self.show_controls()

    def capture_key(self, key):
        if time.time() - self.capture_time < 0.15:   # ignore the click that started it
            return
        if key == MENU_KEY:
            self.capturing = None
            self.show_controls()
            return
        name = normalize_key(key)
        if name is None:
            return
        action = self.capturing
        if action in HOLD_ACTIONS and name.startswith('scroll'):
            return                                    # scrolling can't be held down
        group = next(g for a, _, g in CONTROL_LIST if a == action)
        for other, _, other_group in CONTROL_LIST:    # already used? swap the two
            if other != action and other_group == group and self.controls[other] == name:
                self.controls[other] = self.controls[action]
        self.controls[action] = name
        self.capturing = None
        save_controls(self.controls)
        self.show_controls()

    def reset_controls(self):
        self.controls = dict(DEFAULT_CONTROLS)
        save_controls(self.controls)
        self.show_controls()

    def on_press(self):
        pos = mouse_xy()
        if self.dragging or pos is None or self.game.result:
            return
        view = view_under_mouse(pos[0])
        square = self.square_at(view, *pos)

        # Second click of a click-click choice (in the same half the piece was picked in).
        if self.selected and square in self.targets and view is self.active_view:
            self.choose(self.selected_side, self.selected.square, square)
            return

        piece = self.pieces.get(square) if square else None
        allowed = piece is not None and (not ONLY_OWN_SIDE or piece.code[0] == view.side)
        if allowed:
            self.was_selected = piece is self.selected
            if not self.was_selected:
                self.select(piece, piece.code[0])
            self.active_view = view
            self.start_drag(pos)
        else:
            self.clear_selection()
            self.refresh()

    def start_drag(self, pos):
        """Drag a private copy of the piece; the real piece stays put until the turn ends."""
        self.dragging = True
        piece, side = self.selected, self.selected_side
        ghost = make_private(Piece(piece.code, piece.square, tint=GHOST_COLORS[side]), side)
        ghost.y = LIFT
        self.drag_ghost = ghost
        origin, direction = self.active_view.ray(*pos)
        point = ray_hits_plane(origin, direction, 0)
        self.drag_offset = (Vec3(ghost.x - point.x, 0, ghost.z - point.z)
                            if point is not None else Vec3(0, 0, 0))

    def handle_update(self):
        for view in VIEWS:
            view.update_lens()
        pos = mouse_xy()
        if pos is None:
            return
        for view in VIEWS:
            if view.rotating or view.panning:
                view.on_mouse_move(*pos)
        if self.aim_dot.enabled:
            origin, direction = view_under_mouse(pos[0]).ray(*pos)
            point = ray_hits_plane(origin, direction, 0)
            if point is not None:
                self.aim_dot.position = point + Vec3(0, 0.08, 0)
        if self.dragging and self.drag_ghost:
            origin, direction = self.active_view.ray(*pos)
            point = ray_hits_plane(origin, direction, 0)
            if point is not None:
                self.drag_ghost.position = Vec3(point.x + self.drag_offset.x, LIFT,
                                                point.z + self.drag_offset.z)

    def on_release(self):
        if not self.dragging:
            return
        self.dragging = False
        ghost, self.drag_ghost = self.drag_ghost, None
        if ghost is None:
            return
        target = world_to_square(ghost.position)
        destroy(ghost)
        if self.selected is None:
            return
        start = self.selected.square

        if target == start:
            # A plain click: stay selected and wait for the second click.
            if self.was_selected:          # clicking the selected piece again un-selects it
                self.clear_selection()
            self.refresh()
        elif target in self.targets:
            self.choose(self.selected_side, start, target)
        else:                              # not a possible move
            self.clear_selection()
            self.refresh()

    # ---- choosing a move
    def choose(self, side, start, end):
        planned = self.targets.get(end)
        if planned is None:
            return
        if planned.promotion:   # pawn reaches the last rank: ask which piece first
            self.ask_promotion(side, start, end)
            return
        self.set_plan(side, planned)

    def set_plan(self, side, move):
        """Remember a side's move and show it (to that side only) as a ghost piece."""
        self.clear_selection()
        self.clear_plan(side)
        self.plans[side] = move
        code = side + move.promotion if move.promotion else move.piece
        tint = GHOST_COLORS[side]
        vis = [flat_marker(move.start, PLAN_COLOR, side),
               make_private(Piece(code, move.end, tint=tint), side)]
        if move.rook_start is not None:
            vis += [flat_marker(move.rook_start, PLAN_COLOR, side),
                    make_private(Piece(side + 'R', move.rook_end, tint=tint), side)]
        self.plan_visuals[side] = vis
        self.refresh()
        if self.side_ready(WHITE) and self.side_ready(BLACK):
            self.resolve_turn()

    # ---- promotion menu
    def ask_promotion(self, side, start, end):
        self.clear_selection()
        self.pending_promotion = (side, start, end)
        half = window.aspect_ratio / 2
        root = Entity(parent=camera.ui, x=-half / 2 if side == WHITE else half / 2)
        Entity(parent=root, model='quad', color=color.hex('#1b1f27'), scale=(0.46, 0.46), z=1)
        Text('Promote pawn to:', parent=root, origin=(0, 0), y=0.17, scale=1.3)
        for i, (code, name) in enumerate(self.PROMOTION_CHOICES):
            shortcut = key_display(self.controls['promote_' + code])
            Button(text=f'{name}   ({shortcut})', parent=root, scale=(0.36, 0.06),
                   y=0.09 - i * 0.075, color=MENU_BUTTON,
                   on_click=self.safe(lambda c=code: self.choose_promotion(c)))
        Button(text='Cancel   (Esc)', parent=root, scale=(0.36, 0.05),
               y=-0.2, color=MENU_BUTTON_DANGER, on_click=self.safe(self.cancel_promotion))
        self.promotion_ui = [root]
        self.refresh()
        self.status[side].text = 'Choose a piece for the pawn'

    def close_promotion_ui(self):
        for element in self.promotion_ui:
            destroy(element)
        self.promotion_ui = []

    def choose_promotion(self, kind):
        if not self.pending_promotion:
            return
        side, start, end = self.pending_promotion
        self.pending_promotion = None
        self.close_promotion_ui()
        for move in self.game.legal_moves_from(start):
            if move.end == end and move.promotion == kind:
                self.set_plan(side, move)
                return
        self.refresh()

    def cancel_promotion(self):
        if not self.pending_promotion:
            return
        self.pending_promotion = None
        self.close_promotion_ui()
        self.refresh()

    # ---- end of turn: both moves happen at once
    def resolve_turn(self):
        turn = self.game.play_turn(self.plans[WHITE], self.plans[BLACK])
        for side in (WHITE, BLACK):
            self.clear_plan(side)
        self.clear_selection()

        old = self.pieces
        moving_from = {start for _, start, _, _, _ in turn.movements}
        captured_at = {sq for sq, _ in turn.captured}
        new = {sq: p for sq, p in old.items() if sq not in moving_from and sq not in captured_at}

        for sq in captured_at:                 # taken while standing still
            if old.get(sq):
                vanish(old[sq], delay=RESOLVE_TIME * 0.8)
        for side, start, end, code, survived in turn.movements:
            piece = old.get(start)
            if piece is None:
                continue
            if piece.code != code:             # promotion
                destroy(piece)
                piece = Piece(code, start)
            piece.snap_to(end, duration=RESOLVE_TIME)
            if survived:
                new[end] = piece
            else:                              # collided with an enemy piece
                vanish(piece, delay=RESOLVE_TIME)
        self.pieces = new
        self.refresh()


CUSTOM_MODELS = load_custom_models()
controller = Controller()
app.run()

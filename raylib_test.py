import math
import pyray as pr

WINDOW_W, WINDOW_H = 800, 450
spawn_pos = [18.0, 10.0, 18.0]
vel_x = 0.0
vel_y = 0.0
vel_z = 0.0
grounded = False
FLOOR_Y = 0.0
GRAVITY = 60.0
JUMP_SPEED = 25.0
cursor_availability = False
grav_check = pr.ffi.new("bool *", False)
MOUSE_SENS = 0.1
WALK_SPEED = 15.0
SPRINT_MULT = 1.85
FOV = 65.0

# NEW: Ground + air strafing tuning (Source/Quake style)
GROUND_ACCEL = 12.0      # how fast you reach max speed on the ground
GROUND_FRICTION = 6.0    # proportional friction on the ground (higher = snappier stop)
AIR_ACCEL = 40.0         # how strongly A/D curves you in the air
AIR_WISH_SPEED = 3.0     # low cap is the secret sauce that lets air-strafing GAIN speed!

# NEW: Special block tuning
BOUNCE_SPEED = 48.0      # upward launch velocity on "bounce" blocks
BOOST_SPEED = 48.0       # minimum horizontal speed on "boost" blocks

EYE_HEIGHT = 4.8         # distance from red plane (-4.8) to standing camera (0.0)
PLAYER_RADIUS = 1.0      # horizontal bumper around the camera


class Cube:
    def __init__(self, gravity, ghost, kind, pos, size, color):
        x, y, z = pos
        w, h, d = size
        self.gravity = gravity
        self.ghost = ghost
        self.type = kind
        self.activated = False  # NEW: used by "checkpoint" blocks
        self.pos = pos
        self.w, self.h, self.d = w, h, d
        self.color = color
        self.box = pr.BoundingBox(
            pr.Vector3(x - w / 2, y - h / 2, z - d / 2),
            pr.Vector3(x + w / 2, y + h / 2, z + d / 2),
        )

    def draw(self):
        pr.draw_cube(self.pos, self.w, self.h, self.d, self.color)
        if not self.ghost:
            pr.draw_cube_wires(self.pos, self.w, self.h, self.d, pr.DARKGRAY)


# Valid types: "platform", "boost", "bounce", "kill", "checkpoint"
cubes = [
    Cube(False, False, "platform",   [18.0,  0.0,  18.0],  [10.0, 5.0, 80.0], pr.GOLD),
    Cube(False, True,  "platform",   [ 0.0,  0.0,   0.0],  [10.0, 10.0, 10.0], pr.GOLD),
    Cube(False, False, "platform",   [12.0, -2.3,   0.0],  [ 6.0, 5.0,  6.0], pr.BLUE),
    Cube(False, False, "platform",   [ 0.0, -1.8, -14.0],  [12.0, 6.0,  8.0], pr.GREEN),
    # NEW: Mini test course straight off the far end of the gold runway (-Z)
    Cube(False, False, "boost",      [18.0,  0.0, -27.0],  [10.0, 5.0, 10.0], pr.SKYBLUE),
    Cube(False, False, "kill",       [18.0, -3.8, -36.5],  [10.0, 2.0,  9.0], pr.MAROON),
    Cube(False, False, "bounce",     [18.0, -1.2, -46.0],  [10.0, 5.0, 10.0], pr.PURPLE),
    Cube(False, False, "checkpoint", [18.0, 12.0, -92.0],  [16.0, 4.0, 32.0], pr.ORANGE),
]


def make_player_box(x, y, z):
    # +0.01 keeps touching the exact top surface of a cube from counting as a wall hit
    return pr.BoundingBox(
        pr.Vector3(x - PLAYER_RADIUS, y - EYE_HEIGHT + 0.01, z - PLAYER_RADIUS),
        pr.Vector3(x + PLAYER_RADIUS, y + 0.5, z + PLAYER_RADIUS),
    )


# NEW: Horizontal forward & right unit vectors from the camera
def get_move_vectors(camera):
    fx = camera.target.x - camera.position.x
    fz = camera.target.z - camera.position.z
    length = math.hypot(fx, fz)
    if length == 0.0:
        fx, fz = 0.0, -1.0
    else:
        fx /= length
        fz /= length
    rx, rz = -fz, fx  # cross(forward, up) on the XZ plane
    return fx, fz, rx, rz


# NEW: Classic Quake / CS accelerate function
def accelerate(vx, vz, wish_x, wish_z, wish_speed, accel, dt):
    current_speed = vx * wish_x + vz * wish_z
    add_speed = wish_speed - current_speed
    if add_speed <= 0.0:
        return vx, vz
    accel_speed = accel * wish_speed * dt
    if accel_speed > add_speed:
        accel_speed = add_speed
    return vx + accel_speed * wish_x, vz + accel_speed * wish_z


# NEW: Classic Source-style proportional ground friction
def apply_ground_friction(vx, vz, friction, dt):
    speed = math.hypot(vx, vz)
    if speed < 0.001:
        return 0.0, 0.0
    drop = max(speed, 5.0) * friction * dt
    new_speed = max(0.0, speed - drop)
    scale = new_speed / speed
    return vx * scale, vz * scale


def respawn():
    global vel_x, vel_y, vel_z, grounded
    sx, sy, sz = spawn_pos
    fx, fz, _, _ = get_move_vectors(camera)
    camera.position = pr.Vector3(sx, sy, sz)
    camera.target = pr.Vector3(sx + fx, sy, sz + fz)
    vel_x = vel_y = vel_z = 0.0
    grounded = False


def toggle_cursor():
    global cursor_availability
    if cursor_availability == True:
        cursor_availability = False
        pr.disable_cursor()
    else:
        cursor_availability = True
        pr.enable_cursor()


pr.init_window(WINDOW_W, WINDOW_H, "Surf-like")
pr.set_target_fps(120)
pr.disable_cursor()

# Aim straight down the runway toward the new test course
camera = pr.Camera3D(spawn_pos, [18.0, 8.0, 0.0], [0.0, 1.0, 0.0], FOV, 0)

while not pr.window_should_close():
    if pr.is_key_pressed(pr.KEY_R):
        toggle_cursor()

    dt = min(pr.get_frame_time(), 0.05)  # clamp lag spikes so you can't clip through walls

    if pr.is_key_pressed(pr.KEY_F11):
        monitor = pr.get_current_monitor()
        if pr.is_window_fullscreen():
            pr.toggle_fullscreen()
            pr.set_window_size(WINDOW_W, WINDOW_H)
        else:
            pr.set_window_size(pr.get_monitor_width(monitor), pr.get_monitor_height(monitor))
            pr.toggle_fullscreen()

    died = False
    wish_x = wish_z = wish_len = 0.0

    if not cursor_availability:
        # 1. Mouse-look only (we handle horizontal movement ourselves now)
        mouse_delta = pr.get_mouse_delta()
        pr.update_camera_pro(
            camera,
            [0.0, 0.0, 0.0],
            [mouse_delta.x * MOUSE_SENS, mouse_delta.y * MOUSE_SENS, 0.0],
            0.0,
        )

        # 2. Compute normalized movement wish direction
        fx, fz, rx, rz = get_move_vectors(camera)
        move_f = pr.is_key_down(pr.KEY_W) - pr.is_key_down(pr.KEY_S)
        move_r = pr.is_key_down(pr.KEY_D) - pr.is_key_down(pr.KEY_A)

        wish_x = fx * move_f + rx * move_r
        wish_z = fz * move_f + rz * move_r
        wish_len = math.hypot(wish_x, wish_z)
        if wish_len > 0.0:
            wish_x /= wish_len
            wish_z /= wish_len

        # 3. Jump BEFORE friction so holding Space to auto-bhop keeps 100% of your speed!
        if pr.is_key_down(pr.KEY_SPACE) and grounded:
            vel_y = JUMP_SPEED
            grounded = False

        # 4. Ground friction + accel vs. frictionless air-strafing
        if grounded:
            vel_x, vel_z = apply_ground_friction(vel_x, vel_z, GROUND_FRICTION, dt)
            if wish_len > 0.0:
                sprinting = pr.is_key_down(pr.KEY_LEFT_SHIFT) and move_f > 0
                max_speed = WALK_SPEED * (SPRINT_MULT if sprinting else 1.0)
                vel_x, vel_z = accelerate(vel_x, vel_z, wish_x, wish_z, max_speed, GROUND_ACCEL, dt)
        else:
            if wish_len > 0.0:
                vel_x, vel_z = accelerate(vel_x, vel_z, wish_x, wish_z, AIR_WISH_SPEED, AIR_ACCEL, dt)

        # 5. Apply X movement and check wall collisions (with sliding + "kill" sides)
        dx = vel_x * dt
        camera.position.x += dx
        camera.target.x += dx
        player_x_box = make_player_box(camera.position.x, camera.position.y, camera.position.z)
        hit_x = next((c for c in cubes if not c.ghost and pr.check_collision_boxes(player_x_box, c.box)), None)
        if hit_x is not None:
            if hit_x.type == "kill":
                respawn()
                died = True
            else:
                camera.position.x -= dx
                camera.target.x -= dx
                vel_x = 0.0

        # 6. Apply Z movement and check wall collisions
        if not died:
            dz = vel_z * dt
            camera.position.z += dz
            camera.target.z += dz
            player_z_box = make_player_box(camera.position.x, camera.position.y, camera.position.z)
            hit_z = next((c for c in cubes if not c.ghost and pr.check_collision_boxes(player_z_box, c.box)), None)
            if hit_z is not None:
                if hit_z.type == "kill":
                    respawn()
                    died = True
                else:
                    camera.position.z -= dz
                    camera.target.z -= dz
                    vel_z = 0.0

    # 7. Vertical movement + floor & special block triggers
    if not died:
        old_y = camera.position.y
        if not grav_check[0]:
            vel_y -= GRAVITY * dt
        new_y = old_y + vel_y * dt

        floor_y = FLOOR_Y
        floor_cube = None
        for c in cubes:
            if c.ghost:
                continue
            over = (
                c.box.min.x - PLAYER_RADIUS <= camera.position.x <= c.box.max.x + PLAYER_RADIUS
                and c.box.min.z - PLAYER_RADIUS <= camera.position.z <= c.box.max.z + PLAYER_RADIUS
            )
            top_eye_y = c.box.max.y + EYE_HEIGHT
            if over and old_y >= top_eye_y - 0.01 and top_eye_y > floor_y:
                floor_y = top_eye_y
                floor_cube = c

        if new_y <= floor_y:
            new_y = floor_y
            vel_y = 0.0
            grounded = True

            # NEW: Handle landing/standing on special blocks
            if floor_cube is not None:
                if floor_cube.type == "bounce":
                    vel_y = BOUNCE_SPEED
                    grounded = False
                elif floor_cube.type == "boost":
                    if wish_len > 0.0:
                        bx, bz = wish_x, wish_z
                    else:
                        cur = math.hypot(vel_x, vel_z)
                        if cur > 0.1:
                            bx, bz = vel_x / cur, vel_z / cur
                        else:
                            bx, bz, _, _ = get_move_vectors(camera)
                    new_speed = max(math.hypot(vel_x, vel_z), BOOST_SPEED)
                    vel_x = bx * new_speed
                    vel_z = bz * new_speed
                elif floor_cube.type == "kill":
                    respawn()
                    died = True
                elif floor_cube.type == "checkpoint" and not floor_cube.activated:
                    floor_cube.activated = True
                    floor_cube.color = pr.LIME
                    spawn_pos = [
                        floor_cube.pos[0],
                        floor_cube.box.max.y + EYE_HEIGHT + 0.5,
                        floor_cube.pos[2],
                    ]
        else:
            grounded = False

        if not died:
            dy = new_y - old_y
            camera.position.y = new_y
            camera.target.y += dy

    speed = math.hypot(vel_x, vel_z)

    pr.begin_drawing()
    pr.clear_background(pr.RAYWHITE)
    pr.begin_mode_3d(camera)
    pr.draw_plane([0.0, -EYE_HEIGHT, 0.0], [128.0, 128.0], pr.RED)
    for c in cubes:
        c.draw()
    pr.end_mode_3d()
    pr.draw_fps(0, 0)
    pr.draw_text("x: " + str(round(camera.position.x, 2)), 0, 20, 20, pr.GREEN)
    pr.draw_text("y: " + str(round(camera.position.y, 2)), 0, 40, 20, pr.GREEN)
    pr.draw_text("z: " + str(round(camera.position.z, 2)), 0, 60, 20, pr.GREEN)
    pr.draw_text("speed: " + str(round(speed, 2)), 0, 100, 20, pr.GREEN)
    pr.gui_check_box(pr.Rectangle(0, 130, 20, 20), "zero gravity", grav_check)
    pr.end_drawing()

pr.close_window()
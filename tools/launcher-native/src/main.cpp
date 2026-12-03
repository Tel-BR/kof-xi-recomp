// SPDX-License-Identifier: GPL-3.0-only
// Copyright (C) 2026 Tel Santana Leite and KOF XI Recomp contributors
// Additional terms under GPLv3 section 7 apply: see NOTICE.
// Native launcher, disc prototype (ADR-0007): the V2 disc drawn by the graphics card.
//
// The disc layers are baked once by tools/launcher-native/bake_disc.py. Every frame the card combines them
// (colour cycle, beads, diffraction sheen, etched lines), then tilts, spins and zooms the disc in perspective.
// Motion numbers are ported from tools/launcher/ui/motion.py and disc.py, so it moves like the Python launcher.
//
//   B  start the (fake) startup      Enter  finish it      Esc  back / quit
//   O  move the disc behind the settings screens and back   V  toggle vsync   F11  fullscreen
//   Drag the disc with the mouse.

#include <SDL.h>
// SDL_opengl.h declares glActiveTexture as a link-time symbol (GL 1.3); opengl32 does not export it, so load it like the rest
#define glActiveTexture sdl_declared_glActiveTexture
#include <SDL_opengl.h>
#undef glActiveTexture

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>

#define STB_IMAGE_IMPLEMENTATION
#include "stb_image.h"

// ---------------------------------------------------------------------------------------------------------
// OpenGL 3.3 entry points (opengl32 only exports 1.1)

#define GL_FUNCS(X) \
    X(PFNGLCREATESHADERPROC, glCreateShader) X(PFNGLSHADERSOURCEPROC, glShaderSource) \
    X(PFNGLCOMPILESHADERPROC, glCompileShader) X(PFNGLGETSHADERIVPROC, glGetShaderiv) \
    X(PFNGLGETSHADERINFOLOGPROC, glGetShaderInfoLog) X(PFNGLCREATEPROGRAMPROC, glCreateProgram) \
    X(PFNGLATTACHSHADERPROC, glAttachShader) X(PFNGLLINKPROGRAMPROC, glLinkProgram) \
    X(PFNGLGETPROGRAMIVPROC, glGetProgramiv) X(PFNGLGETPROGRAMINFOLOGPROC, glGetProgramInfoLog) \
    X(PFNGLUSEPROGRAMPROC, glUseProgram) X(PFNGLGETUNIFORMLOCATIONPROC, glGetUniformLocation) \
    X(PFNGLUNIFORM1FPROC, glUniform1f) X(PFNGLUNIFORM2FPROC, glUniform2f) X(PFNGLUNIFORM3FPROC, glUniform3f) \
    X(PFNGLUNIFORM4FPROC, glUniform4f) X(PFNGLUNIFORM1IPROC, glUniform1i) X(PFNGLUNIFORM3FVPROC, glUniform3fv) \
    X(PFNGLGENVERTEXARRAYSPROC, glGenVertexArrays) X(PFNGLBINDVERTEXARRAYPROC, glBindVertexArray) \
    X(PFNGLGENBUFFERSPROC, glGenBuffers) X(PFNGLBINDBUFFERPROC, glBindBuffer) X(PFNGLBUFFERDATAPROC, glBufferData) \
    X(PFNGLVERTEXATTRIBPOINTERPROC, glVertexAttribPointer) \
    X(PFNGLENABLEVERTEXATTRIBARRAYPROC, glEnableVertexAttribArray) X(PFNGLACTIVETEXTUREPROC, glActiveTexture) \
    X(PFNGLGENERATEMIPMAPPROC, glGenerateMipmap) X(PFNGLDELETESHADERPROC, glDeleteShader)

#define X(type, name) static type name;
GL_FUNCS(X)
#undef X

static bool load_gl() {
#define X(type, name) name = (type)SDL_GL_GetProcAddress(#name); if (!name) { std::fprintf(stderr, "missing GL function " #name "\n"); return false; }
    GL_FUNCS(X)
#undef X
    return true;
}

// ---------------------------------------------------------------------------------------------------------
// Timing and motion (ported from tools/launcher/ui/motion.py)

static const double PI = 3.14159265358979323846;
static double rad(double deg) { return deg * PI / 180.0; }
static double clamp(double v, double lo, double hi) { return std::min(hi, std::max(lo, v)); }

struct Bezier {  // CSS cubic-bezier(x1, y1, x2, y2)
    double x1, y1, x2, y2;
    static double coord(double t, double a, double b) { return 3 * a * t * (1 - t) * (1 - t) + 3 * b * t * t * (1 - t) + t * t * t; }
    double operator()(double x) const {
        if (x <= 0) return 0;
        if (x >= 1) return 1;
        double lo = 0, hi = 1;
        for (int i = 0; i < 32; ++i) {
            double mid = (lo + hi) / 2;
            if (coord(mid, x1, x2) < x) lo = mid; else hi = mid;
        }
        return coord((lo + hi) / 2, y1, y2);
    }
};
static const Bezier EASE_SCENE{.65, 0, .35, 1}, EASE_POSE{.42, 0, .3, 1}, EASE_IN_OUT{.42, 0, .58, 1};
static double smooth(double p) { p = clamp(p, 0, 1); return p * p * (3 - 2 * p); }

struct Tween {
    double from = 0, to_ = 0, start = 0, ms;
    Bezier ease;
    Tween(double v, double duration_ms, Bezier e) : from(v), to_(v), ms(duration_ms), ease(e) {}
    double value(double now) const {
        double done = (now - start) * 1000 / ms;
        if (done >= 1) return to_;
        return from + (to_ - from) * ease(done);
    }
    void to(double target, double now) {
        if (target != to_) { from = value(now); start = now; to_ = target; }
    }
};

static void idle_pose(double clock, double& pitch, double& yaw) {
    double phase = std::fmod(clock, 20.0) / 10.0;
    if (phase > 1) phase = 2 - phase;
    const double keys[3][3] = {{0.0, 3.0, -4.0}, {0.55, 7.0, 5.0}, {1.0, -1.0, -1.0}};
    for (int i = 0; i < 2; ++i) {
        if (phase <= keys[i + 1][0]) {
            double f = EASE_IN_OUT((phase - keys[i][0]) / (keys[i + 1][0] - keys[i][0]));
            pitch = keys[i][1] + (keys[i + 1][1] - keys[i][1]) * f;
            yaw = keys[i][2] + (keys[i + 1][2] - keys[i][2]) * f;
            return;
        }
    }
    pitch = keys[2][1]; yaw = keys[2][2];
}

static const double HOME_SCENE[3] = {0.845, 0.275, 1.39}, OPTIONS_SCENE[3] = {0.5, 0.5, 0.845};
static const double FACE_SHARE = 0.95;

struct DiscMotion {
    double pose_clock = 0, spin = 0, drag_pitch = 0, drag_yaw = 0, drag_spin = 0, now = 0;
    bool dragging = false;
    double d_x = 0, d_y = 0, d_pitch = 0, d_yaw = 0, d_spin = 0;
    Tween options{0, 1050, EASE_POSE}, scene{0, 900, EASE_SCENE};

    void set_settings(bool showing, double t) { options.to(showing ? 1 : 0, t); scene.to(showing ? 1 : 0, t); }
    void advance(double dt, double t) {
        now = t;
        if (!dragging) { pose_clock += dt; spin = std::fmod(std::fmod(spin - 45.0 * dt, 360.0) + 360.0, 360.0); }
    }
    void scene_state(double out[3]) const {
        double f = scene.value(now);
        for (int i = 0; i < 3; ++i) out[i] = HOME_SCENE[i] + (OPTIONS_SCENE[i] - HOME_SCENE[i]) * f;
    }
    void pose(double& pitch, double& yaw, double& sp) const {
        double mix = options.value(now), p, y;
        idle_pose(pose_clock, p, y);
        double home = 1 - mix;
        pitch = (p + drag_pitch) * home + 60.0 * mix;
        yaw = (y + drag_yaw) * home + -4.0 * mix;
        sp = spin + drag_spin;
    }
    void begin_drag(double x, double y) { dragging = true; d_x = x; d_y = y; d_pitch = drag_pitch; d_yaw = drag_yaw; d_spin = drag_spin; }
    void drag_to(double x, double y) {
        if (!dragging) return;
        double dx = x - d_x, dy = y - d_y;
        drag_pitch = clamp(d_pitch - dy * 0.21, -30.0, 24.0);
        drag_yaw = clamp(d_yaw + dx * 0.13, -30.0, 30.0);
        drag_spin = std::fmod(std::fmod(d_spin + dx * 0.65, 360.0) + 360.0, 360.0);
    }
    void end_drag() { dragging = false; }
};

// Startup (Play Offline): progress-driven zoom into the aperture
static const double SEATED_PITCH = 60.0, SEATED_YAW = -4.0, INTRO_MS = 1150, APERTURE_RATIO = 84.0 / 560.0;

struct BootInitial { double x, y, width, pitch, yaw; };
struct BootGeom { double x, y, width, scale, pitch, yaw, depth; bool visible; };

static BootGeom boot_geometry(double position, double intro, double width, double height, const BootInitial& in) {
    double centre = smooth(std::min(1.0, intro / 0.74));
    double initial_width = width * in.width;
    double seated_width = std::min(width * 0.78, height * 0.97);
    double disc_width = initial_width + (seated_width - initial_width) * centre;
    double projected = seated_width * APERTURE_RATIO;
    double coverage = 1.05 / (std::cos(rad(SEATED_PITCH)) * std::cos(rad(SEATED_YAW)));
    double final_scale = coverage * std::hypot(width, height) / projected;
    double scale = std::pow(final_scale, std::pow(position, 1.55));
    double tilt = smooth(std::min(1.0, intro / 0.64));
    return {(in.x + (0.5 - in.x) * centre) * width, (in.y + (0.5 - in.y) * centre) * height, disc_width, scale,
            in.pitch + (SEATED_PITCH - in.pitch) * tilt, in.yaw + (SEATED_YAW - in.yaw) * tilt, 17.0 * (1 - centre),
            position < 1.0};
}

struct BootMotion {
    BootInitial initial;
    double target = 0, position = 0, spin = 0, elapsed = 0;
    void set_progress(double percent) { target = std::max(target, std::min(1.0, percent / 100.0)); }
    void advance(double dt) {
        dt = std::min(dt, 0.12);
        elapsed += dt;
        double intro = std::min(1.0, elapsed * 1000 / INTRO_MS);
        double engagement = smooth(std::max(0.0, (intro - 0.66) / 0.34));
        double desired = target * engagement;
        position += (desired - position) * (1 - std::exp(-8 * dt));
        if (std::fabs(desired - position) < 0.0005) position = desired;
        double settling = 45.0 - 23.0 * smooth(std::min(1.0, intro / 0.66));
        double running = 135.0 + (1262.5 - 135.0) * std::pow(position, 2.55);
        double speed = settling + (running - settling) * engagement;
        spin = std::fmod(std::fmod(spin - speed * dt, 360.0) + 360.0, 360.0);
    }
    BootGeom geometry(double w, double h) const {
        double intro = std::min(1.0, elapsed * 1000 / INTRO_MS);
        return boot_geometry(position, intro, w, h, initial);
    }
};

// Beads rolling on the grooves (tools/launcher/ui/disc.py)
static const double LANES[7] = {197, 216, 205, 224, 194, 213, 203};
static double travel_angle(double phase) {
    const double FALL = 0.34;
    if (phase < FALL) { double f = phase / FALL; return PI * (0.22 * f + 0.78 * std::pow(f, 1.85)); }
    double lift = (phase - FALL) / (1 - FALL);
    return PI * (2 - std::pow(1 - lift, 1.6));
}
static void plane_beads(double t, double pitch, double yaw, double spin_deg, float out[7][3]) {
    double p = rad(pitch), q = rad(yaw);
    double down = std::atan2(std::cos(p), std::sin(p) * std::sin(q));
    double a = rad(spin_deg);
    for (int i = 0; i < 7; ++i) {
        double phase = std::fmod(t / 4.8 + i / 7.0, 1.0);
        double angle = down - PI + travel_angle(phase);
        double dx = std::cos(angle) * LANES[i], dy = std::sin(angle) * LANES[i];
        out[i][0] = (float)(280 + dx * std::cos(a) + dy * std::sin(a));
        out[i][1] = (float)(280 - dx * std::sin(a) + dy * std::cos(a));
        out[i][2] = (float)(5.5 + (i % 3) * 0.9);
    }
}

// ---------------------------------------------------------------------------------------------------------
// Projection on the CPU (for the drag hit test) -- the same formula the vertex shader uses

static void project(double x, double y, double z, double pitch, double yaw, double scale, double persp, double out[2]) {
    double p = rad(pitch), q = rad(yaw);
    double x1 = x * std::cos(q) + z * std::sin(q), z1 = -x * std::sin(q) + z * std::cos(q);
    double y2 = y * std::cos(p) - z1 * std::sin(p), z2 = y * std::sin(p) + z1 * std::cos(p);
    double f = persp / std::max(persp - z2, 1e-6);
    out[0] = x1 * scale * f; out[1] = y2 * scale * f;
}

static bool solve8(double a[8][9], double x[8]) {
    for (int c = 0; c < 8; ++c) {
        int piv = c;
        for (int r = c + 1; r < 8; ++r) if (std::fabs(a[r][c]) > std::fabs(a[piv][c])) piv = r;
        if (std::fabs(a[piv][c]) < 1e-12) return false;
        for (int k = 0; k < 9; ++k) std::swap(a[c][k], a[piv][k]);
        for (int r = 0; r < 8; ++r) {
            if (r == c) continue;
            double f = a[r][c] / a[c][c];
            for (int k = c; k < 9; ++k) a[r][k] -= f * a[c][k];
        }
    }
    for (int i = 0; i < 8; ++i) x[i] = a[i][8] / a[i][i];
    return true;
}

// Is a window point on the printed ring of the disc (not the hole)? Where the Home drag starts.
static bool disc_hit(double px, double py, double cx, double cy, double face, double pitch, double yaw, double spin,
                     double depth, double scale, double persp) {
    double a = rad(spin), sx[4] = {0, 1, 1, 0}, sy[4] = {0, 0, 1, 1};
    double m[8][9];
    for (int i = 0; i < 4; ++i) {
        double u = (sx[i] - 0.5) * face, v = (sy[i] - 0.5) * face;
        double ux = u * std::cos(a) - v * std::sin(a), uy = u * std::sin(a) + v * std::cos(a), d[2];
        project(ux, uy, depth, pitch, yaw, scale, persp, d);
        double X = cx + d[0], Y = cy + d[1];
        double r0[9] = {X, Y, 1, 0, 0, 0, -X * sx[i], -Y * sx[i], sx[i]};
        double r1[9] = {0, 0, 0, X, Y, 1, -X * sy[i], -Y * sy[i], sy[i]};
        std::memcpy(m[2 * i], r0, sizeof r0); std::memcpy(m[2 * i + 1], r1, sizeof r1);
    }
    double c[8];
    if (!solve8(m, c)) return false;
    double w = c[6] * px + c[7] * py + 1;
    double u = (c[0] * px + c[1] * py + c[2]) / w, v = (c[3] * px + c[4] * py + c[5]) / w;
    double r = std::hypot(u - 0.5, v - 0.5) * 560.0;
    return r > 42.0 && r < 280.0;
}

// ---------------------------------------------------------------------------------------------------------
// Shaders

static const char* DISC_VS = R"(#version 330 core
layout(location = 0) in vec2 corner;            // -0.5 .. 0.5 across the disc plane
uniform vec2 viewport;                          // window size, logical pixels
uniform vec2 center;                            // disc centre, logical pixels from the top left
uniform float face, spin, pitch, yaw, scale, persp, depth;   // pixels and radians
out vec2 uv;
void main() {
    vec2 u = corner * face;
    vec2 r = vec2(u.x * cos(spin) - u.y * sin(spin), u.x * sin(spin) + u.y * cos(spin));
    float x1 = r.x * cos(yaw) + depth * sin(yaw);
    float z1 = -r.x * sin(yaw) + depth * cos(yaw);
    float y2 = r.y * cos(pitch) - z1 * sin(pitch);
    float z2 = r.y * sin(pitch) + z1 * cos(pitch);
    float w = max(persp - z2, 1e-6) / persp;    // CSS perspective, perspective-correct through w
    vec2 p = vec2(x1, y2) * scale;
    vec2 ndc0 = vec2(center.x / viewport.x * 2.0 - 1.0, 1.0 - center.y / viewport.y * 2.0);
    gl_Position = vec4(ndc0 * w + vec2(p.x, -p.y) * 2.0 / viewport, 0.0, w);
    uv = corner + 0.5;
}
)";

static const char* DISC_FS = R"(#version 330 core
in vec2 uv;
out vec4 frag;
uniform sampler2D face0, face1, face2, silverT, sheenT, etchedT, topT;
uniform vec3 faceW;                             // weights of the three colour palettes
uniform vec3 beads[7];                          // x, y, radius in art units (560 across), disc plane
uniform vec2 sheenCenter;                       // turning centre of the sheen, 0..1
uniform vec4 fx;                                // sheen first turn (deg), sheen group turn (deg), sheen opacity, etched amount

vec4 over(vec4 a, vec4 b) {                     // b over a, straight alpha
    float oa = b.a + a.a * (1.0 - b.a);
    vec3 c = (b.rgb * b.a + a.rgb * a.a * (1.0 - b.a)) / max(oa, 1e-5);
    return vec4(c, oa);
}
vec2 turn(vec2 p, float deg, vec2 c) {          // PIL rotate(): output -> input
    float r = radians(deg), cs = cos(r), sn = sin(r);
    vec2 d = p - c;
    return c + vec2(cs * d.x - sn * d.y, sn * d.x + cs * d.y);
}
vec3 screenBlend(vec3 base, vec3 layer, float a) {
    return mix(base, 1.0 - (1.0 - base) * (1.0 - layer), a);
}
float disk(float d, float r, float aa) { return 1.0 - smoothstep(r - aa, r + aa, d); }
vec3 shine(float t) {
    vec3 s0 = vec3(1.0), s1 = vec3(228.0, 243.0, 247.0) / 255.0, s2 = vec3(148.0, 162.0, 179.0) / 255.0, s3 = vec3(102.0, 131.0, 155.0) / 255.0;
    if (t < 0.32) return mix(s0, s1, t / 0.32);
    if (t < 0.7) return mix(s1, s2, (t - 0.32) / 0.38);
    return mix(s2, s3, clamp((t - 0.7) / 0.3, 0.0, 1.0));
}
void main() {
    vec4 face = texture(face0, uv) * faceW.x + texture(face1, uv) * faceW.y + texture(face2, uv) * faceW.z;
    vec4 disc = over(face, texture(silverT, uv));
    vec2 art = uv * 560.0;
    float aa = max(fwidth(art.x), fwidth(art.y)) * 0.7;
    for (int i = 0; i < 7; ++i) {               // the beads sit inside the disc, under the sheen
        vec3 b = beads[i];
        vec2 sh = b.xy + vec2(1.5, 2.0) * b.z / 5.5;
        float shadow = disk(length(art - sh), b.z + 0.4, aa) * 0.384;
        disc = over(disc, vec4(0.408, 0.537, 0.639, shadow));
        float inside = disk(length(art - b.xy), b.z, aa);
        float t = length(art - b.xy - vec2(-0.175, -0.2) * b.z) / b.z;
        disc = over(disc, vec4(shine(t), inside));
    }
    vec2 s = turn(turn(uv, fx.y, vec2(0.5)), fx.x, sheenCenter);
    vec4 sheen = (s.x < 0.0 || s.y < 0.0 || s.x > 1.0 || s.y > 1.0) ? vec4(0.0) : texture(sheenT, s);
    disc.rgb = screenBlend(disc.rgb, sheen.rgb, sheen.a * fx.z);
    vec4 etched = texture(etchedT, uv);
    disc.rgb = screenBlend(disc.rgb, etched.rgb, etched.a * fx.w);
    disc = over(disc, texture(topT, uv));
    frag = vec4(disc.rgb * disc.a, disc.a);     // premultiplied
}
)";

static const char* RECT_VS = R"(#version 330 core
layout(location = 0) in vec2 corner;
uniform vec2 viewport;
uniform vec4 rect;                              // x, y, w, h in logical pixels
void main() {
    vec2 p = rect.xy + (corner + 0.5) * rect.zw;
    gl_Position = vec4(p.x / viewport.x * 2.0 - 1.0, 1.0 - p.y / viewport.y * 2.0, 0.0, 1.0);
}
)";
static const char* RECT_FS = R"(#version 330 core
out vec4 frag;
uniform vec4 color;
void main() { frag = vec4(color.rgb * color.a, color.a); }
)";

static GLuint make_program(const char* vs, const char* fs) {
    auto compile = [](GLenum type, const char* src) {
        GLuint s = glCreateShader(type);
        glShaderSource(s, 1, &src, nullptr);
        glCompileShader(s);
        GLint ok = 0;
        glGetShaderiv(s, GL_COMPILE_STATUS, &ok);
        if (!ok) { char log[2048]; glGetShaderInfoLog(s, sizeof log, nullptr, log); std::fprintf(stderr, "shader error:\n%s\n", log); std::exit(2); }
        return s;
    };
    GLuint v = compile(GL_VERTEX_SHADER, vs), f = compile(GL_FRAGMENT_SHADER, fs), p = glCreateProgram();
    glAttachShader(p, v); glAttachShader(p, f); glLinkProgram(p);
    GLint ok = 0;
    glGetProgramiv(p, GL_LINK_STATUS, &ok);
    if (!ok) { char log[2048]; glGetProgramInfoLog(p, sizeof log, nullptr, log); std::fprintf(stderr, "link error:\n%s\n", log); std::exit(2); }
    glDeleteShader(v); glDeleteShader(f);
    return p;
}

static GLuint load_texture(const std::string& path, float anisotropy) {
    int w, h, n;
    unsigned char* data = stbi_load(path.c_str(), &w, &h, &n, 4);
    if (!data) { std::fprintf(stderr, "cannot read %s (run tools/launcher-native/bake_disc.py)\n", path.c_str()); std::exit(2); }
    GLuint tex;
    glGenTextures(1, &tex);
    glBindTexture(GL_TEXTURE_2D, tex);
    glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, data);
    glGenerateMipmap(GL_TEXTURE_2D);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    if (anisotropy > 1.0f) glTexParameterf(GL_TEXTURE_2D, 0x84FE /* GL_TEXTURE_MAX_ANISOTROPY_EXT */, anisotropy);
    stbi_image_free(data);
    return tex;
}

static void save_bmp(const char* path, int w, int h) {
    std::vector<unsigned char> px((size_t)w * h * 3);
    glPixelStorei(GL_PACK_ALIGNMENT, 1);
    glReadPixels(0, 0, w, h, GL_BGR_EXT, GL_UNSIGNED_BYTE, px.data());
    unsigned char head[54] = {'B', 'M'};
    unsigned int size = 54 + (unsigned int)px.size();
    std::memcpy(head + 2, &size, 4);
    unsigned int off = 54, dib = 40, planes_bpp = (24u << 16) | 1u;
    std::memcpy(head + 10, &off, 4); std::memcpy(head + 14, &dib, 4);
    std::memcpy(head + 18, &w, 4); std::memcpy(head + 22, &h, 4); std::memcpy(head + 26, &planes_bpp, 4);
    FILE* f = std::fopen(path, "wb");
    if (!f) return;
    std::fwrite(head, 1, 54, f);
    std::fwrite(px.data(), 1, px.size(), f);
    std::fclose(f);
}

// ---------------------------------------------------------------------------------------------------------

struct Shot { std::string path; double at; bool done; };

struct Stats {
    std::vector<double> ms;
    void add(double v) { ms.push_back(v); }
    void report(const char* name) {
        if (ms.empty()) return;
        std::vector<double> s = ms;
        std::sort(s.begin(), s.end());
        double sum = 0;
        for (double v : s) sum += v;
        std::printf("PHASE %-8s frames %4zu  avg %6.2f ms (%6.1f fps)  p99 %6.2f ms  max %6.2f ms\n", name, s.size(),
                    sum / s.size(), 1000.0 * s.size() / sum, s[std::min(s.size() - 1, (size_t)(s.size() * 0.99))], s.back());
        ms.clear();
    }
};

int main(int argc, char** argv) {
    std::string assets;
    bool vsync = true, bench = false;
    int winw = 1280, winh = 800;
    std::vector<Shot> shots;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--assets" && i + 1 < argc) assets = argv[++i];
        else if (a == "--novsync") vsync = false;
        else if (a == "--bench") bench = true;
        else if (a == "--size" && i + 1 < argc) std::sscanf(argv[++i], "%dx%d", &winw, &winh);
        else if (a == "--shot" && i + 1 < argc) {  // --shot file.bmp@seconds
            std::string s = argv[++i];
            size_t at = s.rfind('@');
            if (at != std::string::npos) shots.push_back({s.substr(0, at), std::atof(s.c_str() + at + 1), false});
        }
    }
    if (assets.empty()) assets = "assets";

    SDL_SetHint("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2");  // no blur on scaled displays
    if (SDL_Init(SDL_INIT_VIDEO) != 0) { std::fprintf(stderr, "SDL: %s\n", SDL_GetError()); return 1; }
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MAJOR_VERSION, 3);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_MINOR_VERSION, 3);
    SDL_GL_SetAttribute(SDL_GL_CONTEXT_PROFILE_MASK, SDL_GL_CONTEXT_PROFILE_CORE);
    SDL_GL_SetAttribute(SDL_GL_DOUBLEBUFFER, 1);
    SDL_Window* window = SDL_CreateWindow("KOF XI launcher - disc prototype", SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED, winw, winh,
                                          SDL_WINDOW_OPENGL | SDL_WINDOW_RESIZABLE | SDL_WINDOW_ALLOW_HIGHDPI);
    if (!window) { std::fprintf(stderr, "window: %s\n", SDL_GetError()); return 1; }
    SDL_SetWindowMinimumSize(window, 861, 610);
    SDL_GLContext ctx = SDL_GL_CreateContext(window);
    if (!ctx || !load_gl()) { std::fprintf(stderr, "OpenGL 3.3 is not available: %s\n", SDL_GetError()); return 1; }
    SDL_GL_SetSwapInterval(vsync ? 1 : 0);
    std::printf("GL %s | %s\n", (const char*)glGetString(GL_VERSION), (const char*)glGetString(GL_RENDERER));

    GLfloat maxAniso = 1.0f;
    glGetFloatv(0x84FF /* GL_MAX_TEXTURE_MAX_ANISOTROPY_EXT */, &maxAniso);
    GLuint discProg = make_program(DISC_VS, DISC_FS), rectProg = make_program(RECT_VS, RECT_FS);
    const char* layer[7] = {"face0", "face1", "face2", "silver", "sheen", "etched", "top"};
    GLuint tex[7];
    for (int i = 0; i < 7; ++i) tex[i] = load_texture(assets + "/" + layer[i] + ".png", std::min(16.0f, maxAniso));
    float sheenCenter[2] = {0.5f, 0.5f};
    if (FILE* f = std::fopen((assets + "/disc.json").c_str(), "rb")) {  // {"sheen_center": [x, y]} as written by bake_disc.py
        char buf[512] = {0};
        std::fread(buf, 1, sizeof buf - 1, f);
        std::fclose(f);
        if (const char* p = std::strstr(buf, "\"sheen_center\"")) {
            p = std::strchr(p, '[');
            if (p) std::sscanf(p, "[ %f , %f", &sheenCenter[0], &sheenCenter[1]);
        }
    }

    GLuint vao, vbo;
    const float quad[8] = {-0.5f, -0.5f, 0.5f, -0.5f, -0.5f, 0.5f, 0.5f, 0.5f};
    glGenVertexArrays(1, &vao); glBindVertexArray(vao);
    glGenBuffers(1, &vbo); glBindBuffer(GL_ARRAY_BUFFER, vbo);
    glBufferData(GL_ARRAY_BUFFER, sizeof quad, quad, GL_STATIC_DRAW);
    glVertexAttribPointer(0, 2, GL_FLOAT, GL_FALSE, 0, nullptr);
    glEnableVertexAttribArray(0);
    glEnable(GL_BLEND);
    glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA);

    auto uloc = [](GLuint p, const char* n) { return glGetUniformLocation(p, n); };
    auto fillRect = [&](double W, double H, double x, double y, double w, double h, float r, float g, float b, float a) {
        glUseProgram(rectProg);
        glUniform2f(uloc(rectProg, "viewport"), (float)W, (float)H);
        glUniform4f(uloc(rectProg, "rect"), (float)x, (float)y, (float)w, (float)h);
        glUniform4f(uloc(rectProg, "color"), r, g, b, a);
        glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
    };

    DiscMotion motion;
    BootMotion boot;
    bool inBoot = false, settings = false, running = true;
    double bootStarted = 0, fakeProgress = 0;
    Uint64 freq = SDL_GetPerformanceFrequency(), t0 = SDL_GetPerformanceCounter(), last = t0, lastSwap = t0;
    double titleAt = 0, titleFrames = 0, titleSpent = 0;
    Stats stats;
    const char* phaseName = "home";
    double mouseX = 0, mouseY = 0;
    double lastCenter[2] = {0, 0}, lastFace = 0, lastPitch = 0, lastYaw = 0, lastSpin = 0, lastDepth = 17, lastScale = 1;
    bool lastValid = false;

    auto startBoot = [&](double now, double W, double H, double sx, double sy, double sw, double sh, double fx_, double fy_, double fw, double fh) {
        double sc[3], pitch, yaw, spin;
        motion.scene_state(sc);
        motion.pose(pitch, yaw, spin);
        boot = BootMotion();
        boot.initial = {(fx_ + sc[0] * fw - sx) / sw, (fy_ + sc[1] * fh - sy) / sh, FACE_SHARE * sc[2] * fw / sw, pitch, yaw};
        boot.spin = spin;
        inBoot = true; bootStarted = now; fakeProgress = 0;
        (void)W; (void)H; (void)sh;
    };

    while (running) {
        Uint64 tick = SDL_GetPerformanceCounter();
        double now = (double)(tick - t0) / freq, dt = (double)(tick - last) / freq;
        last = tick;
        int W, H, dw, dh;
        SDL_GetWindowSize(window, &W, &H);
        SDL_GL_GetDrawableSize(window, &dw, &dh);
        double pxs = (double)dw / W;
        // the stage and the framed field (tools/launcher/ui/layout.py)
        double sw = std::min(1180.0, W - 40.0), sh = clamp(H - 40.0, 610.0, 920.0), sx = (W - sw) / 2, sy = (H - sh) / 2;
        double fx_ = sx + 0.0375 * sw, fy_ = sy + 0.048 * sh, fw = sw * (1 - 0.075), fh = sh * (1 - 0.096);

        SDL_Event e;
        while (SDL_PollEvent(&e)) {
            if (e.type == SDL_QUIT) running = false;
            else if (e.type == SDL_KEYDOWN && !e.key.repeat) {
                SDL_Keycode k = e.key.keysym.sym;
                if (k == SDLK_ESCAPE) { if (inBoot) inBoot = false; else running = false; }
                else if (k == SDLK_b && !inBoot) startBoot(now, W, H, sx, sy, sw, sh, fx_, fy_, fw, fh);
                else if (k == SDLK_RETURN && inBoot) boot.set_progress(100);
                else if (k == SDLK_o && !inBoot) { settings = !settings; motion.set_settings(settings, now); }
                else if (k == SDLK_v) { vsync = !vsync; SDL_GL_SetSwapInterval(vsync ? 1 : 0); std::printf("vsync %s\n", vsync ? "on" : "off"); }
                else if (k == SDLK_F11) SDL_SetWindowFullscreen(window, (SDL_GetWindowFlags(window) & SDL_WINDOW_FULLSCREEN_DESKTOP) ? 0 : SDL_WINDOW_FULLSCREEN_DESKTOP);
            } else if (e.type == SDL_MOUSEMOTION) {
                mouseX = e.motion.x; mouseY = e.motion.y;
                motion.drag_to(mouseX, mouseY);
            } else if (e.type == SDL_MOUSEBUTTONDOWN && e.button.button == SDL_BUTTON_LEFT && !inBoot && !settings && lastValid) {
                if (disc_hit(e.button.x, e.button.y, lastCenter[0], lastCenter[1], lastFace, lastPitch, lastYaw, lastSpin, lastDepth, lastScale, 1650.0))
                    motion.begin_drag(e.button.x, e.button.y);
            } else if (e.type == SDL_MOUSEBUTTONUP && e.button.button == SDL_BUTTON_LEFT) motion.end_drag();
        }

        // scripted run for measuring: home, settings, home, startup, ready
        if (bench) {
            if (now > 3.0 && now < 3.1 && !settings) { settings = true; motion.set_settings(true, now); stats.report(phaseName); phaseName = "settings"; }
            if (now > 4.5 && settings) { settings = false; motion.set_settings(false, now); stats.report(phaseName); phaseName = "home2"; }
            if (now > 6.0 && !inBoot && now < 6.2) { startBoot(now, W, H, sx, sy, sw, sh, fx_, fy_, fw, fh); stats.report(phaseName); phaseName = "startup"; }
            if (inBoot && now > 6.0) { fakeProgress = std::min(90.0, (now - 6.0) / 5.0 * 90.0); boot.set_progress(fakeProgress); }
            if (inBoot && now > 12.0) boot.set_progress(100);
            if (now > 14.5) running = false;
        } else if (inBoot) {
            fakeProgress = std::min(90.0, (now - bootStarted) / 6.0 * 90.0);  // stands in for the runner's log lines
            boot.set_progress(fakeProgress);
        }

        motion.advance(std::min(dt, 0.1), now);
        if (inBoot) { boot.advance(dt); if (!boot.geometry(sw, sh).visible && !bench) inBoot = false; }

        double pitch, yaw, spin, depth = 17.0, scale = 1.0, center[2], face;
        if (inBoot) {
            BootGeom g = boot.geometry(sw, sh);
            pitch = g.pitch; yaw = g.yaw; spin = boot.spin; center[0] = sx + g.x; center[1] = sy + g.y;
            face = g.width; scale = g.scale; depth = g.depth;
            lastValid = g.visible;
        } else {
            double sc[3];
            motion.scene_state(sc);
            motion.pose(pitch, yaw, spin);
            center[0] = fx_ + sc[0] * fw; center[1] = fy_ + sc[1] * fh; face = FACE_SHARE * sc[2] * fw;
            lastValid = true;
        }
        lastCenter[0] = center[0]; lastCenter[1] = center[1]; lastFace = face; lastPitch = pitch; lastYaw = yaw;
        lastSpin = spin; lastDepth = depth; lastScale = scale;

        // -- draw ---------------------------------------------------------------------------------------
        glViewport(0, 0, dw, dh);
        glDisable(GL_SCISSOR_TEST);
        glClearColor(8 / 255.f, 8 / 255.f, 8 / 255.f, 1.f);
        glClear(GL_COLOR_BUFFER_BIT);
        glBindVertexArray(vao);
        fillRect(W, H, sx, sy, sw, sh, 0.96f, 0.96f, 0.95f, 1.f);      // the white field (art goes here later)

        glEnable(GL_SCISSOR_TEST);                                       // the disc is clipped to the stage
        glScissor((GLint)std::lround(sx * pxs), (GLint)std::lround((H - sy - sh) * pxs), (GLsizei)std::lround(sw * pxs), (GLsizei)std::lround(sh * pxs));
        glUseProgram(discProg);
        for (int i = 0; i < 7; ++i) {
            glActiveTexture(GL_TEXTURE0 + i);
            glBindTexture(GL_TEXTURE_2D, tex[i]);
        }
        const char* names[7] = {"face0", "face1", "face2", "silverT", "sheenT", "etchedT", "topT"};
        for (int i = 0; i < 7; ++i) glUniform1i(uloc(discProg, names[i]), i);
        // time-driven parts of the art (the same timelines as DiscArt.flat)
        double t = now;
        double phase = std::fmod(t, 18.0) / 18.0;
        int leg = std::min(2, (int)(phase * 3));
        double f = EASE_IN_OUT(phase * 3 - leg);
        float fwts[3] = {0, 0, 0};
        fwts[leg] += (float)(1 - f); fwts[(leg + 1) % 3] += (float)f;
        double shimmer = std::fmod(t, 5.4) / 5.4, angle, opacity;
        if (shimmer < .45) { double ee = EASE_IN_OUT(shimmer / .45); angle = -12 + 28 * ee; opacity = .48 + .46 * ee; }
        else { double ee = EASE_IN_OUT((shimmer - .45) / .55); angle = 16 - 28 * ee; opacity = .94 - .46 * ee; }
        double pulse = std::fmod(t, 6.0) / 6.0, etched;
        if (pulse < .46) etched = .68 + (.91 - .68) * EASE_IN_OUT(pulse / .46);
        else if (pulse < .62) etched = .91 + (.56 - .91) * EASE_IN_OUT((pulse - .46) / .16);
        else etched = .56 + (.68 - .56) * EASE_IN_OUT((pulse - .62) / .38);
        float beads[7][3];
        plane_beads(t, pitch, yaw, spin, beads);
        glUniform3f(uloc(discProg, "faceW"), fwts[0], fwts[1], fwts[2]);
        glUniform3fv(uloc(discProg, "beads"), 7, &beads[0][0]);
        glUniform2f(uloc(discProg, "sheenCenter"), sheenCenter[0], sheenCenter[1]);
        glUniform4f(uloc(discProg, "fx"), (float)-angle, (float)(360.0 * std::fmod(t, 8.0) / 8.0), (float)opacity, (float)etched);
        glUniform2f(uloc(discProg, "viewport"), (float)W, (float)H);
        glUniform2f(uloc(discProg, "center"), (float)center[0], (float)center[1]);
        glUniform1f(uloc(discProg, "face"), (float)face);
        glUniform1f(uloc(discProg, "spin"), (float)rad(spin));
        glUniform1f(uloc(discProg, "pitch"), (float)rad(pitch));
        glUniform1f(uloc(discProg, "yaw"), (float)rad(yaw));
        glUniform1f(uloc(discProg, "scale"), (float)scale);
        glUniform1f(uloc(discProg, "persp"), 1650.0f);
        glUniform1f(uloc(discProg, "depth"), (float)depth);
        glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
        glDisable(GL_SCISSOR_TEST);

        // black 50% between the stage and the frame, the settings shade, the 2 px border, the opaque shell
        fillRect(W, H, sx, sy, sw, fy_ - sy, 0, 0, 0, .5f);
        fillRect(W, H, sx, fy_ + fh, sw, sy + sh - fy_ - fh, 0, 0, 0, .5f);
        fillRect(W, H, sx, fy_, fx_ - sx, fh, 0, 0, 0, .5f);
        fillRect(W, H, fx_ + fw, fy_, sx + sw - fx_ - fw, fh, 0, 0, 0, .5f);
        float shade = (float)(0.66 * motion.scene.value(now));
        if (shade > 0.001f) fillRect(W, H, fx_, fy_, fw, fh, 0, 0, 0, shade);
        const float og = 177 / 255.f, ob = 81 / 255.f;  // #ffb151
        fillRect(W, H, fx_, fy_, fw, 2, 1.f, og, ob, 1.f); fillRect(W, H, fx_, fy_ + fh - 2, fw, 2, 1.f, og, ob, 1.f);
        fillRect(W, H, fx_, fy_, 2, fh, 1.f, og, ob, 1.f); fillRect(W, H, fx_ + fw - 2, fy_, 2, fh, 1.f, og, ob, 1.f);
        fillRect(W, H, 0, 0, W, sy, 8 / 255.f, 8 / 255.f, 8 / 255.f, 1.f);
        fillRect(W, H, 0, sy + sh, W, H - sy - sh, 8 / 255.f, 8 / 255.f, 8 / 255.f, 1.f);
        fillRect(W, H, 0, sy, sx, sh, 8 / 255.f, 8 / 255.f, 8 / 255.f, 1.f);
        fillRect(W, H, sx + sw, sy, W - sx - sw, sh, 8 / 255.f, 8 / 255.f, 8 / 255.f, 1.f);

        for (auto& s : shots) {
            if (!s.done && now >= s.at) { save_bmp(s.path.c_str(), dw, dh); s.done = true; std::printf("saved %s at %.2f s\n", s.path.c_str(), now); }
        }
        SDL_GL_SwapWindow(window);

        Uint64 swapped = SDL_GetPerformanceCounter();
        double frameMs = (double)(swapped - lastSwap) * 1000.0 / freq;
        lastSwap = swapped;
        if (now > 1.0) { stats.add(frameMs); titleFrames += 1; titleSpent += frameMs; }
        if (now - titleAt > 0.5 && titleFrames > 0) {
            char title[160];
            std::snprintf(title, sizeof title, "KOF XI launcher - disc prototype | %.0f fps (%.1f ms) | %dx%d | vsync %s", 1000.0 * titleFrames / titleSpent,
                          titleSpent / titleFrames, dw, dh, vsync ? "on" : "off");
            SDL_SetWindowTitle(window, title);
            titleAt = now; titleFrames = 0; titleSpent = 0;
        }
        if (inBoot && !bench && !boot.geometry(sw, sh).visible) inBoot = false;
        (void)bootStarted;
    }
    stats.report(phaseName);
    SDL_GL_DeleteContext(ctx);
    SDL_DestroyWindow(window);
    SDL_Quit();
    return 0;
}

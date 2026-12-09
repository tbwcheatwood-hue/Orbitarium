"""GLSL 3.30 core shader sources for the Orbitarium renderer.

Every opaque surface writes a logarithmic fragment depth so a 10 km moon and
an extragalactic target can share one camera.  Missing maps degrade to
procedural surfaces through integer uniform flags; nothing here requires a
specific texture to exist.
"""
from __future__ import annotations

VERSION = "#version 330 core\n"

NOISE = """
float hash21(vec2 p){
    vec3 p3 = fract(vec3(p.xyx) * 0.1031);
    p3 += dot(p3, p3.yzx + 33.33);
    return fract((p3.x + p3.y) * p3.z);
}
float hash31(vec3 p){
    p = fract(p * 0.3183099 + vec3(0.1, 0.2, 0.3));
    p *= 17.0;
    return fract(p.x * p.y * p.z * (p.x + p.y + p.z));
}
float noise3(vec3 x){
    vec3 i = floor(x);
    vec3 f = fract(x);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(mix(hash31(i), hash31(i + vec3(1,0,0)), f.x),
                   mix(hash31(i + vec3(0,1,0)), hash31(i + vec3(1,1,0)), f.x), f.y),
               mix(mix(hash31(i + vec3(0,0,1)), hash31(i + vec3(1,0,1)), f.x),
                   mix(hash31(i + vec3(0,1,1)), hash31(i + vec3(1,1,1)), f.x), f.y), f.z);
}
float fbm3(vec3 p){
    float v = 0.0;
    float a = 0.5;
    for (int i = 0; i < 5; i++){
        v += a * noise3(p);
        p *= 2.02;
        a *= 0.5;
    }
    return v;
}
"""

# ---------------------------------------------------------------------------
# Generic lit sphere (planets, moons, dwarfs, exoplanets)
# ---------------------------------------------------------------------------
PLANET_VERT = VERSION + """
in vec3 position;
in vec3 normal;
in vec2 texcoord;
uniform mat4 u_model;
uniform mat4 u_view;
uniform mat4 u_proj;
out vec3 v_world;
out vec3 v_normal;
out vec2 v_uv;
out float v_logz;
void main(){
    vec4 world = u_model * vec4(position, 1.0);
    vec4 eye = u_view * world;
    gl_Position = u_proj * eye;
    v_logz = max(1.0 + gl_Position.w, 1e-6);
    v_world = world.xyz;
    v_normal = mat3(u_model) * normal;
    v_uv = texcoord;
}
"""

PLANET_FRAG = VERSION + NOISE + """
in vec3 v_world;
in vec3 v_normal;
in vec2 v_uv;
in float v_logz;
out vec4 frag;

uniform sampler2D u_diffuse;
uniform sampler2D u_normal;
uniform sampler2D u_specular;
uniform sampler2D u_night;
uniform int u_has_diffuse;
uniform int u_has_normal;
uniform int u_has_specular;
uniform int u_has_night;
uniform int u_night_lights;
uniform int u_kind;             // 0 rocky, 1 gas, 2 icy, 3 exoplanet
uniform vec3 u_base;
uniform vec3 u_atmo;
uniform vec3 u_sun_dir;         // direction from the body towards the Sun
uniform vec3 u_camera;
uniform mat4 u_model_inv;
uniform vec2 u_texel;
uniform float u_time;
uniform float u_spec_strength;
uniform float u_far;
uniform int u_has_rings;
uniform float u_ring_inner;
uniform float u_ring_outer;
uniform float u_alpha;
uniform float u_albedo;
uniform float u_bump;

float luminance(vec3 c){ return dot(c, vec3(0.2126, 0.7152, 0.0722)); }

float ring_alpha(float r){
    if (u_has_rings == 0) return 0.0;
    if (r < u_ring_inner || r > u_ring_outer) return 0.0;
    float t = (r - u_ring_inner) / max(u_ring_outer - u_ring_inner, 1e-4);
    float band = 0.55 + 0.45 * sin(t * 96.0 + 4.0 * noise3(vec3(t * 31.0, 1.0, 2.0)));
    float cassini = 1.0 - 0.92 * exp(-pow((t - 0.62) / 0.035, 2.0));
    float edge = smoothstep(0.0, 0.045, t) * smoothstep(1.0, 0.92, t);
    return clamp(band * cassini * edge, 0.0, 1.0);
}

void main(){
    vec3 N = normalize(v_normal);
    vec3 V = normalize(u_camera - v_world);
    vec3 L = normalize(u_sun_dir);

    vec3 base = u_base;
    if (u_has_diffuse == 1) {
        // Maps are sRGB.  Decode before lighting; the composite pass encodes
        // the linear result once at the end.
        base = pow(texture(u_diffuse, v_uv).rgb, vec3(2.2));
    } else if (u_kind == 1) {
        // Banded gas giant with a slow, advecting turbulence field.
        float lat = v_uv.y * 2.0 - 1.0;
        float warp = fbm3(vec3(v_uv * vec2(4.0, 9.0), u_time * 0.015));
        float b = sin(lat * 21.0 + warp * 5.0);
        vec3 light = mix(u_base, vec3(1.0), 0.22);
        vec3 dark = mix(u_base, vec3(0.11, 0.09, 0.08), 0.45);
        base = mix(dark, light, smoothstep(-0.7, 0.8, b));
        float storm = 1.0 - smoothstep(0.0, 0.085, length((v_uv - vec2(0.64, 0.41)) * vec2(1.0, 1.8)));
        base = mix(base, vec3(0.87, 0.55, 0.41), storm * 0.65);
    } else if (u_kind == 2) {
        float n = fbm3(N * 5.0);
        float ridge = 1.0 - smoothstep(0.0, 0.035, abs(fbm3(N * 11.0) - 0.5));
        base = mix(u_base * 0.72, mix(u_base, vec3(0.95, 0.97, 1.0), 0.28), n);
        base -= ridge * 0.16;
    } else {
        float cr = fbm3(N * 6.0 + vec3(0.0, u_time * 0.002, 0.0));
        float crater = smoothstep(0.56, 0.74, cr);
        base = mix(u_base * 0.62, u_base * 1.28, cr);
        base = mix(base, vec3(0.13, 0.12, 0.11), crater * 0.32);
    }

    // Tangent frame for normal mapping and the bump fallback.
    vec3 T = normalize(cross(vec3(0.0, 1.0, 0.0), N) + vec3(1e-5, 0.0, 0.0));
    vec3 B = normalize(cross(N, T));
    if (u_has_normal == 1) {
        vec3 tn = texture(u_normal, v_uv).xyz * 2.0 - 1.0;
        N = normalize(T * tn.x + B * tn.y + N * tn.z);
    } else if (u_has_diffuse == 1) {
        float hl = luminance(texture(u_diffuse, v_uv - vec2(u_texel.x, 0.0)).rgb);
        float hr = luminance(texture(u_diffuse, v_uv + vec2(u_texel.x, 0.0)).rgb);
        float hd = luminance(texture(u_diffuse, v_uv - vec2(0.0, u_texel.y)).rgb);
        float hu = luminance(texture(u_diffuse, v_uv + vec2(0.0, u_texel.y)).rgb);
        N = normalize(N + T * (hl - hr) * u_bump * 2.6 + B * (hd - hu) * u_bump * 2.6);
    }

    float ndl = dot(N, L);
    float diff = smoothstep(-0.14, 0.28, ndl);
    // Airless bodies keep a near-black night side; worlds with an atmosphere
    // get a little more ambient so the limb does not look cut out.
    float ambient = length(u_atmo) > 0.001 ? 0.045 : 0.012;
    vec3 color = base * u_albedo * (ambient + 0.98 * diff);

    // Analytic ring shadow: cast the Sun ray to the local ring plane.
    if (u_has_rings == 1) {
        vec3 lp = (u_model_inv * vec4(v_world, 1.0)).xyz;
        vec3 ld = (u_model_inv * vec4(L, 0.0)).xyz;
        if (abs(ld.y) > 1e-5) {
            float t = -lp.y / ld.y;
            if (t > 0.0) {
                vec3 hit = lp + ld * t;
                diff *= 1.0 - 0.72 * ring_alpha(length(hit.xz));
                color = base * u_albedo * (0.04 + 0.95 * diff);
            }
        }
    }

    // Ocean glint from a specular/roughness map, or from the blue diffuse
    // mask when no map ships with the body.
    if (u_spec_strength > 0.0) {
        float mask = 0.0;
        float roughness = 0.45;
        if (u_has_specular == 1) {
            vec4 spec_map = texture(u_specular, v_uv);
            mask = spec_map.r;
            roughness = clamp(spec_map.g, 0.0, 1.0);
        } else if (u_has_diffuse == 1) {
            mask = smoothstep(0.015, 0.16, base.b - base.r * 0.85);
        }
        vec3 H = normalize(L + V);
        float shine = mix(24.0, 120.0, 1.0 - roughness);
        float spec = pow(max(dot(N, H), 0.0), shine) * mask * u_spec_strength * step(0.0, ndl);
        color += vec3(0.85, 0.92, 1.0) * spec;
    }

    // Earth night side: measured night map if present, otherwise land-locked
    // procedural city lights from the diffuse land mask.
    float night = smoothstep(0.0, 0.4, -ndl);
    if (night > 0.0) {
        vec3 lights = vec3(0.0);
        if (u_has_night == 1) {
            lights = pow(texture(u_night, v_uv).rgb, vec3(2.2));
        } else if (u_night_lights == 1) {
            // Keep cities on habitable land, off the ice caps.  The old
            // mask counted bright snow as land, which lit the whole Arctic.
            float polar = 1.0 - smoothstep(0.78, 0.94, abs(normalize(v_normal).y));
            float land = smoothstep(0.02, 0.10, base.r - base.b * 0.90);
            land *= 1.0 - smoothstep(0.38, 0.68, luminance(base));
            vec2 cell = floor(v_uv * vec2(1536.0, 768.0));
            float city = smoothstep(0.95, 0.999, hash21(cell));
            float cluster = 0.10 + 0.90 * noise3(vec3(cell * 0.045, 1.0));
            lights = vec3(1.0, 0.60, 0.26) * land * polar * city * cluster * 0.40;
        }
        color += lights * night;
    }

    // Fresnel rim tint for bodies with a defined atmosphere.
    if (length(u_atmo) > 0.001) {
        float rim = pow(1.0 - max(dot(N, V), 0.0), 2.6);
        color += u_atmo * rim * (0.16 + 0.55 * max(ndl, 0.0));
    }

    gl_FragDepth = log2(v_logz) / log2(1.0 + u_far);
    frag = vec4(color, u_alpha);
}
"""

CLOUD_FRAG = VERSION + NOISE + """
in vec3 v_world;
in vec3 v_normal;
in vec2 v_uv;
in float v_logz;
out vec4 frag;
uniform vec3 u_sun_dir;
uniform vec3 u_camera;
uniform float u_time;
uniform float u_far;
uniform float u_alpha;
uniform vec3 u_base;
void main(){
    vec3 N = normalize(v_normal);
    vec3 L = normalize(u_sun_dir);
    vec3 V = normalize(u_camera - v_world);
    // Warped, eroded noise gives broken cloud streets instead of one broad
    // blob.  Night-side clouds fade almost completely.
    vec2 warp = vec2(fbm3(vec3(v_uv * 3.0, 7.0)), fbm3(vec3(v_uv * 3.0, 11.0)));
    float detail = fbm3(vec3(v_uv * vec2(20.0, 10.0) + warp * 0.35, u_time * 0.010));
    float broad = fbm3(vec3(v_uv * vec2(7.0, 7.0) + 3.0, u_time * 0.003));
    float wisp = fbm3(vec3(v_uv * vec2(52.0, 26.0), u_time * 0.020));
    float field = detail * 0.56 + broad * 0.32 + wisp * 0.12;
    float cover = smoothstep(0.50, 0.68, field);
    cover = pow(cover, 0.85);
    cover *= smoothstep(0.03, 0.14, v_uv.y) * smoothstep(1.0, 0.88, v_uv.y);
    float ndl = dot(N, L);
    float light = smoothstep(-0.18, 0.30, ndl);
    float rim = 1.0 - max(dot(N, V), 0.0);
    vec3 color = u_base * (0.06 + 0.94 * light) * (0.94 + 0.06 * rim);
    gl_FragDepth = log2(v_logz) / log2(1.0 + u_far);
    frag = vec4(color, cover * u_alpha * (0.12 + 0.88 * light));
}
"""

ATMOSPHERE_FRAG = VERSION + NOISE + """
in vec3 v_world;
in vec3 v_normal;
in vec2 v_uv;
in float v_logz;
out vec4 frag;
uniform vec3 u_atmo;
uniform vec3 u_sun_dir;
uniform vec3 u_camera;
uniform float u_far;
uniform float u_strength;
uniform float u_alpha;
void main(){
    vec3 N = normalize(v_normal);
    vec3 V = normalize(u_camera - v_world);
    vec3 L = normalize(u_sun_dir);
    float rim = pow(1.0 - max(dot(N, V), 0.0), 3.1);
    float lit = smoothstep(-0.45, 0.35, dot(N, L));
    float glow = rim * (0.20 + 0.95 * lit) * u_strength;
    gl_FragDepth = log2(v_logz) / log2(1.0 + u_far);
    frag = vec4(u_atmo * glow, glow * u_alpha);
}
"""

RING_VERT = VERSION + """
in vec2 texcoord;              // x = radial t (0..1), y = angle
uniform mat4 u_model;
uniform mat4 u_view;
uniform mat4 u_proj;
uniform float u_inner;
uniform float u_outer;
out vec3 v_world;
out vec3 v_normal;
out vec2 v_uv;
out float v_logz;
void main(){
    float radius = mix(u_inner, u_outer, texcoord.x);
    vec3 local = vec3(radius * cos(texcoord.y), 0.0, radius * sin(texcoord.y));
    vec4 world = u_model * vec4(local, 1.0);
    vec4 eye = u_view * world;
    gl_Position = u_proj * eye;
    v_logz = max(1.0 + gl_Position.w, 1e-6);
    v_world = world.xyz;
    v_normal = normalize(mat3(u_model) * vec3(0.0, 1.0, 0.0));
    v_uv = texcoord;
}
"""

RING_FRAG = VERSION + NOISE + """
in vec3 v_world;
in vec3 v_normal;
in vec2 v_uv;
in float v_logz;
out vec4 frag;
uniform vec3 u_base;
uniform vec3 u_sun_dir;
uniform vec3 u_camera;
uniform mat4 u_model_inv;
uniform float u_far;
uniform float u_alpha;

float band(float t){
    float n = 0.5 + 0.5 * sin(t * 96.0 + 4.0 * noise3(vec3(t * 31.0, 1.0, 2.0)));
    float cassini = 1.0 - 0.92 * exp(-pow((t - 0.62) / 0.035, 2.0));
    float edge = smoothstep(0.0, 0.045, t) * smoothstep(1.0, 0.92, t);
    return clamp(n * cassini * edge, 0.0, 1.0);
}

void main(){
    float t = clamp(v_uv.x, 0.0, 1.0);
    float alpha = band(t);
    vec3 N = normalize(v_normal);
    vec3 L = normalize(u_sun_dir);
    vec3 lp = (u_model_inv * vec4(v_world, 1.0)).xyz;
    vec3 ld = (u_model_inv * vec4(L, 0.0)).xyz;
    // Planet shadow on the rings: ray-sphere test against the unit planet.
    float shadow = 1.0;
    float b = dot(lp, ld);
    float c = dot(lp, lp) - 1.0;
    float disc = b * b - c;
    if (disc > 0.0 && (-b - sqrt(disc)) > 0.0) shadow = 0.18;
    float light = 0.26 + 0.74 * abs(dot(N, L));
    vec3 V = normalize(u_camera - v_world);
    float forward = pow(max(dot(-L, V), 0.0), 2.5) * 0.6;
    vec3 color = u_base * (light + forward) * shadow;
    gl_FragDepth = log2(v_logz) / log2(1.0 + u_far);
    frag = vec4(color, alpha * u_alpha);
}
"""

# ---------------------------------------------------------------------------
# The Sun: procedural plasma and granulation
# ---------------------------------------------------------------------------
SUN_FRAG = VERSION + NOISE + """
in vec3 v_world;
in vec3 v_normal;
in vec2 v_uv;
in float v_logz;
out vec4 frag;
uniform vec3 u_base;
uniform vec3 u_camera;
uniform float u_time;
uniform float u_far;
void main(){
    vec3 N = normalize(v_normal);
    vec3 V = normalize(u_camera - v_world);
    float gran = fbm3(vec3(v_uv * 46.0, u_time * 0.42));
    float cell = fbm3(vec3(v_uv * 9.0, u_time * 0.06));
    float spot = smoothstep(0.70, 0.82, fbm3(vec3(v_uv * 5.0 + 2.0, u_time * 0.02)));
    vec3 hot = mix(vec3(1.0, 0.30, 0.04), vec3(1.0, 0.96, 0.82), cell * 0.65 + gran * 0.35);
    hot = mix(hot, vec3(0.55, 0.18, 0.02), spot * 0.55);
    float limb = pow(max(dot(N, V), 0.0), 0.42);
    vec3 color = hot * (0.80 + 0.90 * limb) * (0.92 + 0.16 * gran);
    gl_FragDepth = log2(v_logz) / log2(1.0 + u_far);
    frag = vec4(color, 1.0);
}
"""

# ---------------------------------------------------------------------------
# Billboards: star glow, corona, galaxies, nebulae and exoplanet markers
# ---------------------------------------------------------------------------
SPRITE_VERT = VERSION + """
in vec2 position;
uniform vec3 u_center;
uniform vec3 u_right;
uniform vec3 u_up;
uniform float u_size;
uniform mat4 u_view;
uniform mat4 u_proj;
out vec2 v_uv;
out float v_logz;
void main(){
    vec3 world = u_center + (u_right * position.x + u_up * position.y) * u_size;
    vec4 eye = u_view * vec4(world, 1.0);
    gl_Position = u_proj * eye;
    v_logz = max(1.0 + gl_Position.w, 1e-6);
    v_uv = position;
}
"""

SPRITE_FRAG = VERSION + NOISE + """
in vec2 v_uv;
in float v_logz;
out vec4 frag;
uniform vec3 u_base;
uniform float u_time;
uniform float u_alpha;
uniform int u_kind;     // 0 glow/corona, 1 galaxy, 2 nebula, 3 planet marker
uniform float u_far;
void main(){
    vec2 p = v_uv;
    float r = length(p);
    if (r > 1.0) discard;
    vec3 color = u_base;
    float alpha = 0.0;
    if (u_kind == 0) {
        alpha = exp(-r * 4.5) * (1.0 - smoothstep(0.8, 1.0, r));
        color *= 1.0 + 0.4 * exp(-r * 8.0);
    } else if (u_kind == 1) {
        float angle = atan(p.y, p.x);
        float spiral = 0.5 + 0.5 * sin(2.0 * angle + 7.0 * log(r + 0.05) + u_time * 0.02);
        float arms = pow(spiral, 2.4) * smoothstep(0.05, 0.55, r) * smoothstep(1.0, 0.55, r);
        float core = exp(-r * 8.5);
        float dust = 0.55 + 0.45 * fbm3(vec3(p * 7.0, 1.0));
        float knots = smoothstep(0.54, 0.82, fbm3(vec3(p * 13.0, 2.0)));
        alpha = clamp(core * 0.80 + arms * 0.38 * dust, 0.0, 0.85);
        alpha *= (1.0 - 0.28 * knots) * (1.0 - smoothstep(0.9, 1.0, r));
        color = mix(vec3(1.0, 0.88, 0.64), vec3(0.60, 0.68, 0.92), smoothstep(0.05, 0.7, r));
        color *= 0.45 + 0.85 * core;
    } else if (u_kind == 2) {
        float n = fbm3(vec3(p * 2.6, u_time * 0.01));
        float n2 = fbm3(vec3(p * 6.0 + 4.0, 2.0));
        alpha = smoothstep(0.32, 0.95, n) * (0.22 + 0.55 * n2) * (1.0 - smoothstep(0.5, 0.95, r)) * 0.72;
        color = mix(u_base, vec3(1.0, 0.45, 0.55), smoothstep(0.4, 0.9, n2) * 0.4);
    } else {
        // Exoplanets are markers, not resolved disks: a small dot with a
        // thin reticle ring and crosshair.
        float dot = 1.0 - smoothstep(0.08, 0.13, r);
        float ring = smoothstep(0.34, 0.38, r) * (1.0 - smoothstep(0.42, 0.46, r));
        float cross = (1.0 - smoothstep(0.0, 0.014, min(abs(p.x), abs(p.y))))
            * smoothstep(0.16, 0.20, r) * (1.0 - smoothstep(0.48, 0.52, r));
        alpha = (dot * 0.9 + ring * 0.45 + cross * 0.22) * u_alpha;
        color = mix(u_base, vec3(1.0), dot);
    }
    gl_FragDepth = log2(v_logz) / log2(1.0 + u_far);
    frag = vec4(color, alpha * u_alpha);
}
"""

STAR_VERT = VERSION + """
in vec3 position;
in vec4 color;
in float size;
uniform mat4 u_view;
uniform mat4 u_proj;
uniform float u_scale;
out vec4 v_color;
void main(){
    gl_Position = u_proj * u_view * vec4(position, 1.0);
    gl_PointSize = clamp(size * u_scale, 1.0, 6.0);
    v_color = color;
}
"""

STAR_FRAG = VERSION + """
in vec4 v_color;
out vec4 frag;
void main(){
    vec2 d = gl_PointCoord - vec2(0.5);
    float a = smoothstep(0.5, 0.08, length(d));
    frag = vec4(v_color.rgb * v_color.a * a, a * v_color.a);
}
"""

# ---------------------------------------------------------------------------
# Milky Way sky: true galactic band with dust lanes
# ---------------------------------------------------------------------------
SKY_FRAG = VERSION + NOISE + """
in vec2 v_ndc;
out vec4 frag;
uniform vec3 u_forward;
uniform vec3 u_right;
uniform vec3 u_up;
uniform vec3 u_gal_pole;
uniform vec3 u_gal_center;
uniform float u_tan_half;
uniform float u_aspect;
void main(){
    vec3 dir = normalize(u_forward
        + u_right * (v_ndc.x * u_tan_half * u_aspect)
        + u_up * (v_ndc.y * u_tan_half));
    float lat = asin(clamp(dot(dir, u_gal_pole), -1.0, 1.0));
    float lon = acos(clamp(dot(normalize(dir - u_gal_pole * dot(dir, u_gal_pole)),
                               normalize(u_gal_center - u_gal_pole * dot(u_gal_center, u_gal_pole))), -1.0, 1.0));
    float band = exp(-pow(lat / 0.125, 2.0));
    float core = exp(-pow(lat / 0.060, 2.0)) * exp(-pow(lon / 1.0, 2.0));
    float dust = 0.50 * fbm3(dir * 18.0) + 0.50 * fbm3(dir * 42.0);
    float lanes = smoothstep(0.47, 0.67, fbm3(dir * 52.0 + 3.0));
    vec3 deep = vec3(0.0025, 0.005, 0.012);
    vec3 milky = mix(vec3(0.13, 0.16, 0.25), vec3(0.60, 0.52, 0.38), core);
    vec3 color = deep + milky * band * (0.028 + 0.060 * dust) * (1.0 - 0.82 * lanes);
    color += vec3(0.005, 0.008, 0.015) * band;
    frag = vec4(color, 1.0);
}
"""

# ---------------------------------------------------------------------------
# Black hole: ray-marched Schwarzschild shadow + accretion disk
# ---------------------------------------------------------------------------
BH_FRAG = VERSION + NOISE + """
in vec2 v_ndc;
out vec4 frag;
uniform vec3 u_eye;
uniform vec3 u_forward;
uniform vec3 u_right;
uniform vec3 u_up;
uniform float u_tan_half;
uniform float u_aspect;
uniform float u_time;
uniform float u_mass;
void main(){
    vec3 dir = normalize(u_forward
        + u_right * (v_ndc.x * u_tan_half * u_aspect)
        + u_up * (v_ndc.y * u_tan_half));
    vec3 pos = u_eye;
    vec3 vel = dir;
    vec3 h = cross(pos, vel);
    float h2 = dot(h, h);
    vec3 disk = vec3(0.0);
    float minr = 100.0;
    bool captured = false;
    for (int i = 0; i < 180; i++) {
        float r = length(pos);
        minr = min(minr, r);
        if (r < 1.0) { captured = true; break; }
        if (r > 70.0 && dot(pos, vel) > 0.0) break;
        float dt = clamp(0.05 * r * r, 0.004, 0.85);
        vec3 acc = -1.5 * h2 * pos / max(pow(r, 5.0), 1e-6);
        vel += acc * dt;
        vec3 next = pos + vel * dt;
        if (pos.y * next.y < 0.0) {
            float f = pos.y / (pos.y - next.y);
            vec3 hit = mix(pos, next, clamp(f, 0.0, 1.0));
            float rr = length(hit.xz);
            if (rr > 3.0 && rr < 16.0) {
                float t = clamp((rr - 3.0) / 13.0, 0.0, 1.0);
                float heat = exp(-t * 2.3) * (0.5 + 0.5 * noise3(hit * 2.4 + u_time * 0.05));
                vec3 temp = mix(vec3(1.0, 0.92, 0.72), vec3(1.0, 0.28, 0.04), t);
                vec3 tangent = normalize(vec3(-hit.z, 0.0, hit.x));
                float dopp = 1.0 + 0.85 * dot(tangent, normalize(vel));
                disk += temp * heat * dopp * dt * 2.2;
            }
        }
        pos = next;
        if (dot(pos, pos) > 6400.0) break;
    }
    vec3 background = vec3(0.004, 0.008, 0.018);
    float star = hash31(floor(normalize(dir) * 420.0));
    if (star > 0.9965) background += vec3(0.7, 0.78, 1.0) * (star - 0.9965) * 240.0;
    float ring = exp(-pow((minr - 1.5) / 0.16, 2.0));
    vec3 color = background * (captured ? 0.0 : 1.0) + disk;
    color += vec3(1.0, 0.62, 0.32) * ring * 0.40 * (captured ? 1.4 : 1.0)
        * (1.0 + 0.04 * log(max(u_mass, 1.0)));
    frag = vec4(color, 1.0);
}
"""

# ---------------------------------------------------------------------------
# Lines, orbit trails and wireframe overlays
# ---------------------------------------------------------------------------
LINE_VERT = VERSION + """
in vec3 position;
in vec3 position_true;
in vec4 color;
uniform mat4 u_model;
uniform mat4 u_view;
uniform mat4 u_proj;
uniform float u_blend;
uniform float u_far;
out vec4 v_color;
out float v_logz;
void main(){
    vec3 p = mix(position, position_true, u_blend);
    vec4 eye = u_view * (u_model * vec4(p, 1.0));
    gl_Position = u_proj * eye;
    v_logz = max(1.0 + gl_Position.w, 1e-6);
    v_color = color;
}
"""

LINE_FRAG = VERSION + """
in vec4 v_color;
in float v_logz;
out vec4 frag;
uniform float u_far;
uniform float u_alpha;
void main(){
    gl_FragDepth = log2(v_logz) / log2(1.0 + u_far);
    frag = vec4(v_color.rgb, v_color.a * u_alpha);
}
"""

RIBBON_VERT = VERSION + """
in vec3 position;
in vec3 position_true;
in vec4 color;
in float side;
in float width;
uniform mat4 u_view;
uniform mat4 u_proj;
uniform float u_blend;
uniform float u_far;
out vec4 v_color;
out float v_logz;
void main(){
    vec3 p = mix(position, position_true, u_blend);
    vec4 eye = u_view * vec4(p, 1.0);
    eye.xy += vec2(side * width * 0.0016 * eye.w, 0.0);
    gl_Position = u_proj * eye;
    v_logz = max(1.0 + gl_Position.w, 1e-6);
    v_color = color;
}
"""

RIBBON_FRAG = VERSION + """
in vec4 v_color;
in float v_logz;
out vec4 frag;
uniform float u_far;
void main(){
    gl_FragDepth = log2(v_logz) / log2(1.0 + u_far);
    frag = v_color;
}
"""

# ---------------------------------------------------------------------------
# Post-processing: HDR bright pass, separable blur, tonemap composite
# ---------------------------------------------------------------------------
POST_VERT = VERSION + """
in vec2 position;
out vec2 v_uv;
out vec2 v_ndc;
void main(){
    v_ndc = position;
    v_uv = position * 0.5 + 0.5;
    gl_Position = vec4(position, 0.0, 1.0);
}
"""

BRIGHT_FRAG = VERSION + """
in vec2 v_uv;
out vec4 frag;
uniform sampler2D u_scene;
uniform float u_threshold;
void main(){
    vec3 c = texture(u_scene, v_uv).rgb;
    float l = dot(c, vec3(0.2126, 0.7152, 0.0722));
    float w = smoothstep(u_threshold, u_threshold + 0.9, l);
    frag = vec4(c * w, 1.0);
}
"""

BLUR_FRAG = VERSION + """
in vec2 v_uv;
out vec4 frag;
uniform sampler2D u_tex;
uniform vec2 u_dir;
void main(){
    vec3 sum = texture(u_tex, v_uv).rgb * 0.227027;
    sum += texture(u_tex, v_uv + u_dir * 1.384615).rgb * 0.316216;
    sum += texture(u_tex, v_uv - u_dir * 1.384615).rgb * 0.316216;
    sum += texture(u_tex, v_uv + u_dir * 3.230769).rgb * 0.070270;
    sum += texture(u_tex, v_uv - u_dir * 3.230769).rgb * 0.070270;
    frag = vec4(sum, 1.0);
}
"""

COMPOSITE_FRAG = VERSION + """
in vec2 v_uv;
out vec4 frag;
uniform sampler2D u_scene;
uniform sampler2D u_bloom;
uniform float u_bloom_strength;
uniform float u_exposure;
vec3 aces(vec3 x){
    return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0);
}
void main(){
    vec3 c = texture(u_scene, v_uv).rgb;
    c += texture(u_bloom, v_uv).rgb * u_bloom_strength;
    c = aces(c * u_exposure);
    c = pow(c, vec3(1.0 / 2.2));
    float vignette = smoothstep(1.30, 0.42, length(v_uv - vec2(0.5)));
    frag = vec4(c * (0.72 + 0.28 * vignette), 1.0);
}
"""

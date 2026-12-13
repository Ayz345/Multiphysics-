/** GLSL for the stage. Kept small: everything here renders only on demand. */

export const glassVertex = /* glsl */ `
  varying vec3 vN;
  varying vec3 vP;
  void main() {
    vec4 wp = modelMatrix * vec4(position, 1.0);
    vP = wp.xyz;
    vN = normalize(mat3(modelMatrix) * normal);
    gl_Position = projectionMatrix * viewMatrix * wp;
  }
`;

/**
 * Glass: light gathers at grazing angles
 * (fresnel), a key highlight and a faint second one on the far rim, and a body: a base opacity,
 * a diffuse term and a lit top, so the three visible faces of a box read as three tones.
 * uTint: the part's material tone, lightened (neutral #e8edf5 without one).
 */
export const glassFragment = /* glsl */ `
  uniform vec3 uTint;
  uniform float uAlpha;
  uniform float uGlow;
  varying vec3 vN;
  varying vec3 vP;
  void main() {
    vec3 n = normalize(vN);
    vec3 v = normalize(cameraPosition - vP);
    if (!gl_FrontFacing) n = -n;
    float ndv = clamp(dot(n, v), 0.0, 1.0);
    float fres = pow(1.0 - ndv, 2.4);
    float top = clamp(n.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 L = normalize(vec3(-0.45, 0.85, 0.55));
    float diff = max(dot(n, L), 0.0);
    float spec = pow(max(dot(reflect(-L, n), v), 0.0), 42.0);
    vec3 L2 = normalize(vec3(0.65, 0.35, -0.55));
    float rimSpec = pow(max(dot(reflect(-L2, n), v), 0.0), 18.0);
    float back = gl_FrontFacing ? 1.0 : 0.42;
    vec3 col = uTint * (0.18 + 0.68 * fres + 0.30 * top + 0.18 * diff) + vec3(spec * 0.95 + rimSpec * 0.32);
    float a = (0.10 + 0.42 * fres + 0.10 * top + 0.5 * spec) * back;
    a *= uAlpha * (1.0 + uGlow * 0.9);
    col *= (1.0 + uGlow * 0.65);
    gl_FragColor = vec4(col, clamp(a, 0.0, 0.95));
  }
`;

export const thermalVertex = /* glsl */ `
  varying vec3 vN;
  varying vec3 vP;
  varying vec3 vLocal;
  void main() {
    vLocal = position;
    vec4 wp = modelMatrix * vec4(position, 1.0);
    vP = wp.xyz;
    vN = normalize(mat3(modelMatrix) * normal);
    gl_Position = projectionMatrix * viewMatrix * wp;
  }
`;

/**
 * A part coloured by its result: tinted GLASS, the same recipe with a base opacity
 * of 0.30. The tint comes only from data: one colour (uColor, the value's on the scale), or along
 * the part's real profile, read from a 1-D texture of scale colours (uMode 1: along an axis from
 * a named face, 2: radius of a cylinder, 3: radius of a sphere, 4: along an axis from the centre).
 * Colours are display (sRGB) values, as the legend's.
 */
export const thermalFragment = /* glsl */ `
  uniform vec3 uColor;
  uniform float uAlpha;
  uniform float uGlow;
  uniform sampler2D uProfile;
  uniform int uMode;
  uniform vec3 uAxis;
  uniform float uLo;
  uniform float uHi;
  varying vec3 vN;
  varying vec3 vP;
  varying vec3 vLocal;
  void main() {
    vec3 tint = uColor;
    if (uMode != 0) {
      float c = 0.0;
      if (uMode == 1) c = dot(vLocal, uAxis);
      else if (uMode == 2) c = length(vLocal.xz);
      else if (uMode == 3) c = length(vLocal);
      else c = abs(dot(vLocal, uAxis));
      float s = clamp((c - uLo) / max(uHi - uLo, 1e-9), 0.0, 1.0);
      tint = texture2D(uProfile, vec2(s, 0.5)).rgb;
    }
    vec3 n = normalize(vN);
    vec3 v = normalize(cameraPosition - vP);
    if (!gl_FrontFacing) n = -n;
    float ndv = clamp(dot(n, v), 0.0, 1.0);
    float fres = pow(1.0 - ndv, 2.4);
    float top = clamp(n.y * 0.5 + 0.5, 0.0, 1.0);
    vec3 L = normalize(vec3(-0.45, 0.85, 0.55));
    float diff = max(dot(n, L), 0.0);
    float spec = pow(max(dot(reflect(-L, n), v), 0.0), 42.0);
    vec3 L2 = normalize(vec3(0.65, 0.35, -0.55));
    float rimSpec = pow(max(dot(reflect(-L2, n), v), 0.0), 18.0);
    float back = gl_FrontFacing ? 1.0 : 0.42;
    vec3 col = tint * (0.18 + 0.68 * fres + 0.30 * top + 0.18 * diff) + vec3(spec * 0.95 + rimSpec * 0.32);
    float a = (0.30 + 0.42 * fres + 0.10 * top + 0.5 * spec) * back;
    a *= uAlpha * (1.0 + uGlow * 0.9);
    col *= (1.0 + uGlow * 0.65);
    gl_FragColor = vec4(col, clamp(a, 0.0, 0.95));
  }
`;

export const gridVertex = /* glsl */ `
  varying vec3 vW;
  void main() {
    vec4 wp = modelMatrix * vec4(position, 1.0);
    vW = wp.xyz;
    gl_Position = projectionMatrix * viewMatrix * wp;
  }
`;

/** Anti-aliased grid, a heavier line every fifth, fading out from the centre. */
export const gridFragment = /* glsl */ `
  uniform float uCell;
  uniform float uFade;
  uniform vec2 uCenter;
  uniform float uOpacity;
  varying vec3 vW;
  float line(vec2 p, float cell) {
    vec2 q = p / cell;
    vec2 g = abs(fract(q - 0.5) - 0.5) / fwidth(q);
    return 1.0 - min(min(g.x, g.y), 1.0);
  }
  void main() {
    vec2 p = vW.xz;
    float minor = line(p, uCell);
    float major = line(p, uCell * 5.0);
    float d = length(p - uCenter) / uFade;
    float fade = 1.0 - smoothstep(0.12, 1.0, d);
    float a = (minor * 0.048 + major * 0.085) * fade * uOpacity;
    if (a < 0.002) discard;
    gl_FragColor = vec4(vec3(1.0), a);
  }
`;

export const horizonVertex = /* glsl */ `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

/** A faint horizon band: bright thin core, wide soft glow, light gathered around one bearing. */
export const horizonFragment = /* glsl */ `
  uniform float uOpacity;
  uniform float uPhase;
  varying vec2 vUv;
  void main() {
    float y = (vUv.y - 0.5) * 2.0;
    float core = exp(-y * y * 420.0);
    float glow = exp(-y * y * 6.0) * 0.12;
    float ang = vUv.x * 6.2831853 - uPhase;
    float d = atan(sin(ang), cos(ang));
    // light gathers ahead and dies out well before the screen edges (the rail sits there)
    float bearing = 0.015 + exp(-(d * d) / (2.0 * 0.105 * 0.105));
    float a = (core * 0.42 + glow) * bearing * uOpacity;
    gl_FragColor = vec4(vec3(1.0), a);
  }
`;

export const poolVertex = /* glsl */ `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`;

/** The pool of light under the system: a soft glow with a darker contact core. */
export const poolFragment = /* glsl */ `
  uniform vec3 uColor;
  uniform float uIntensity;
  varying vec2 vUv;
  void main() {
    vec2 p = (vUv - 0.5) * 2.0;
    float r = length(p);
    float outerGlow = exp(-r * r * 3.2) * uIntensity;
    float contactDark = exp(-r * r * 18.0) * 0.35;
    vec3 col = uColor * (1.0 - contactDark * 0.65);
    float a = clamp(outerGlow - contactDark * 0.15, 0.0, 0.45);
    if (r > 1.0 || a <= 0.001) discard;
    gl_FragColor = vec4(col, a);
  }
`;

import { h } from "./dom.js";

// The living sphere of the voice chat: a small shader, so it stays smooth and costs next to nothing.
// Without WebGL a plain CSS sphere takes its place.

const VERTEX = "attribute vec2 p; void main() { gl_Position = vec4(p, 0., 1.); }";
const FRAGMENT = `
precision highp float;
uniform vec2 size;
uniform float time, level, think, dim;

float hash(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float noise(vec2 p) {
  vec2 i = floor(p), f = fract(p);
  f = f * f * (3. - 2. * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
float fbm(vec2 p) {
  float v = 0., a = .5;
  for (int i = 0; i < 4; i++) { v += a * noise(p); p = mat2(1.6, 1.2, -1.2, 1.6) * p; a *= .5; }
  return v;
}

void main() {
  vec2 uv = (gl_FragCoord.xy * 2. - size) / min(size.x, size.y);
  float r = length(uv);
  vec2 dir = uv / max(r, .001);
  float edge = noise(dir * 1.6 + time * .7) - .5;
  float R = .66 + level * .13 + edge * (.02 + level * .06) - think * .05;

  vec2 p = uv / R;
  float spin = think * time * .9;
  p = mat2(cos(spin), -sin(spin), sin(spin), cos(spin)) * p;
  float z = sqrt(max(0., 1. - dot(p, p)));
  vec2 q = p * (1.25 - .35 * z);                        // bulges towards the viewer
  vec2 warp = vec2(fbm(q + time * .22), fbm(q + vec2(5.2, 1.3) - time * .18));
  float clouds = fbm(q * 1.5 + warp * (1.7 + level) + vec2(0., time * .15));

  vec3 deep = vec3(.30, .24, .78), violet = vec3(.55, .47, .97), sky = vec3(.45, .70, 1.), light = vec3(.96, .95, 1.);
  vec3 color = mix(deep, violet, smoothstep(.2, .55, clouds));
  color = mix(color, sky, smoothstep(.45, .8, warp.x) * .75);
  color = mix(color, light, smoothstep(.5, .78, clouds + p.y * .16 + level * .1));
  color += .10 * pow(z, 3.);                            // soft highlight in the middle
  color = mix(color, violet, pow(1. - z, 3.) * .35);    // calmer rim
  color = mix(color, vec3(dot(color, vec3(.33))) * .75, dim);

  float px = 3. / min(size.x, size.y);
  float body = smoothstep(R + px, R - px, r);
  float glow = exp(-max(r - R, 0.) * 7.) * (.16 + level * .5) * (1. - dim) * smoothstep(1., .8, r);
  float alpha = body + (1. - body) * glow;
  gl_FragColor = vec4(mix(violet * glow, color, body), alpha);
}`;

/** getLevel() -> loudness 0..1 now; getMode() -> "listening" | "thinking" | "speaking" | "off". */
export function createOrb({ getLevel, getMode }) {
  const canvas = h("canvas", { class: "vc-canvas", "aria-hidden": "true" });
  const el = h("div", { class: "vc-orb-art" }, canvas);
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let frame = 0;
  let draw = null;
  try { draw = setup(canvas); } catch { /* plain sphere below */ }
  if (!draw) { canvas.remove(); el.classList.add("plain"); }

  let time = Math.random() * 50;
  let last = performance.now();
  const now = { level: 0, think: 0, dim: 0 };
  const ease = (key, target, speed) => { now[key] += (target - now[key]) * speed; };
  function tick(at) {
    frame = requestAnimationFrame(tick);
    const dt = Math.min(.05, (at - last) / 1000);
    last = at;
    const mode = getMode();
    const target = mode === "off" || mode === "thinking" ? 0 : Math.min(1, getLevel());
    ease("level", target, target > now.level ? .35 : .12);
    ease("think", mode === "thinking" ? 1 : 0, .07);
    ease("dim", mode === "off" ? 1 : 0, .08);
    time += dt * (calm ? .25 : .8 + now.level * 2.2 + now.think * .9);
    if (draw) draw(time, calm ? now.level * .4 : now.level, calm ? 0 : now.think, now.dim);
    else el.style.setProperty("--level", now.level.toFixed(3));
  }
  frame = requestAnimationFrame(tick);
  return { el, stop: () => cancelAnimationFrame(frame) };
}

function setup(canvas) {
  const gl = canvas.getContext("webgl", { alpha: true, antialias: false, premultipliedAlpha: true });
  if (!gl) return null;
  const program = gl.createProgram();
  for (const [type, source] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]]) {
    const shader = gl.createShader(type);
    gl.shaderSource(shader, source);
    gl.compileShader(shader);
    if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) return null;
    gl.attachShader(program, shader);
  }
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) return null;
  gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const position = gl.getAttribLocation(program, "p");
  gl.enableVertexAttribArray(position);
  gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);
  const uniform = Object.fromEntries(["size", "time", "level", "think", "dim"].map((n) => [n, gl.getUniformLocation(program, n)]));
  return (time, level, think, dim) => {
    const side = Math.round(canvas.clientWidth * Math.min(2, devicePixelRatio || 1));
    if (side && canvas.width !== side) { canvas.width = side; canvas.height = side; gl.viewport(0, 0, side, side); }
    gl.uniform2f(uniform.size, canvas.width, canvas.height);
    gl.uniform1f(uniform.time, time);
    gl.uniform1f(uniform.level, level);
    gl.uniform1f(uniform.think, think);
    gl.uniform1f(uniform.dim, dim);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  };
}

// Bulwark (LLNG-436): the WebGL2 renderer, no library. A shadow pass from the
// sun, then the lit scene (instanced parts, procedural ground, a few point
// lights, fog), then everything that glows with additive blending.
(() => {
  const SHADOW_SIZE = 2048;
  const MAX_LIGHTS = 8;

  const PART_VERTEX = `#version 300 es
    layout(location=0) in vec3 aPos; layout(location=1) in vec3 aNormal;
    layout(location=2) in vec3 iPos; layout(location=3) in vec3 iScale; layout(location=4) in float iYaw;
    layout(location=5) in vec4 iColour;
    uniform mat4 uViewProj; uniform mat4 uSun;
    out vec3 vWorld; out vec3 vNormal; out vec4 vColour; out vec4 vShadow;
    void main() {
      float c = cos(iYaw), s = sin(iYaw);
      mat3 turn = mat3(c, 0.0, s, 0.0, 1.0, 0.0, -s, 0.0, c);
      vec3 world = turn * (aPos * iScale) + iPos;
      vWorld = world; vNormal = turn * normalize(aNormal / max(iScale, vec3(0.001)));
      vColour = iColour; vShadow = uSun * vec4(world, 1.0);
      gl_Position = uViewProj * vec4(world, 1.0);
    }`;
  const GROUND_VERTEX = `#version 300 es
    layout(location=0) in vec2 aPos;
    uniform mat4 uViewProj; uniform mat4 uSun;
    out vec3 vWorld; out vec3 vNormal; out vec4 vColour; out vec4 vShadow;
    void main() {
      vec3 world = vec3(mix(-40.0, 72.0, aPos.x), 0.0, mix(-36.0, 60.0, aPos.y));
      vWorld = world; vNormal = vec3(0.0, 1.0, 0.0); vColour = vec4(0.0); vShadow = uSun * vec4(world, 1.0);
      gl_Position = uViewProj * vec4(world, 1.0);
    }`;
  const LIGHTING = `
    precision highp float;
    in vec3 vWorld; in vec3 vNormal; in vec4 vColour; in vec4 vShadow;
    uniform highp sampler2DShadow uShadow;
    uniform vec3 uSunDir; uniform vec3 uSunColour; uniform vec3 uSky; uniform vec3 uFog; uniform vec3 uEye; uniform float uFogStart;
    uniform vec4 uLights[${MAX_LIGHTS}]; uniform vec3 uLightColours[${MAX_LIGHTS}];
    out vec4 outColour;
    float shadow() {
      vec3 p = vShadow.xyz / vShadow.w * 0.5 + 0.5;
      if (p.x < 0.0 || p.x > 1.0 || p.y < 0.0 || p.y > 1.0 || p.z > 1.0) return 1.0;
      float texel = 1.0 / ${SHADOW_SIZE}.0, sum = 0.0;
      for (int x = -1; x <= 1; x++) for (int y = -1; y <= 1; y++)
        sum += texture(uShadow, vec3(p.xy + vec2(x, y) * texel, p.z - 0.0018));
      return sum / 9.0;
    }
    vec3 shade(vec3 albedo, float glow) {
      vec3 n = normalize(vNormal), view = normalize(uEye - vWorld);
      float lit = shadow();
      float sun = max(dot(n, uSunDir), 0.0) * lit;
      float spec = pow(max(dot(n, normalize(uSunDir + view)), 0.0), 36.0) * 0.28 * lit;
      vec3 ambient = mix(vec3(0.10, 0.09, 0.08), uSky, n.y * 0.5 + 0.5);
      vec3 light = ambient + uSunColour * sun;
      for (int i = 0; i < ${MAX_LIGHTS}; i++) {
        vec3 to = uLights[i].xyz - vWorld;
        float reach = uLights[i].w;
        if (reach <= 0.0) continue;
        float fade = max(0.0, 1.0 - length(to) / reach);
        light += uLightColours[i] * fade * fade * (max(dot(n, normalize(to)), 0.0) * 0.8 + 0.2);
      }
      vec3 colour = albedo * light + uSunColour * spec;
      colour = mix(colour, albedo * 1.35 + 0.12, glow);
      float fog = smoothstep(uFogStart, uFogStart + 45.0, length(uEye - vWorld));
      colour = mix(colour, uFog, fog);
      return pow(colour / (colour + vec3(0.72)) * 1.62, vec3(0.95));   // soft highlights
    }`;
  const PART_FRAGMENT = `#version 300 es
    ${LIGHTING}
    void main() { outColour = vec4(shade(vColour.rgb, vColour.a), 1.0); }`;
  const GROUND_FRAGMENT = `#version 300 es
    ${LIGHTING}
    uniform float uGrid; uniform sampler2D uRoutes; uniform float uTime;
    float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
    float noise(vec2 p) {
      vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
      return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
    }
    void main() {
      vec2 p = vWorld.xz;
      float broad = noise(p * 0.23), mid = noise(p * 1.1), fine = noise(p * 7.0);
      vec3 grass = mix(vec3(0.11, 0.22, 0.07), vec3(0.24, 0.34, 0.10), mid);
      vec3 earth = mix(vec3(0.27, 0.19, 0.11), vec3(0.36, 0.28, 0.17), fine);
      vec3 albedo = mix(grass, earth, smoothstep(0.52, 0.72, broad + mid * 0.18));
      albedo *= 0.86 + fine * 0.28;
      bool field = p.x > 0.0 && p.x < 32.0 && p.y > 0.0 && p.y < 24.0;
      // Trampled ways: the attackers' routes from the gates to the core.
      float way = field ? texture(uRoutes, p / vec2(32.0, 24.0)).r : 0.0;
      albedo = mix(albedo, earth * 0.8, way * 0.75);
      float plaza = smoothstep(3.6, 2.4, length(p - vec2(16.0, 12.0)));
      vec2 slab = abs(fract(p * 1.4) - 0.5);
      albedo = mix(albedo, vec3(0.34, 0.33, 0.31) * (0.8 + mid * 0.35) * (1.0 - 0.35 * step(0.45, max(slab.x, slab.y))), plaza);
      vec3 colour = shade(albedo, 0.0);
      if (field && uGrid > 0.0) {
        vec2 cell = abs(fract(p) - 0.5);
        colour += vec3(0.25, 0.5, 0.6) * smoothstep(0.46, 0.5, max(cell.x, cell.y)) * 0.35 * uGrid;
        float dash = step(0.5, fract((p.x + p.y) * 1.3 - uTime * 1.6));
        colour += vec3(0.9, 0.35, 0.12) * way * (0.12 + 0.2 * dash) * uGrid;
      }
      outColour = vec4(colour, 1.0);
    }`;
  const DEPTH_FRAGMENT = `#version 300 es
    precision mediump float; void main() {}`;
  const GLOW_FRAGMENT = `#version 300 es
    precision mediump float;
    in vec3 vWorld; in vec3 vNormal; in vec4 vColour; in vec4 vShadow; out vec4 outColour;
    void main() { outColour = vec4(vColour.rgb * vColour.a, 1.0); }`;

  function create(canvas, core, G) {
    const gl = canvas.getContext("webgl2", { antialias: true, alpha: false, powerPreference: "high-performance" });
    if (!gl) return null;

    function program(vertex, fragment) {
      const out = gl.createProgram();
      for (const [type, source] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
        const shader = gl.createShader(type);
        gl.shaderSource(shader, source);
        gl.compileShader(shader);
        if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader) || "shader");
        gl.attachShader(out, shader);
      }
      gl.linkProgram(out);
      if (!gl.getProgramParameter(out, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(out) || "link");
      const locations = {};
      return { use: () => gl.useProgram(out), at: (name) => (locations[name] ??= gl.getUniformLocation(out, name)) };
    }

    const programs = {
      part: program(PART_VERTEX, PART_FRAGMENT), ground: program(GROUND_VERTEX, GROUND_FRAGMENT),
      partDepth: program(PART_VERTEX, DEPTH_FRAGMENT), glow: program(PART_VERTEX, GLOW_FRAGMENT),
    };

    const meshes = {};
    const stride = core.INSTANCE_FLOATS * 4;
    for (const [name, data] of [["box", core.boxMesh()], ["cylinder", core.coneMesh(1)], ["cone", core.coneMesh(0)], ["sphere", core.sphereMesh()]]) {
      const vao = gl.createVertexArray();
      gl.bindVertexArray(vao);
      gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
      gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
      gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 24, 0);
      gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 3, gl.FLOAT, false, 24, 12);
      const instances = gl.createBuffer();
      gl.bindBuffer(gl.ARRAY_BUFFER, instances);
      for (const [location, size, offset] of [[2, 3, 0], [3, 3, 12], [4, 1, 24], [5, 4, 28]]) {
        gl.enableVertexAttribArray(location);
        gl.vertexAttribPointer(location, size, gl.FLOAT, false, stride, offset);
        gl.vertexAttribDivisor(location, 1);
      }
      meshes[name] = { vao, instances, vertices: data.length / 6, count: 0 };
    }
    const groundVao = gl.createVertexArray();
    gl.bindVertexArray(groundVao);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([0, 0, 1, 1, 1, 0, 0, 0, 0, 1, 1, 1]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    gl.bindVertexArray(null);

    const shadowTexture = gl.createTexture();
    gl.activeTexture(gl.TEXTURE0);
    gl.bindTexture(gl.TEXTURE_2D, shadowTexture);
    gl.texStorage2D(gl.TEXTURE_2D, 1, gl.DEPTH_COMPONENT24, SHADOW_SIZE, SHADOW_SIZE);
    for (const [key, value] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR],
      [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE], [gl.TEXTURE_COMPARE_MODE, gl.COMPARE_REF_TO_TEXTURE]]) {
      gl.texParameteri(gl.TEXTURE_2D, key, value);
    }
    const shadowFrame = gl.createFramebuffer();
    gl.bindFramebuffer(gl.FRAMEBUFFER, shadowFrame);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, shadowTexture, 0);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);

    const routeTexture = gl.createTexture();
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, routeTexture);
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    for (const key of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, key, gl.CLAMP_TO_EDGE);
    for (const key of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_2D, key, gl.LINEAR);

    function setRoutes(routes) {
      const pixels = new Uint8Array(core.WIDTH * core.HEIGHT);
      for (const route of routes) for (const [x, y] of route) pixels[y * core.WIDTH + x] = 255;
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, routeTexture);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, core.WIDTH, core.HEIGHT, 0, gl.RED, gl.UNSIGNED_BYTE, pixels);
    }
    setRoutes([]);

    function upload(parts) {
      for (const [name, mesh] of Object.entries(meshes)) {
        const data = parts[name];
        mesh.count = data.length / core.INSTANCE_FLOATS;
        gl.bindBuffer(gl.ARRAY_BUFFER, mesh.instances);
        gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.STREAM_DRAW);
      }
    }

    function drawParts() {
      for (const mesh of Object.values(meshes)) {
        if (!mesh.count) continue;
        gl.bindVertexArray(mesh.vao);
        gl.drawArraysInstanced(gl.TRIANGLES, 0, mesh.vertices, mesh.count);
      }
    }

    // The sun sinks over the waves: day, dusk, night, and over again.
    function daylight(wave) {
      const phase = ((Math.max(1, wave) - 1) % 10) / 10;
      const night = 0.5 - 0.5 * Math.cos(phase * Math.PI * 2);
      const mix = (a, b) => a.map((v, i) => v + (b[i] - v) * night);
      return {
        sun: mix([1.25, 1.12, 0.92], [0.34, 0.42, 0.72]), sky: mix([0.42, 0.5, 0.64], [0.14, 0.17, 0.32]),
        fog: mix([0.55, 0.66, 0.76], [0.05, 0.07, 0.14]),
      };
    }

    function setLighting(p, scene, sunMatrix, light) {
      p.use();
      gl.uniformMatrix4fv(p.at("uViewProj"), false, scene.viewProj);
      gl.uniformMatrix4fv(p.at("uSun"), false, sunMatrix);
      gl.uniform1i(p.at("uShadow"), 0);
      gl.uniform3fv(p.at("uSunDir"), scene.sunDir);
      gl.uniform3fv(p.at("uSunColour"), light.sun);
      gl.uniform3fv(p.at("uSky"), light.sky);
      gl.uniform3fv(p.at("uFog"), light.fog);
      gl.uniform3fv(p.at("uEye"), scene.eye);
      gl.uniform1f(p.at("uFogStart"), scene.fogStart);
      const positions = new Float32Array(MAX_LIGHTS * 4), colours = new Float32Array(MAX_LIGHTS * 3);
      scene.lights.slice(0, MAX_LIGHTS).forEach((item, i) => {
        positions.set([item.x, item.y, item.z, item.reach], i * 4);
        colours.set(item.colour, i * 3);
      });
      gl.uniform4fv(p.at("uLights"), positions);
      gl.uniform3fv(p.at("uLightColours"), colours);
    }

    // scene: { cam, solid, glow, lights, wave, grid, time }
    function draw(scene) {
      const { cam } = scene;
      const aspect = canvas.width / canvas.height;
      const viewProj = G.multiply(G.perspective(cam.fov, aspect, 0.5, 220), G.lookAt(cam.eye, cam.target, [0, 1, 0]));
      const sunDir = [0.45, 0.78, 0.43];
      const length = Math.hypot(...sunDir);
      const unit = sunDir.map((v) => v / length);
      const centre = [cam.target[0], 0, cam.target[2]];
      const reach = Math.min(30, Math.hypot(cam.eye[0] - cam.target[0], cam.eye[1], cam.eye[2] - cam.target[2]) * 0.95);
      const sunView = G.lookAt(centre.map((v, i) => v + unit[i] * 50), centre, [0, 1, 0]);
      const ortho = new Float32Array([1 / reach, 0, 0, 0, 0, 1 / reach, 0, 0, 0, 0, -2 / 110, 0, 0, 0, -1, 1]);
      const sunMatrix = G.multiply(ortho, sunView);
      const light = daylight(scene.wave);
      // Fog only beyond what the camera looks at, however far out it stands.
      const fogStart = Math.hypot(...cam.eye.map((v, i) => v - cam.target[i])) + 12;
      const full = { viewProj, eye: cam.eye, sunDir: unit, lights: scene.lights, fogStart };

      upload(scene.solid);
      gl.enable(gl.DEPTH_TEST);
      gl.depthMask(true);
      gl.disable(gl.BLEND);
      // Shadows.
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, null);
      gl.bindFramebuffer(gl.FRAMEBUFFER, shadowFrame);
      gl.viewport(0, 0, SHADOW_SIZE, SHADOW_SIZE);
      gl.clear(gl.DEPTH_BUFFER_BIT);
      programs.partDepth.use();
      gl.uniformMatrix4fv(programs.partDepth.at("uViewProj"), false, sunMatrix);
      gl.uniformMatrix4fv(programs.partDepth.at("uSun"), false, sunMatrix);
      drawParts();
      gl.bindFramebuffer(gl.FRAMEBUFFER, null);
      // The lit world.
      gl.bindTexture(gl.TEXTURE_2D, shadowTexture);
      gl.viewport(0, 0, canvas.width, canvas.height);
      gl.clearColor(light.fog[0], light.fog[1], light.fog[2], 1);
      gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
      setLighting(programs.ground, full, sunMatrix, light);
      gl.uniform1i(programs.ground.at("uRoutes"), 1);
      gl.uniform1f(programs.ground.at("uGrid"), scene.grid ? 1 : 0);
      gl.uniform1f(programs.ground.at("uTime"), scene.time);
      gl.bindVertexArray(groundVao);
      gl.drawArrays(gl.TRIANGLES, 0, 6);
      setLighting(programs.part, full, sunMatrix, light);
      drawParts();
      // Tracers, sparks, ghosts.
      upload(scene.glow);
      gl.enable(gl.BLEND);
      gl.blendFunc(gl.ONE, gl.ONE);
      gl.depthMask(false);
      programs.glow.use();
      gl.uniformMatrix4fv(programs.glow.at("uViewProj"), false, viewProj);
      gl.uniformMatrix4fv(programs.glow.at("uSun"), false, sunMatrix);
      drawParts();
      gl.depthMask(true);
      gl.disable(gl.BLEND);
      gl.bindVertexArray(null);
      return viewProj;
    }

    return { draw, setRoutes };
  }

  window.BulwarkRender = { create };
})();

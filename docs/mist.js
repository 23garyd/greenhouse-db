// Drifting mist over a photo, like the greenhouse misting system.
// Each <canvas class="mist" data-strength="0.3" data-speed="1"> gets a small WebGL shader of layered noise.
// data-strength sets how dense the mist is; data-speed scales how fast it drifts (1 = default).
// Renders at half resolution, pauses when off screen, and stays still for reduced-motion users.
(function () {
  "use strict";
  const VERT = "attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}";
  const FRAG = [
    "precision mediump float;",
    "uniform vec2 r;uniform float t;uniform float s;",
    "float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}",
    "float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);",
    " return mix(mix(h(i),h(i+vec2(1.,0.)),f.x),mix(h(i+vec2(0.,1.)),h(i+vec2(1.,1.)),f.x),f.y);}",
    "float fbm(vec2 p){float v=0.,a=.5;for(int k=0;k<5;k++){v+=a*n(p);p=p*2.03+vec2(1.7,9.2);a*=.5;}return v;}",
    "void main(){",
    " vec2 uv=gl_FragCoord.xy/r;",
    " vec2 p=uv*vec2(r.x/r.y,1.)*1.8;",
    " float q=fbm(p+vec2(t*.25,t*.043));",
    " float m=fbm(p*1.4+vec2(q*1.6-t*.16,q*1.1+t*.032));",
    " float a=smoothstep(.32,.74,m)*s*(.6+.4*uv.y);",
    " gl_FragColor=vec4(vec3(a),a);",
    "}"
  ].join("\n");

  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function start(canvas) {
    const gl = canvas.getContext("webgl", { premultipliedAlpha: true, alpha: true, antialias: false });
    if (!gl) return;
    const prog = gl.createProgram();
    [[gl.VERTEX_SHADER, VERT], [gl.FRAGMENT_SHADER, FRAG]].forEach(([type, src]) => {
      const sh = gl.createShader(type);
      gl.shaderSource(sh, src);
      gl.compileShader(sh);
      gl.attachShader(prog, sh);
    });
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return;
    gl.useProgram(prog);
    const buf = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buf);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(prog, "p");
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    const uR = gl.getUniformLocation(prog, "r");
    const uT = gl.getUniformLocation(prog, "t");
    gl.uniform1f(gl.getUniformLocation(prog, "s"), parseFloat(canvas.dataset.strength || "0.3"));

    const offset = Math.random() * 200;
    const speed = parseFloat(canvas.dataset.speed || "1");
    let visible = false, raf = 0;

    function size() {
      const scale = 0.5;
      const w = Math.max(1, Math.round(canvas.clientWidth * scale));
      const h = Math.max(1, Math.round(canvas.clientHeight * scale));
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w; canvas.height = h;
        gl.viewport(0, 0, w, h);
      }
      gl.uniform2f(uR, w, h);
    }
    function frame(ms) {
      size();
      gl.uniform1f(uT, offset + (still ? 0 : (ms / 1000) * speed));
      gl.drawArrays(gl.TRIANGLES, 0, 3);
      if (visible && !still) raf = requestAnimationFrame(frame);
    }
    new IntersectionObserver((entries) => {
      visible = entries[0].isIntersecting;
      cancelAnimationFrame(raf);
      if (visible) raf = requestAnimationFrame(frame);
    }).observe(canvas);
    window.addEventListener("resize", () => { if (still) frame(0); });
  }

  document.querySelectorAll("canvas.mist").forEach(start);
})();

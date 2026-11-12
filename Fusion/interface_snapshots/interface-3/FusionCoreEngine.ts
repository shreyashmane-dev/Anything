/**
 * FUSION-AI — Authentic Sagar Tamang Ultron Holographic Core Engine (Three.js WebGL)
 * 
 * Exact, 100% faithful reproduction of Sagar Tamang's iconic Ultron core:
 * - Layer 1: Outer Shell (R=2.0) with 31 dense latitude rings, 24 meridians,
 *   4 bright cross-meridian bands (18 lines each, creating the iconic vertical beam),
 *   and wide equatorial band (20 lines).
 * - Layer 2: 30 curved surface grid panels with organic flickering.
 * - Layer 3: Secondary offset shell (R=2.12) with partial orbital arcs.
 * - Layer 4: Inner Core (R=0.9) with 8 winding 3D spiral geodesic helices.
 * - Layer 5: Innermost Core (R=0.25) with tumbling wireframe icosahedron and pulsating glow spheres.
 * - 1,700 3D Floating Code/Data Text Sprites (HEAP 4K, PATCH /, arc::new, pipe |>, kernel.d, etc.)
 *   drifting across outer, inner, and ambient orbital layers.
 * - 250 orbiting polyhedral debris satellites with vector trailing lines.
 * - 2,000 ambient dust particles with soft canvas radial gradient.
 * - Sweeping planar scan rings oscillating vertically.
 * - 15 hexagonal nodes on outer shell.
 * - Dual post-processing passes: UnrealBloomPass (strength 1.8, radius 0.4, threshold 0.2)
 *   and custom Chromatic Aberration + Warmth Grade ShaderPass.
 * - FUSION-AI dynamic state & voice reactivity coupling.
 */

import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { ShaderPass } from "three/addons/postprocessing/ShaderPass.js";

export type CoreActivity =
  | "standby"
  | "wake"
  | "listening"
  | "thinking"
  | "planning"
  | "executing"
  | "speaking"
  | "verifying"
  | "success"
  | "error"
  | "emergency_stop";

export interface FusionCoreController {
  setActivity(activity: CoreActivity): void;
  setAudioLevel(level: number): void;
  rotateBy(deltaTheta: number, deltaPhi: number): void;
  zoomBy(factor: number): void;
  zoomIn(): void;
  zoomOut(): void;
  resetView(): void;
  dispose(): void;
}

const HOME_POSITION = new THREE.Vector3(0, 0.4, 5.8);
const MIN_DISTANCE = 0.6;
const MAX_DISTANCE = 40.0;

export function initFusionCoreEngine(container: HTMLElement): FusionCoreController {
  let width = container.clientWidth || (typeof window !== "undefined" ? window.innerWidth : 1280);
  let height = container.clientHeight || (typeof window !== "undefined" ? window.innerHeight : 720);
  if (width < 10) width = window.innerWidth || 1280;
  if (height < 10) height = window.innerHeight || 720;

  // ── 1. SCENE & CAMERA ─────────────────────────────────────────────
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x050810); // Deep midnight black void

  const camera = new THREE.PerspectiveCamera(55, width / height, 0.1, 500);
  camera.position.copy(HOME_POSITION);
  camera.lookAt(0, 0, 0);

  // ── 2. WEBGL RENDERER ─────────────────────────────────────────────
  const renderer = new THREE.WebGLRenderer({
    antialias: true,
    alpha: true,
    powerPreference: "high-performance",
  });
  renderer.setSize(width, height);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setClearColor(0x050810, 1.0);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 0.8;

  renderer.domElement.style.position = "fixed";
  renderer.domElement.style.top = "0";
  renderer.domElement.style.left = "0";
  renderer.domElement.style.width = "100vw";
  renderer.domElement.style.height = "100vh";
  renderer.domElement.style.display = "block";
  renderer.domElement.style.zIndex = "0";
  renderer.domElement.style.pointerEvents = "auto";
  container.appendChild(renderer.domElement);

  // ── 3. POST-PROCESSING (AUTHENTIC BLOOM + CHROMATIC SHADER) ─────────
  const composer = new EffectComposer(renderer);
  const renderPass = new RenderPass(scene, camera);
  composer.addPass(renderPass);

  const bloom = new UnrealBloomPass(
    new THREE.Vector2(width, height),
    0.65, // Controlled bloom for sharp wireframe facets and crisp holographic glow
    0.35, // Radius
    0.35  // Threshold
  );
  composer.addPass(bloom);

  // Chromatic aberration + color grade shader pass
  const chromaticShader = {
    uniforms: {
      tDiffuse: { value: null },
      uTime: { value: 0 },
      uIntensity: { value: 0.003 },
    },
    vertexShader: `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      uniform sampler2D tDiffuse;
      uniform float uTime;
      uniform float uIntensity;
      varying vec2 vUv;
      void main() {
        vec2 dir = vUv - vec2(0.5);
        float d = length(dir);
        float offset = uIntensity * d;
        // Subtle ambient flicker
        float flicker = 1.0 + 0.02 * sin(uTime * 30.0) * sin(uTime * 7.3);
        vec4 cr = texture2D(tDiffuse, vUv + dir * offset);
        vec4 cg = texture2D(tDiffuse, vUv);
        vec4 cb = texture2D(tDiffuse, vUv - dir * offset * 0.5);
        gl_FragColor = vec4(cr.r, cg.g * 1.05, cb.b * 0.6, 1.0) * flicker;
        // Warm amber/gold grade
        gl_FragColor.rgb = mix(gl_FragColor.rgb, gl_FragColor.rgb * vec3(1.15, 0.85, 0.55), 0.3);
      }
    `,
  };
  const chromaticPass = new ShaderPass(chromaticShader);
  composer.addPass(chromaticPass);

  // ── 4. CAMERA CONTROLS ────────────────────────────────────────────
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.04;
  controls.minDistance = MIN_DISTANCE;
  controls.maxDistance = MAX_DISTANCE;
  controls.zoomSpeed = 1.4;
  controls.enablePan = false;

  // ── 5. AUTHENTIC COLORS ───────────────────────────────────────────
  const C_BRIGHT = 0xff9b35; // Refined warm amber
  const C_MID = 0xdd7700;
  const C_DIM = 0x884400;
  const C_FAINT = 0x553300;
  const C_HOT = 0xffe29a; // Soft golden-white illumination

  const orbGroup = new THREE.Group();
  orbGroup.position.set(0, 0.46, 0);
  orbGroup.scale.setScalar(0.74);
  scene.add(orbGroup);

  // ── TECHNOLOGICAL PEDESTAL BASE & VERTICAL BEAM (REFERENCE IMAGE) ──
  const pedestalGroup = new THREE.Group();
  pedestalGroup.position.set(0, -1.18, 0);

  const tierRadii = [1.35, 1.12, 0.92, 0.72, 0.48];
  tierRadii.forEach((r, idx) => {
    const yOff = idx * 0.045;
    const ringGeo = new THREE.RingGeometry(r - 0.015, r + 0.015, 100);
    const ringMat = new THREE.MeshBasicMaterial({
      color: idx === 0 ? C_MID : (idx === 4 ? C_HOT : C_BRIGHT),
      side: THREE.DoubleSide,
      transparent: true,
      opacity: 0.85 - idx * 0.08,
      blending: THREE.AdditiveBlending,
    });
    const ringMesh = new THREE.Mesh(ringGeo, ringMat);
    ringMesh.rotation.x = Math.PI / 2;
    ringMesh.position.y = yOff;
    pedestalGroup.add(ringMesh);

    const cylGeo = new THREE.CylinderGeometry(r, r + 0.02, 0.045, 64, 1, false);
    const cylMat = new THREE.MeshBasicMaterial({
      color: 0x08101e,
      side: THREE.DoubleSide,
    });
    const cyl = new THREE.Mesh(cylGeo, cylMat);
    cyl.position.y = yOff - 0.022;
    pedestalGroup.add(cyl);
  });

  // Glowing center beam emitter disc
  const emitterGeo = new THREE.CircleGeometry(0.38, 60);
  const emitterMat = new THREE.MeshBasicMaterial({
    color: C_HOT,
    transparent: true,
    opacity: 0.95,
    blending: THREE.AdditiveBlending,
  });
  const emitter = new THREE.Mesh(emitterGeo, emitterMat);
  emitter.rotation.x = -Math.PI / 2;
  emitter.position.y = 0.23;
  pedestalGroup.add(emitter);

  // Sharp vertical light pillar from pedestal through core
  const pillarGeo = new THREE.CylinderGeometry(0.018, 0.018, 8.0, 32, 1, true);
  const pillarMat = new THREE.MeshBasicMaterial({
    color: C_HOT,
    transparent: true,
    opacity: 0.85,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
  });
  const pillar = new THREE.Mesh(pillarGeo, pillarMat);
  pillar.position.y = 2.8;
  pedestalGroup.add(pillar);

  // Soft vertical beam outer halo
  const beamHaloGeo = new THREE.CylinderGeometry(0.065, 0.065, 8.0, 32, 1, true);
  const beamHaloMat = new THREE.MeshBasicMaterial({
    color: C_MID,
    transparent: true,
    opacity: 0.28,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
  });
  const beamHalo = new THREE.Mesh(beamHaloGeo, beamHaloMat);
  beamHalo.position.y = 2.8;
  pedestalGroup.add(beamHalo);

  orbGroup.add(pedestalGroup);

  // ── PROMINENT TILTED ORBIT RINGS & SATELLITES (REFERENCE IMAGE) ──
  const orbitRingGroup = new THREE.Group();

  function createTiltedOrbit(radiusX: number, radiusZ: number, rotX: number, rotY: number, rotZ: number) {
    const pts: THREE.Vector3[] = [];
    const segs = 180;
    for (let i = 0; i <= segs; i++) {
      const a = (i / segs) * Math.PI * 2;
      pts.push(new THREE.Vector3(radiusX * Math.cos(a), 0, radiusZ * Math.sin(a)));
    }
    const ring = new THREE.Line(
      new THREE.BufferGeometry().setFromPoints(pts),
      new THREE.LineBasicMaterial({
        color: C_BRIGHT,
        transparent: true,
        opacity: 0.75,
        blending: THREE.AdditiveBlending,
      })
    );
    ring.rotation.set(rotX, rotY, rotZ);
    return ring;
  }

  const orbit1 = createTiltedOrbit(1.95, 1.95, 1.15, 0.25, 0.15);
  const orbit2 = createTiltedOrbit(2.35, 2.35, -1.05, -0.35, 0.3);
  orbitRingGroup.add(orbit1);
  orbitRingGroup.add(orbit2);

  const satMat = new THREE.MeshBasicMaterial({
    color: C_HOT,
    blending: THREE.AdditiveBlending,
  });
  const satGeo = new THREE.SphereGeometry(0.055, 16, 16);
  const sat1 = new THREE.Mesh(satGeo, satMat);
  const sat2 = new THREE.Mesh(satGeo, satMat);
  orbitRingGroup.add(sat1);
  orbitRingGroup.add(sat2);

  orbGroup.add(orbitRingGroup);

  function lineMat(color: number, opacity = 1.0) {
    return new THREE.LineBasicMaterial({
      color,
      transparent: true,
      opacity,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    });
  }

  function latRing(radius: number, lat: number, segs = 120) {
    const r = radius * Math.cos(lat);
    const y = radius * Math.sin(lat);
    const pts: THREE.Vector3[] = [];
    for (let i = 0; i <= segs; i++) {
      const a = (i / segs) * Math.PI * 2;
      pts.push(new THREE.Vector3(r * Math.cos(a), y, r * Math.sin(a)));
    }
    return new THREE.BufferGeometry().setFromPoints(pts);
  }

  function meridian(radius: number, lon: number, segs = 120) {
    const pts: THREE.Vector3[] = [];
    for (let i = 0; i <= segs; i++) {
      const lat = (i / segs) * Math.PI - Math.PI / 2;
      pts.push(
        new THREE.Vector3(
          radius * Math.cos(lat) * Math.cos(lon),
          radius * Math.sin(lat),
          radius * Math.cos(lat) * Math.sin(lon)
        )
      );
    }
    return new THREE.BufferGeometry().setFromPoints(pts);
  }

  // ═════════════════════════════════════════════════════════════════
  // LAYER 1: OUTER SHELL (R1 = 2.0) — DENSE WIREFRAME PLANETARY GRID
  // ═════════════════════════════════════════════════════════════════
  const outerShell = new THREE.Group();
  const R1 = 2.0;

  // Delicate latitude rings (11 lines)
  for (let i = -5; i <= 5; i++) {
    const lat = (i / 5) * (Math.PI / 2) * 0.92;
    const opacity = i === 0 ? 0.35 : 0.14;
    const color = i === 0 ? C_BRIGHT : C_MID;
    outerShell.add(new THREE.Line(latRing(R1, lat), lineMat(color, opacity)));
  }

  // Delicate meridians (12 lines)
  for (let i = 0; i < 12; i++) {
    const lon = (i / 12) * Math.PI * 2;
    const isMajor = i % 3 === 0;
    outerShell.add(
      new THREE.Line(
        meridian(R1, lon),
        lineMat(isMajor ? C_BRIGHT : C_FAINT, isMajor ? 0.38 : 0.12)
      )
    );
  }

  // 4 subtle cross meridians
  const CROSS_LINES = 5;
  const CROSS_SPREAD = 0.18;
  for (let i = 0; i < 4; i++) {
    const lon = (i / 4) * Math.PI * 2;
    for (let j = 0; j < CROSS_LINES; j++) {
      const t = (j / (CROSS_LINES - 1)) * 2 - 1;
      const offset = (t * CROSS_SPREAD) / 2;
      const falloff = 1 - Math.abs(t) * 0.7;
      const opacity = 0.5 * falloff;
      const color = Math.abs(t) < 0.3 ? C_BRIGHT : C_MID;
      outerShell.add(
        new THREE.Line(meridian(R1, lon + offset, 200), lineMat(color, opacity))
      );
    }
  }

  // Clean equatorial band
  const EQ_LINES = 6;
  const EQ_SPREAD = 0.22;
  for (let j = 0; j < EQ_LINES; j++) {
    const t = (j / (EQ_LINES - 1)) * 2 - 1;
    const offset = (t * EQ_SPREAD) / 2;
    const falloff = 1 - Math.abs(t) * 0.65;
    const opacity = 0.45 * falloff;
    const color = Math.abs(t) < 0.3 ? C_BRIGHT : C_MID;
    outerShell.add(
      new THREE.Line(latRing(R1, offset, 200), lineMat(color, opacity))
    );
  }

  orbGroup.add(outerShell);

  // ═════════════════════════════════════════════════════════════════
  // LAYER 2: SURFACE GRID PANELS (R1 + 0.01) — CURVED SUB-SURFACE
  // ═════════════════════════════════════════════════════════════════
  const panelGroup = new THREE.Group();

  function createSpherePanel(
    latCenter: number,
    lonCenter: number,
    latSpan: number,
    lonSpan: number,
    radius: number,
    divisions = 4
  ) {
    const group = new THREE.Group();
    const mat = lineMat(C_DIM, 0.25);

    for (let i = 0; i <= divisions; i++) {
      const lat = latCenter - latSpan / 2 + (i / divisions) * latSpan;
      const pts: THREE.Vector3[] = [];
      for (let j = 0; j <= divisions * 4; j++) {
        const lon = lonCenter - lonSpan / 2 + (j / (divisions * 4)) * lonSpan;
        pts.push(
          new THREE.Vector3(
            radius * Math.cos(lat) * Math.cos(lon),
            radius * Math.sin(lat),
            radius * Math.cos(lat) * Math.sin(lon)
          )
        );
      }
      group.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), mat));
    }

    for (let j = 0; j <= divisions; j++) {
      const lon = lonCenter - lonSpan / 2 + (j / divisions) * lonSpan;
      const pts: THREE.Vector3[] = [];
      for (let i = 0; i <= divisions * 4; i++) {
        const lat = latCenter - latSpan / 2 + (i / (divisions * 4)) * latSpan;
        pts.push(
          new THREE.Vector3(
            radius * Math.cos(lat) * Math.cos(lon),
            radius * Math.sin(lat),
            radius * Math.cos(lat) * Math.sin(lon)
          )
        );
      }
      group.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints(pts), mat));
    }

    return group;
  }

  for (let i = 0; i < 30; i++) {
    const lat = (Math.random() - 0.5) * Math.PI * 0.8;
    const lon = Math.random() * Math.PI * 2;
    const size = 0.15 + Math.random() * 0.25;
    const panel = createSpherePanel(
      lat,
      lon,
      size,
      size,
      R1 + 0.01,
      3 + Math.floor(Math.random() * 3)
    );
    panelGroup.add(panel);
  }
  orbGroup.add(panelGroup);

  // ═════════════════════════════════════════════════════════════════
  // LAYER 3: SECONDARY SHELL (R2 = 2.12) — PARTIAL ARCS
  // ═════════════════════════════════════════════════════════════════
  const shell2 = new THREE.Group();
  const R2 = 2.12;

  for (let i = 0; i < 16; i++) {
    const lat = (Math.random() - 0.5) * Math.PI * 0.85;
    const startLon = Math.random() * Math.PI * 2;
    const arcLen = 0.3 + Math.random() * 1.2;
    const pts: THREE.Vector3[] = [];
    const segs = 60;
    const r = R2 * Math.cos(lat);
    const y = R2 * Math.sin(lat);
    for (let j = 0; j <= segs; j++) {
      const a = startLon + (j / segs) * arcLen;
      pts.push(new THREE.Vector3(r * Math.cos(a), y, r * Math.sin(a)));
    }
    shell2.add(
      new THREE.Line(
        new THREE.BufferGeometry().setFromPoints(pts),
        lineMat(C_MID, 0.2 + Math.random() * 0.3)
      )
    );
  }

  for (let i = 0; i < 12; i++) {
    const lon = Math.random() * Math.PI * 2;
    const startLat = (Math.random() - 0.5) * Math.PI * 0.8;
    const arcLen = 0.3 + Math.random() * 0.8;
    const pts: THREE.Vector3[] = [];
    const segs = 40;
    for (let j = 0; j <= segs; j++) {
      const lat = startLat + (j / segs) * arcLen;
      pts.push(
        new THREE.Vector3(
          R2 * Math.cos(lat) * Math.cos(lon),
          R2 * Math.sin(lat),
          R2 * Math.cos(lat) * Math.sin(lon)
        )
      );
    }
    shell2.add(
      new THREE.Line(
        new THREE.BufferGeometry().setFromPoints(pts),
        lineMat(C_DIM, 0.15 + Math.random() * 0.2)
      )
    );
  }
  orbGroup.add(shell2);

  // ═════════════════════════════════════════════════════════════════
  // LAYER 4: INNER CORE (R3 = 0.9) — 8 SPIRAL GEODESIC HELICES
  // ═════════════════════════════════════════════════════════════════
  const innerCore = new THREE.Group();
  const R3 = 0.9;

  for (let s = 0; s < 8; s++) {
    const pts: THREE.Vector3[] = [];
    const turns = 3 + Math.random() * 2;
    const segs = 300;
    const phase = (s / 8) * Math.PI * 2;
    for (let i = 0; i <= segs; i++) {
      const t = i / segs;
      const lat = t * Math.PI - Math.PI / 2;
      const lon = t * turns * Math.PI * 2 + phase;
      pts.push(
        new THREE.Vector3(
          R3 * Math.cos(lat) * Math.cos(lon),
          R3 * Math.sin(lat),
          R3 * Math.cos(lat) * Math.sin(lon)
        )
      );
    }
    innerCore.add(
      new THREE.Line(
        new THREE.BufferGeometry().setFromPoints(pts),
        lineMat(C_BRIGHT, 0.3 + Math.random() * 0.2)
      )
    );
  }

  for (let i = -6; i <= 6; i++) {
    const lat = (i / 6) * (Math.PI / 2) * 0.9;
    innerCore.add(new THREE.Line(latRing(R3, lat, 80), lineMat(C_DIM, 0.2)));
  }

  for (let i = 0; i < 12; i++) {
    const lon = (i / 12) * Math.PI * 2;
    innerCore.add(new THREE.Line(meridian(R3, lon, 80), lineMat(C_DIM, 0.15)));
  }

  orbGroup.add(innerCore);

  // ═════════════════════════════════════════════════════════════════
  // LAYER 5: INNERMOST CORE — FACETED 3D ICOSAHEDRON & GLOW NODES (REFERENCE IMAGE)
  // ═════════════════════════════════════════════════════════════════
  const coreR = 0.88;

  const icoGeo = new THREE.IcosahedronGeometry(coreR, 1);
  const icoEdges = new THREE.EdgesGeometry(icoGeo);
  const icoWireMat = new THREE.LineBasicMaterial({
    color: 0xffaa33,
    transparent: true,
    opacity: 0.95,
  });
  const icoWire = new THREE.LineSegments(icoEdges, icoWireMat);
  orbGroup.add(icoWire);

  // Faceted semi-translucent glowing amber crystal faces matching reference
  const icoFacesMat = new THREE.MeshBasicMaterial({
    color: 0x994400,
    transparent: true,
    opacity: 0.28,
    side: THREE.DoubleSide,
  });
  const icoFaces = new THREE.Mesh(icoGeo, icoFacesMat);
  orbGroup.add(icoFaces);

  // Luminous vertex nodes on the icosahedral core
  const vertGeo = new THREE.SphereGeometry(0.022, 8, 8);
  const vertMat = new THREE.MeshBasicMaterial({
    color: 0xffdd66,
  });
  const icoVerts = new THREE.InstancedMesh(vertGeo, vertMat, icoGeo.attributes.position.count);
  const dummyObj = new THREE.Object3D();
  for (let i = 0; i < icoGeo.attributes.position.count; i++) {
    dummyObj.position.fromBufferAttribute(icoGeo.attributes.position, i);
    dummyObj.updateMatrix();
    icoVerts.setMatrixAt(i, dummyObj.matrix);
  }
  orbGroup.add(icoVerts);

  const coreSphereMat = new THREE.MeshBasicMaterial({
    color: C_HOT,
    transparent: true,
    opacity: 0.05,
    blending: THREE.AdditiveBlending,
  });
  const coreSphere = new THREE.Mesh(new THREE.SphereGeometry(0.20, 16, 16), coreSphereMat);
  orbGroup.add(coreSphere);

  const glowSphereMat = new THREE.MeshBasicMaterial({
    color: C_MID,
    transparent: true,
    opacity: 0.03,
    blending: THREE.AdditiveBlending,
  });
  const glowSphere = new THREE.Mesh(new THREE.SphereGeometry(0.55, 16, 16), glowSphereMat);
  orbGroup.add(glowSphere);

  // ═════════════════════════════════════════════════════════════════
  // 3D FLOATING CODE TEXT BILLBOARDS (THE SIGNATURE ULTRON LOOK)
  // ═════════════════════════════════════════════════════════════════
  const codeSnippets = [
    "sys.init()", "0xFF3A", "malloc()", ">> SCAN", "void*", "ACK",
    "SYNC OK", "ptr_ref", "exec()", "hash256", "::bind", "core.0",
    "01101001", "10110100", ">>> RDY", "HEAP 4K", "TCP/SYN",
    "mutex.lk", "IRQ 0x7", "DMA xfer", "REG EAX", "FAULT 0",
    "kernel.d", "pipe |>", "chmod +x", "fork()", "SIGTERM",
    "eth0: UP", "AES-256", "RSA 4096", "TLS 1.3", "HTTP/2",
    "latency", "200 OK", "PATCH /", "fn main", "use std",
    "impl Orb", "async {}", "spawn()", "arc::new", ".unwrap",
  ];

  interface SpriteDrift {
    phi: number;
    theta: number;
    r: number;
    speed: number;
  }

  function makeTextSprite(text: string, size = 0.08) {
    const c = document.createElement("canvas");
    c.width = 256;
    c.height = 32;
    const ctx = c.getContext("2d")!;
    ctx.font = "bold 14px Courier New";
    const alpha = 0.35 + Math.random() * 0.55;
    ctx.fillStyle = `rgba(255, ${(130 + Math.random() * 80) | 0}, ${(20 + Math.random() * 30) | 0}, ${alpha})`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(text, 128, 16);
    const tex = new THREE.CanvasTexture(c);
    tex.minFilter = THREE.LinearFilter;
    const s = new THREE.Sprite(
      new THREE.SpriteMaterial({
        map: tex,
        transparent: true,
        blending: THREE.AdditiveBlending,
        depthWrite: false,
      })
    );
    s.scale.set(size * 5, size * 0.7, 1);
    return s;
  }

  function scatterText(
    count: number,
    sizeFn: () => number,
    rFn: () => number,
    speedScale: [number, number]
  ) {
    const group = new THREE.Group();
    for (let i = 0; i < count; i++) {
      const sp = makeTextSprite(
        codeSnippets[Math.floor(Math.random() * codeSnippets.length)],
        sizeFn()
      );
      const phi = Math.acos(2 * Math.random() - 1);
      const theta = Math.random() * Math.PI * 2;
      const r = rFn();
      sp.position.set(
        r * Math.sin(phi) * Math.cos(theta),
        r * Math.cos(phi),
        r * Math.sin(phi) * Math.sin(theta)
      );
      sp.userData = {
        phi,
        theta,
        r,
        speed:
          (speedScale[0] + Math.random() * speedScale[1]) *
          (Math.random() > 0.5 ? 1 : -1),
      } satisfies SpriteDrift;
      group.add(sp);
    }
    return group;
  }

  // 1,200 outer code text sprites drifting over outer sphere
  const textOuter = scatterText(
    1200,
    () => 0.04 + Math.random() * 0.04,
    () => R1 + 0.03 + Math.random() * 0.08,
    [0.0002, 0.0008]
  );
  orbGroup.add(textOuter);

  // 100 inner code text sprites drifting over inner core
  const textInner = scatterText(
    100,
    () => 0.03 + Math.random() * 0.03,
    () => R3 + 0.02,
    [0.0005, 0.001]
  );
  orbGroup.add(textInner);

  // 400 floating ambient text snippets between shells
  const textAmbient = scatterText(
    400,
    () => 0.03,
    () => R3 + 0.2 + Math.random() * (R1 - R3 - 0.3),
    [0.0003, 0.0006]
  );
  orbGroup.add(textAmbient);

  // ═════════════════════════════════════════════════════════════════
  // ORBITING DEBRIS / SATELLITES (250 MULTI-AXIS POLYHEDRA)
  // ═════════════════════════════════════════════════════════════════
  const debrisGeos = [
    new THREE.IcosahedronGeometry(0.012, 0),
    new THREE.IcosahedronGeometry(0.02, 0),
    new THREE.IcosahedronGeometry(0.03, 1),
    new THREE.IcosahedronGeometry(0.008, 0),
    new THREE.TetrahedronGeometry(0.015, 0),
    new THREE.OctahedronGeometry(0.018, 0),
  ];

  interface DebrisOrbit {
    orbitR: number;
    speed: number;
    tiltX: number;
    tiltZ: number;
    phase: number;
  }

  const debris: THREE.Mesh[] = [];
  for (let i = 0; i < 250; i++) {
    const geo = debrisGeos[Math.floor(Math.random() * debrisGeos.length)];
    const mat = new THREE.MeshBasicMaterial({
      color: Math.random() > 0.7 ? C_BRIGHT : C_MID,
      transparent: true,
      opacity: 0.3 + Math.random() * 0.6,
      blending: THREE.AdditiveBlending,
    });
    const mesh = new THREE.Mesh(geo, mat);
    const orbitR = 1.2 + Math.random() * 4.0;
    const speed = (0.08 + Math.random() * 0.6) * (Math.random() > 0.5 ? 1 : -1);
    const tiltX = (Math.random() - 0.5) * Math.PI * 0.9;
    const tiltZ = (Math.random() - 0.5) * Math.PI * 0.5;
    const phase = Math.random() * Math.PI * 2;
    mesh.userData = { orbitR, speed, tiltX, tiltZ, phase } satisfies DebrisOrbit;
    debris.push(mesh);
    orbGroup.add(mesh);

    if (Math.random() > 0.85) {
      const trailPts: THREE.Vector3[] = [];
      for (let j = 0; j <= 15; j++) {
        const a = -(j / 15) * 0.3;
        trailPts.push(
          new THREE.Vector3(
            orbitR * Math.cos(a + phase),
            orbitR * 0.08 * Math.sin(a * 3),
            orbitR * Math.sin(a + phase)
          )
        );
      }
      const trail = new THREE.Line(
        new THREE.BufferGeometry().setFromPoints(trailPts),
        lineMat(C_FAINT, 0.08)
      );
      mesh.add(trail);
    }
  }

  // ═════════════════════════════════════════════════════════════════
  // AMBIENT DUST PARTICLES (2,000 SOFT GLOWING POINTS)
  // ═════════════════════════════════════════════════════════════════
  const dustCount = 2000;
  const dustPos = new Float32Array(dustCount * 3);
  for (let i = 0; i < dustCount; i++) {
    const rr = 0.5 + Math.pow(Math.random(), 0.6) * 7.0;
    const theta = Math.random() * Math.PI * 2;
    const phi = Math.acos(2 * Math.random() - 1);
    dustPos[i * 3] = rr * Math.sin(phi) * Math.cos(theta);
    dustPos[i * 3 + 1] = rr * Math.cos(phi);
    dustPos[i * 3 + 2] = rr * Math.sin(phi) * Math.sin(theta);
  }
  const dustGeo = new THREE.BufferGeometry();
  dustGeo.setAttribute("position", new THREE.Float32BufferAttribute(dustPos, 3));

  const dotC = document.createElement("canvas");
  dotC.width = dotC.height = 64;
  const dCtx = dotC.getContext("2d")!;
  const g = dCtx.createRadialGradient(32, 32, 0, 32, 32, 32);
  g.addColorStop(0, "rgba(255,170,48,1)");
  g.addColorStop(0.2, "rgba(255,120,20,0.6)");
  g.addColorStop(0.5, "rgba(200,80,0,0.15)");
  g.addColorStop(1, "rgba(100,40,0,0)");
  dCtx.fillStyle = g;
  dCtx.fillRect(0, 0, 64, 64);

  const dustMat = new THREE.PointsMaterial({
    map: new THREE.CanvasTexture(dotC),
    size: 0.04,
    transparent: true,
    opacity: 0.5,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    sizeAttenuation: true,
    color: C_BRIGHT,
  });
  const dustPoints = new THREE.Points(dustGeo, dustMat);
  orbGroup.add(dustPoints);

  // ═════════════════════════════════════════════════════════════════
  // SCANNING RINGS (VERTICAL SWEEP)
  // ═════════════════════════════════════════════════════════════════
  function makeScanRing(radius: number, thickness = 0.015) {
    const geo = new THREE.RingGeometry(radius - thickness, radius + thickness, 120);
    const mat = new THREE.MeshBasicMaterial({
      color: C_BRIGHT,
      transparent: true,
      opacity: 0,
      blending: THREE.AdditiveBlending,
      side: THREE.DoubleSide,
      depthWrite: false,
    });
    const mesh = new THREE.Mesh(geo, mat);
    mesh.rotation.x = Math.PI / 2;
    return mesh;
  }

  const scanRing1 = makeScanRing(R1, 0.01);
  const scanRing2 = makeScanRing(R1 * 0.7, 0.008);
  orbGroup.add(scanRing1, scanRing2);

  // Hexagonal nodes on outer shell
  for (let i = 0; i < 15; i++) {
    const phi = Math.acos(2 * Math.random() - 1);
    const theta = Math.random() * Math.PI * 2;
    const r = R1 + 0.02;
    const hexGeo = new THREE.CircleGeometry(0.03 + Math.random() * 0.02, 6);
    const hexEdges = new THREE.EdgesGeometry(hexGeo);
    const hex = new THREE.LineSegments(hexEdges, lineMat(C_MID, 0.5));
    hex.position.set(
      r * Math.sin(phi) * Math.cos(theta),
      r * Math.cos(phi),
      r * Math.sin(phi) * Math.sin(theta)
    );
    hex.lookAt(0, 0, 0);
    outerShell.add(hex);
  }

  // ═════════════════════════════════════════════════════════════════
  // DYNAMIC FUSION-AI STATE & AUDIO WAVE REACTIVITY
  // ═════════════════════════════════════════════════════════════════
  let currentActivity: CoreActivity = "standby";
  let pulseRate = 1.0;
  let rotationVelocity = 1.0;
  let audioReactivity = 0.0;

  function applyActivityState(act: CoreActivity) {
    currentActivity = act;
    switch (act) {
      case "listening":
        pulseRate = 1.6;
        rotationVelocity = 1.3;
        break;
      case "thinking":
      case "planning":
        pulseRate = 2.2;
        rotationVelocity = 1.8;
        break;
      case "executing":
        pulseRate = 2.6;
        rotationVelocity = 2.2;
        break;
      case "speaking":
        pulseRate = 1.8;
        rotationVelocity = 1.4;
        break;
      case "emergency_stop":
        pulseRate = 3.2;
        rotationVelocity = 0.2;
        break;
      case "standby":
      default:
        pulseRate = 1.0;
        rotationVelocity = 1.0;
        break;
    }
  }

  // ═════════════════════════════════════════════════════════════════
  // KINETIC ANIMATION LOOP
  // ═════════════════════════════════════════════════════════════════
  const clock = new THREE.Clock();
  let flickerTimer = 0;
  let rafId = 0;
  let disposed = false;

  function animate() {
    if (disposed) return;
    rafId = requestAnimationFrame(animate);
    const t = clock.getElapsedTime() * pulseRate;

    // 1. Outer shell rotation & wobble
    outerShell.rotation.y += 0.0015 * rotationVelocity;
    outerShell.rotation.x = Math.sin(t * 0.08) * 0.05;

    // 2. Panel group follows shell
    panelGroup.rotation.y += 0.0018 * rotationVelocity;
    panelGroup.rotation.x = Math.sin(t * 0.08 + 0.5) * 0.04;

    // 3. Secondary shell counter-rotates slowly
    shell2.rotation.y -= 0.001 * rotationVelocity;
    shell2.rotation.z = Math.sin(t * 0.12) * 0.03;

    // 4. Inner core counter-rotates faster (the iconic vortex)
    innerCore.rotation.y -= 0.005 * rotationVelocity;
    innerCore.rotation.z += 0.002 * rotationVelocity;
    innerCore.rotation.x = Math.cos(t * 0.1) * 0.08;

    // 5. Innermost wireframe tumbles
    icoWire.rotation.x += 0.008 * rotationVelocity;
    icoWire.rotation.y += 0.012 * rotationVelocity;
    icoFaces.rotation.copy(icoWire.rotation);
    icoVerts.rotation.copy(icoWire.rotation);

    // 6. Core pulse & breathing
    const wave1 = Math.sin(t * 1.2);
    const wave3 = Math.pow(Math.max(0, Math.sin(t * 0.4)), 5);
    const wave4 = Math.pow(Math.max(0, Math.sin(t * 0.7 + 2)), 8);
    const fadeOut = Math.pow(Math.max(0, Math.sin(t * 0.25)), 3);
    const surge = (wave3 * 1.5 + wave4 * 2.0) * (1.0 + audioReactivity * 0.9);

    const coreScale = 1 + surge + Math.sin(t * 5) * 0.05 + audioReactivity * 0.2;
    coreSphere.scale.setScalar(coreScale);

    const coreOpacity = Math.max(
      0,
      (0.08 + wave1 * 0.05 + surge * 0.2 + audioReactivity * 0.2) * (1 - fadeOut * 0.95)
    );
    coreSphereMat.opacity = Math.min(0.6, coreOpacity);

    glowSphere.scale.setScalar(1 + surge * 0.8);
    glowSphereMat.opacity = Math.max(0, (0.03 + surge * 0.08) * (1 - fadeOut * 0.9));

    icoWire.scale.setScalar(1 + surge * 0.25);
    icoFaces.scale.copy(icoWire.scale);
    icoVerts.scale.copy(icoWire.scale);
    icoWireMat.opacity = Math.min(1.0, 0.75 + surge * 0.25);

    // 7. Debris satellite orbits
    debris.forEach((d) => {
      const u = d.userData as DebrisOrbit;
      const a = t * u.speed + u.phase;
      d.position.set(
        u.orbitR * Math.cos(a) * Math.cos(u.tiltX),
        u.orbitR * Math.sin(u.tiltX) * Math.sin(a * 0.8) + Math.sin(a * 0.3 + u.tiltZ) * 0.2,
        u.orbitR * Math.sin(a) * Math.cos(u.tiltZ)
      );
      d.rotation.x += 0.015;
      d.rotation.z += 0.01;
    });

    // 8. 3D Floating Code Text drift
    const driftGroups: [THREE.Group, number][] = [
      [textOuter, 1],
      [textInner, 2],
      [textAmbient, 1.2],
    ];
    for (const [group, mult] of driftGroups) {
      group.children.forEach((sp) => {
        const u = sp.userData as SpriteDrift;
        u.theta += u.speed * mult;
        sp.position.set(
          u.r * Math.sin(u.phi) * Math.cos(u.theta),
          u.r * Math.cos(u.phi),
          u.r * Math.sin(u.phi) * Math.sin(u.theta)
        );
      });
    }

    // 9. Scanning rings sweeping vertically
    const scanY1 = Math.sin(t * 0.4) * R1;
    scanRing1.position.y = scanY1;
    const scanS1 = Math.sqrt(Math.max(0, R1 * R1 - scanY1 * scanY1)) / R1;
    scanRing1.scale.set(scanS1, scanS1, 1);
    (scanRing1.material as THREE.MeshBasicMaterial).opacity = 0.2 * scanS1;

    const scanY2 = Math.sin(t * 0.6 + 2) * R3;
    scanRing2.position.y = scanY2;
    const scanS2 = Math.sqrt(Math.max(0, R3 * R3 - scanY2 * scanY2)) / R3;
    scanRing2.scale.set(scanS2, scanS2, 1);
    (scanRing2.material as THREE.MeshBasicMaterial).opacity = 0.15 * scanS2;

    // 10. Dust rotation
    dustPoints.rotation.y += 0.0002;

    // 11. Random organic panel flicker
    flickerTimer += 0.016;
    if (flickerTimer > 0.1) {
      flickerTimer = 0;
      panelGroup.children.forEach((p) => {
        if (Math.random() > 0.95) {
          p.visible = !p.visible;
        }
      });
    }

    // 12. Dynamic bloom pulse
    bloom.strength = 0.65 + Math.sin(t * 0.8) * 0.08;

    // 13. Update chromatic aberration time
    chromaticPass.uniforms.uTime.value = t;

    // 14. Animate prominent reference image satellites on tilted orbits
    const satAngle1 = t * 0.32;
    const p1 = new THREE.Vector3(1.95 * Math.cos(satAngle1), 0, 1.95 * Math.sin(satAngle1));
    p1.applyEuler(new THREE.Euler(1.15, 0.25, 0.15));
    sat1.position.copy(p1);

    const satAngle2 = -t * 0.26 + 2.4;
    const p2 = new THREE.Vector3(2.35 * Math.cos(satAngle2), 0, 2.35 * Math.sin(satAngle2));
    p2.applyEuler(new THREE.Euler(-1.05, -0.35, 0.3));
    sat2.position.copy(p2);

    controls.update();

    try {
      composer.render();
    } catch {
      renderer.render(scene, camera);
    }
  }

  animate();

  // ── RESIZE HANDLER ────────────────────────────────────────────────
  function handleResize() {
    const w = window.innerWidth;
    const h = window.innerHeight;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h);
    composer.setSize(w, h);
  }
  window.addEventListener("resize", handleResize);

  return {
    setActivity(activity: CoreActivity) {
      applyActivityState(activity);
    },
    setAudioLevel(level: number) {
      audioReactivity = Math.max(0, Math.min(1, level));
    },
    rotateBy(deltaTheta: number, deltaPhi: number) {
      const offset = camera.position.clone().sub(controls.target);
      const spherical = new THREE.Spherical().setFromVector3(offset);
      spherical.theta -= deltaTheta;
      spherical.phi = THREE.MathUtils.clamp(spherical.phi - deltaPhi, 0.05, Math.PI - 0.05);
      spherical.makeSafe();
      offset.setFromSpherical(spherical);
      camera.position.copy(controls.target).add(offset);
      camera.lookAt(controls.target);
    },
    zoomBy(factor: number) {
      const offset = camera.position.clone().sub(controls.target);
      const dist = THREE.MathUtils.clamp(offset.length() * factor, MIN_DISTANCE, MAX_DISTANCE);
      offset.setLength(dist);
      camera.position.copy(controls.target).add(offset);
    },
    zoomIn() {
      const offset = camera.position.clone().sub(controls.target);
      const dist = THREE.MathUtils.clamp(offset.length() * 0.65, MIN_DISTANCE, MAX_DISTANCE);
      offset.setLength(dist);
      camera.position.copy(controls.target).add(offset);
    },
    zoomOut() {
      const offset = camera.position.clone().sub(controls.target);
      const dist = THREE.MathUtils.clamp(offset.length() * 1.55, MIN_DISTANCE, MAX_DISTANCE);
      offset.setLength(dist);
      camera.position.copy(controls.target).add(offset);
    },
    resetView() {
      camera.position.copy(HOME_POSITION);
      controls.target.set(0, 0, 0);
      camera.lookAt(controls.target);
      controls.update();
    },
    dispose() {
      disposed = true;
      cancelAnimationFrame(rafId);
      window.removeEventListener("resize", handleResize);
      controls.dispose();
      scene.traverse((obj) => {
        const mesh = obj as THREE.Mesh;
        if (mesh.geometry) mesh.geometry.dispose();
        const mats = Array.isArray(mesh.material) ? mesh.material : [mesh.material];
        for (const mat of mats) {
          if (!mat) continue;
          const anyMat = mat as THREE.Material & { map?: THREE.Texture };
          anyMat.map?.dispose();
          mat.dispose();
        }
      });
      composer.dispose();
      renderer.dispose();
      if (container.contains(renderer.domElement)) {
        container.removeChild(renderer.domElement);
      }
    },
  };
}

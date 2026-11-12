/**
 * FUSION-AI — Anime Mecha Dual-Polarity 3D Holographic Core Engine (Three.js WebGL)
 *
 * Signature Red (#FF1E42) & Electric Blue (#00D4FF) 3D Anime Reactor:
 * - Obsidian deep-space void backdrop with 3D perspective cyber-grid floor.
 * - Dual-polarity volumetric plasma glass sphere (Crimson Red + Electric Blue opposing currents).
 * - Suspended inner 3D mecha octahedron crystal & geodesic wireframe cage inside the sphere.
 * - Counter-rotating 3D tilted gyroscope torus rings + orbiting crystalline prism shards.
 * - 260 deep-Z parallax energy motes + interactive cursor tilt & OrbitControls.
 * - Twin phase-opposed Crimson/Blue audio-reactive soundwaves & sharp HUD greeting label.
 */

import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

export type CoreActivity =
  | "idle"
  | "connecting"
  | "listening"
  | "thinking"
  | "processing"
  | "responding"
  | "speaking"
  | "error"
  | "disabled"
  // Legacy aliases for backward compatibility
  | "standby"
  | "wake"
  | "planning"
  | "executing"
  | "verifying"
  | "success"
  | "emergency_stop";

export interface FusionCoreController {
  setActivity(activity: CoreActivity): void;
  setAudioLevel(level: number, bass?: number, mid?: number, treble?: number): void;
  rotateBy(deltaTheta: number, deltaPhi: number): void;
  zoomBy(factor: number): void;
  zoomIn(): void;
  zoomOut(): void;
  resetView(): void;
  dispose(): void;
}

const HOME_POSITION = new THREE.Vector3(0, 0.35, 5.4);
const MIN_DISTANCE = 2.4;
const MAX_DISTANCE = 14.0;

// GPU 3D Simplex noise chunk
const NOISE_GLSL = `
vec4 permute(vec4 x){return mod(((x*34.0)+1.0)*x, 289.0);}
vec4 taylorInvSqrt(vec4 r){return 1.79284291400159 - 0.85373472095314 * r;}

float snoise(vec3 v){
  const vec2 C = vec2(1.0/6.0, 1.0/3.0);
  const vec4 D = vec4(0.0, 0.5, 1.0, 2.0);
  vec3 i  = floor(v + dot(v, C.yyy));
  vec3 x0 = v - i + dot(i, C.xxx);
  vec3 g = step(x0.yzx, x0.xyz);
  vec3 l = 1.0 - g;
  vec3 i1 = min(g.xyz, l.zxy);
  vec3 i2 = max(g.xyz, l.zxy);
  vec3 x1 = x0 - i1 + 1.0 * C.xxx;
  vec3 x2 = x0 - i2 + 2.0 * C.xxx;
  vec3 x3 = x0 - 1.0 + 3.0 * C.xxx;
  i = mod(i, 289.0);
  vec4 p = permute(permute(permute(
             i.z + vec4(0.0, i1.z, i2.z, 1.0))
           + i.y + vec4(0.0, i1.y, i2.y, 1.0))
           + i.x + vec4(0.0, i1.x, i2.x, 1.0));
  float n_ = 0.142857142857;
  vec3  ns = n_ * D.wyz - D.xzx;
  vec4 j = p - 49.0 * floor(p * ns.z * ns.z);
  vec4 x_ = floor(j * ns.z);
  vec4 y_ = floor(j - 7.0 * x_);
  vec4 x = x_ *ns.x + ns.yyyy;
  vec4 y = y_ *ns.x + ns.yyyy;
  vec4 h = 1.0 - abs(x) - abs(y);
  vec4 b0 = vec4(x.xy, y.xy);
  vec4 b1 = vec4(x.zw, y.zw);
  vec4 s0 = floor(b0)*2.0 + 1.0;
  vec4 s1 = floor(b1)*2.0 + 1.0;
  vec4 sh = -step(h, vec4(0.0));
  vec4 a0 = b0.xzyw + s0.xzyw*sh.xxyy;
  vec4 a1 = b1.xzyw + s1.xzyw*sh.zzww;
  vec3 p0 = vec3(a0.xy, h.x);
  vec3 p1 = vec3(a0.zw, h.y);
  vec3 p2 = vec3(a1.xy, h.z);
  vec3 p3 = vec3(a1.zw, h.w);
  vec4 norm = taylorInvSqrt(vec4(dot(p0,p0), dot(p1,p1), dot(p2, p2), dot(p3,p3)));
  p0 *= norm.x; p1 *= norm.y; p2 *= norm.z; p3 *= norm.w;
  vec4 m = max(0.6 - vec4(dot(x0,x0), dot(x1,x1), dot(x2,x2), dot(x3,x3)), 0.0);
  m = m * m;
  return 42.0 * dot(m*m, vec4(dot(p0,x0), dot(p1,x1), dot(p2,x2), dot(p3,x3)));
}

float fbm(vec3 p) {
  float f = 0.0;
  f += 0.5000 * snoise(p); p = p * 2.02;
  f += 0.2500 * snoise(p); p = p * 2.03;
  f += 0.1250 * snoise(p);
  return f;
}
`;

export function initFusionCoreEngine(
  container: HTMLElement,
  options?: { onCoreClick?: () => void }
): FusionCoreController {
  let width = container.clientWidth || (typeof window !== "undefined" ? window.innerWidth : 1280);
  let height = container.clientHeight || (typeof window !== "undefined" ? window.innerHeight : 720);
  if (width < 10) width = window.innerWidth || 1280;
  if (height < 10) height = window.innerHeight || 720;

  // ── 1. THREE SCENE & CAMERA ─────────────────────────────────────────────
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x03040a);
  scene.fog = new THREE.FogExp2(0x03040a, 0.055);

  const camera = new THREE.PerspectiveCamera(48, width / height, 0.1, 100);
  camera.position.copy(HOME_POSITION);
  camera.lookAt(0, 0, 0);

  // ── 2. WEBGL RENDERER ───────────────────────────────────────────────────
  const renderer = new THREE.WebGLRenderer({
    antialias: true,
    alpha: true,
    powerPreference: "high-performance",
  });
  renderer.setSize(width, height);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setClearColor(0x03040a, 1.0);
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.28;

  renderer.domElement.style.position = "fixed";
  renderer.domElement.style.top = "0";
  renderer.domElement.style.left = "0";
  renderer.domElement.style.width = "100vw";
  renderer.domElement.style.height = "100vh";
  renderer.domElement.style.display = "block";
  renderer.domElement.style.zIndex = "0";
  renderer.domElement.style.pointerEvents = "auto";
  renderer.domElement.style.cursor = "pointer";
  container.appendChild(renderer.domElement);

  // ── 3. ORBIT CONTROLS + PARALLAX ROOT ───────────────────────────────────
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.055;
  controls.rotateSpeed = 0.75;
  controls.zoomSpeed = 0.85;
  controls.minDistance = MIN_DISTANCE;
  controls.maxDistance = MAX_DISTANCE;
  controls.enablePan = false;

  const reactorRoot = new THREE.Group();
  scene.add(reactorRoot);

  // ── 4. STATE UNIFORMS & TARGETS ─────────────────────────────────────────
  const coreUniforms = {
    uTime: { value: 0 },
    uAudioLevel: { value: 0.0 },
    uBass: { value: 0.0 },
    uMid: { value: 0.0 },
    uTreble: { value: 0.0 },
    uActivityIntensity: { value: 1.0 },
    uActivityColor: { value: new THREE.Color(0x00d4ff) },
    uSecondaryColor: { value: new THREE.Color(0xff1e42) },
    uStateMode: { value: 0.0 },
  };

  let targetAudioLevel = 0.0;
  let currentAudioLevel = 0.0;
  let targetBass = 0.0;
  let currentBass = 0.0;
  let targetMid = 0.0;
  let currentMid = 0.0;
  let targetTreble = 0.0;
  let currentTreble = 0.0;

  let targetActivityIntensity = 1.0;
  let targetActivityColor = new THREE.Color(0x00d4ff);
  let targetSecondaryColor = new THREE.Color(0xff1e42);
  let targetParallaxX = 0.0;
  let targetParallaxY = 0.0;
  let currentParallaxX = 0.0;
  let currentParallaxY = 0.0;

  // ── 5. DUAL-POLARITY ANIME AURA BACKDROP (RED vs BLUE) ──────────────────
  const backdropCanvas = document.createElement("canvas");
  backdropCanvas.width = 512;
  backdropCanvas.height = 512;
  const bdCtx = backdropCanvas.getContext("2d")!;
  const bdGrad = bdCtx.createLinearGradient(0, 0, 512, 512);
  bdGrad.addColorStop(0.0, "rgba(255, 30, 66, 0.34)");
  bdGrad.addColorStop(0.48, "rgba(37, 99, 235, 0.24)");
  bdGrad.addColorStop(1.0, "rgba(0, 212, 255, 0.36)");
  bdCtx.fillStyle = bdGrad;
  bdCtx.beginPath();
  bdCtx.arc(256, 256, 252, 0, Math.PI * 2);
  bdCtx.fill();
  bdCtx.globalCompositeOperation = "destination-in";
  const maskGrad = bdCtx.createRadialGradient(256, 256, 15, 256, 256, 256);
  maskGrad.addColorStop(0.0, "rgba(255,255,255,0.95)");
  maskGrad.addColorStop(0.55, "rgba(255,255,255,0.4)");
  maskGrad.addColorStop(1.0, "rgba(255,255,255,0)");
  bdCtx.fillStyle = maskGrad;
  bdCtx.fillRect(0, 0, 512, 512);

  const backdropTex = new THREE.CanvasTexture(backdropCanvas);
  const backdropMat = new THREE.SpriteMaterial({
    map: backdropTex,
    blending: THREE.AdditiveBlending,
    transparent: true,
    opacity: 0.9,
    depthWrite: false,
  });
  const backdropSprite = new THREE.Sprite(backdropMat);
  backdropSprite.scale.set(6.8, 6.8, 1);
  backdropSprite.position.set(0, 0, -0.8);
  reactorRoot.add(backdropSprite);

  // ── 6. 3D PERSPECTIVE HOLOGRAPHIC ARENA FLOOR GRID ──────────────────────
  const floorGeo = new THREE.PlaneGeometry(28, 28, 1, 1);
  const floorMat = new THREE.ShaderMaterial({
    vertexShader: `
      varying vec3 vWorldPos;
      void main() {
        vec4 wp = modelMatrix * vec4(position, 1.0);
        vWorldPos = wp.xyz;
        gl_Position = projectionMatrix * viewMatrix * wp;
      }
    `,
    fragmentShader: `
      varying vec3 vWorldPos;
      uniform float uTime;
      uniform float uActivityIntensity;

      void main() {
        vec2 coord = vWorldPos.xz * 0.9;
        vec2 grid = abs(fract(coord - 0.5) - 0.5) / fwidth(coord);
        float line = min(grid.x, grid.y);
        float gridMask = 1.0 - min(line, 1.0);

        float dist = length(vWorldPos.xz);
        float radialFade = smoothstep(13.0, 1.6, dist);
        float wavePulse = 0.55 + 0.45 * sin(dist * 1.4 - uTime * 2.2);

        vec3 redCol = vec3(1.0, 0.12, 0.28);
        vec3 blueCol = vec3(0.0, 0.84, 1.0);
        float split = smoothstep(-3.0, 3.0, vWorldPos.x - vWorldPos.z * 0.35);
        vec3 col = mix(redCol, blueCol, split);

        float alpha = gridMask * radialFade * (0.22 + 0.18 * wavePulse) * uActivityIntensity;
        if (alpha < 0.005) discard;
        gl_FragColor = vec4(col * 1.3, alpha);
      }
    `,
    uniforms: {
      uTime: coreUniforms.uTime,
      uActivityIntensity: coreUniforms.uActivityIntensity,
    },
    transparent: true,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    side: THREE.DoubleSide,
  });
  const floorMesh = new THREE.Mesh(floorGeo, floorMat);
  floorMesh.rotation.x = -Math.PI / 2;
  floorMesh.position.y = -2.25;
  scene.add(floorMesh);

  // ── 7. INNER 3D ANIME REACTOR CRYSTAL & GEODESIC CAGE ───────────────────
  const innerCrystalGroup = new THREE.Group();
  reactorRoot.add(innerCrystalGroup);

  const crystalGeo = new THREE.OctahedronGeometry(0.62, 0);
  const crystalMat = new THREE.MeshBasicMaterial({
    color: 0xff1e42,
    wireframe: true,
    transparent: true,
    opacity: 0.72,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const crystalMesh = new THREE.Mesh(crystalGeo, crystalMat);
  innerCrystalGroup.add(crystalMesh);

  const cageGeo = new THREE.IcosahedronGeometry(0.92, 1);
  const cageMat = new THREE.MeshBasicMaterial({
    color: 0x00d4ff,
    wireframe: true,
    transparent: true,
    opacity: 0.24,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const cageMesh = new THREE.Mesh(cageGeo, cageMat);
  innerCrystalGroup.add(cageMesh);

  // ── 8. DUAL-POLARITY 3D PLASMA SPHERE (CRIMSON RED + ELECTRIC BLUE) ─────
  const orbRadius = 1.28;
  const orbGeometry = new THREE.SphereGeometry(orbRadius, 128, 128);

  const orbVertexShader = `
    ${NOISE_GLSL}
    varying vec3 vNormal;
    varying vec3 vViewPosition;
    varying vec3 vWorldPosition;
    varying vec2 vUv;
    varying float vDisplacement;
    uniform float uTime;
    uniform float uAudioLevel;
    uniform float uBass;
    uniform float uMid;
    uniform float uTreble;
    uniform float uStateMode;

    void main() {
      vUv = uv;
      vNormal = normalize(normalMatrix * normal);

      vec3 pos = position;
      float fluidNoise = snoise(pos * 1.55 + vec3(uTime * 0.25, uTime * 0.42, uTime * 0.28));

      float audioDeform = (uBass * 0.12 + uMid * 0.06);
      if (uStateMode == 2.0) {
        audioDeform *= 2.1;
      }

      float disp = fluidNoise * (0.04 + audioDeform * 0.28);
      vDisplacement = disp;

      vec3 displaced = pos + normal * disp;
      vec4 mvPosition = modelViewMatrix * vec4(displaced, 1.0);
      vViewPosition = -mvPosition.xyz;
      vWorldPosition = (modelMatrix * vec4(displaced, 1.0)).xyz;
      gl_Position = projectionMatrix * mvPosition;
    }
  `;

  const orbFragmentShader = `
    ${NOISE_GLSL}
    varying vec3 vNormal;
    varying vec3 vViewPosition;
    varying vec3 vWorldPosition;
    varying vec2 vUv;
    varying float vDisplacement;
    uniform float uTime;
    uniform float uAudioLevel;
    uniform float uMid;
    uniform float uActivityIntensity;
    uniform vec3 uActivityColor;
    uniform vec3 uSecondaryColor;
    uniform float uStateMode;

    void main() {
      vec3 N = normalize(vNormal);
      vec3 V = normalize(vViewPosition);

      float NdotV = clamp(dot(N, V), 0.0, 1.0);
      float fresnel = pow(1.0 - NdotV, 2.3);
      float rimSuper = pow(1.0 - NdotV, 8.5);

      vec3 deepVoid = vec3(0.015, 0.015, 0.045);

      float flowSpeed = 0.34 + uMid * 0.55;
      vec3 p = vWorldPosition * 1.65;
      vec3 q = vec3(
        fbm(p + vec3(0.0, uTime * flowSpeed, 0.2)),
        fbm(p + vec3(0.3, uTime * flowSpeed * 0.85, 0.5)),
        fbm(p + vec3(0.6, uTime * flowSpeed * 1.15, 0.1))
      );
      float causticPattern = fbm(p + q * 1.7 + vec3(0.0, uTime * flowSpeed * 0.6, 0.0));

      // Anime cel-stepped energy ribbon modulation
      float celRibbon = smoothstep(0.18, 0.32, causticPattern) * 0.65 + smoothstep(0.55, 0.65, causticPattern) * 0.55;

      // Dual-polarity swirl between crimson red and electric cyber blue
      float polarityAngle = atan(vWorldPosition.y, vWorldPosition.x) + uTime * 0.45 + causticPattern * 2.4;
      float polarityMix = sin(polarityAngle) * 0.5 + 0.5;

      vec3 redEnergy = uSecondaryColor;
      vec3 blueEnergy = uActivityColor;
      vec3 dualPlasma = mix(redEnergy, blueEnergy, polarityMix);

      if (uStateMode == 5.0) {
        dualPlasma = mix(vec3(1.0, 0.08, 0.22), vec3(1.0, 0.35, 0.15), causticPattern);
      }

      vec3 internalFluid = mix(deepVoid, dualPlasma * (0.9 + celRibbon * 0.65), smoothstep(0.08, 0.72, causticPattern + uAudioLevel * 0.28));

      // Crisp split anime Fresnel rim (Crimson edge vs Electric Blue edge)
      float rimSplit = clamp(sin(atan(vNormal.y, vNormal.x) - 0.65 + uTime * 0.3) * 0.5 + 0.5, 0.0, 1.0);
      vec3 rimColor = mix(redEnergy * 1.25, blueEnergy * 1.25, rimSplit);

      vec3 L = normalize(vec3(0.65, 0.9, 0.55));
      vec3 H = normalize(L + V);
      float specPower = pow(max(dot(N, H), 0.0), 42.0);
      vec3 specularGlint = vec3(0.96, 0.98, 1.0) * specPower * (0.6 + fresnel * 2.6);

      vec3 glassRim = rimColor * fresnel * 2.5 + vec3(0.95, 0.98, 1.0) * rimSuper * 1.65;
      vec3 finalColor = (internalFluid + glassRim + specularGlint) * uActivityIntensity;

      float alpha = clamp(0.52 + fresnel * 0.44 + specPower * 0.35, 0.0, 0.98);
      gl_FragColor = vec4(finalColor, alpha);
    }
  `;

  const orbMaterial = new THREE.ShaderMaterial({
    vertexShader: orbVertexShader,
    fragmentShader: orbFragmentShader,
    uniforms: coreUniforms,
    transparent: true,
    depthWrite: false,
  });

  const orbMesh = new THREE.Mesh(orbGeometry, orbMaterial);
  reactorRoot.add(orbMesh);

  // ── 9. TRUE 3D COUNTER-ROTATING MECHA GYROSCOPE RINGS ───────────────────
  const gyroGroup = new THREE.Group();
  reactorRoot.add(gyroGroup);

  const ring1Geo = new THREE.TorusGeometry(1.74, 0.018, 16, 128);
  const ring1Mat = new THREE.MeshBasicMaterial({
    color: 0xff1e42,
    transparent: true,
    opacity: 0.78,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const ring1Mesh = new THREE.Mesh(ring1Geo, ring1Mat);
  ring1Mesh.rotation.set(0.45, 0.3, 0.1);
  gyroGroup.add(ring1Mesh);

  const ring2Geo = new THREE.TorusGeometry(1.94, 0.015, 16, 128);
  const ring2Mat = new THREE.MeshBasicMaterial({
    color: 0x00d4ff,
    transparent: true,
    opacity: 0.82,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const ring2Mesh = new THREE.Mesh(ring2Geo, ring2Mat);
  ring2Mesh.rotation.set(-0.62, -0.4, 0.35);
  gyroGroup.add(ring2Mesh);

  const ring3Geo = new THREE.TorusGeometry(2.16, 0.012, 12, 96, Math.PI * 1.45);
  const ring3Mat = new THREE.MeshBasicMaterial({
    color: 0x2563eb,
    transparent: true,
    opacity: 0.65,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const ring3Mesh = new THREE.Mesh(ring3Geo, ring3Mat);
  ring3Mesh.rotation.set(1.05, 0.15, -0.5);
  gyroGroup.add(ring3Mesh);

  // Outer planar HUD reticle ring facing camera
  const ringGroup = new THREE.Group();
  reactorRoot.add(ringGroup);

  const crescentRingGeo = new THREE.PlaneGeometry(5.1, 5.1, 48, 48);
  const crescentRingMat = new THREE.ShaderMaterial({
    vertexShader: `
      varying vec2 vUv;
      void main() {
        vUv = uv;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
      }
    `,
    fragmentShader: `
      varying vec2 vUv;
      uniform float uTime;
      uniform float uAudioLevel;
      uniform float uBass;
      uniform float uActivityIntensity;

      void main() {
        vec2 uv = vUv * 2.0 - 1.0;
        float r = length(uv);
        float angle = atan(uv.y, uv.x);

        float ring = smoothstep(0.68, 0.77, r) * smoothstep(0.92, 0.79, r);
        float ticks = step(0.82, sin(angle * 24.0 + uTime * 0.5)) * smoothstep(0.73, 0.76, r) * smoothstep(0.84, 0.80, r);
        float crescent = pow(abs(cos(angle - uTime * 0.25)), 1.4);

        vec3 redCol = vec3(1.0, 0.12, 0.26);
        vec3 blueCol = vec3(0.0, 0.84, 1.0);
        float split = sin(angle - uTime * 0.35) * 0.5 + 0.5;
        vec3 col = mix(redCol, blueCol, split);

        float pulse = 1.0 + sin(uTime * 2.2) * 0.08 + uBass * 0.35 + uAudioLevel * 0.25;
        float alpha = (ring * (0.28 + crescent * 0.62) + ticks * 0.55) * pulse * 0.85 * uActivityIntensity;

        if (alpha < 0.005) discard;
        gl_FragColor = vec4(col * alpha * 1.4, alpha);
      }
    `,
    uniforms: {
      uTime: coreUniforms.uTime,
      uAudioLevel: coreUniforms.uAudioLevel,
      uBass: coreUniforms.uBass,
      uActivityIntensity: coreUniforms.uActivityIntensity,
    },
    transparent: true,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    side: THREE.DoubleSide,
  });
  const crescentRingMesh = new THREE.Mesh(crescentRingGeo, crescentRingMat);
  ringGroup.add(crescentRingMesh);

  // ── 10. 6 ORBITING 3D ANIME PRISM SHARDS ────────────────────────────────
  const shardsGroup = new THREE.Group();
  reactorRoot.add(shardsGroup);

  const shardGeo = new THREE.OctahedronGeometry(0.095, 0);
  const shardRedMat = new THREE.MeshBasicMaterial({
    color: 0xff1e42,
    transparent: true,
    opacity: 0.92,
    blending: THREE.AdditiveBlending,
  });
  const shardBlueMat = new THREE.MeshBasicMaterial({
    color: 0x00d4ff,
    transparent: true,
    opacity: 0.92,
    blending: THREE.AdditiveBlending,
  });

  const shards: Array<{ mesh: THREE.Mesh; radius: number; speed: number; phase: number; tilt: number }> = [];
  for (let i = 0; i < 6; i++) {
    const isRed = i % 2 === 0;
    const mesh = new THREE.Mesh(shardGeo, isRed ? shardRedMat : shardBlueMat);
    mesh.scale.set(0.75, 1.55, 0.75);
    shardsGroup.add(mesh);
    shards.push({
      mesh,
      radius: 2.02 + (i % 3) * 0.22,
      speed: (isRed ? 0.52 : -0.48) + i * 0.04,
      phase: (i * Math.PI * 2) / 6,
      tilt: (i % 2 === 0 ? 1 : -1) * (0.35 + i * 0.09),
    });
  }

  // ── 11. 3D RED & BLUE ENERGY MOTES FIELD ────────────────────────────────
  const particleCount = 260;
  const particlePositions = new Float32Array(particleCount * 3);
  const particleColors = new Float32Array(particleCount * 3);
  const cRed = new THREE.Color(0xff1e42);
  const cBlue = new THREE.Color(0x00d4ff);

  for (let i = 0; i < particleCount; i++) {
    const r = 2.4 + Math.random() * 6.5;
    const theta = Math.random() * Math.PI * 2;
    const y = (Math.random() - 0.5) * 6.0;
    particlePositions[i * 3 + 0] = Math.cos(theta) * r;
    particlePositions[i * 3 + 1] = y;
    particlePositions[i * 3 + 2] = Math.sin(theta) * r - 1.2;

    const c = i % 2 === 0 ? cRed : cBlue;
    particleColors[i * 3 + 0] = c.r;
    particleColors[i * 3 + 1] = c.g;
    particleColors[i * 3 + 2] = c.b;
  }

  const particleGeo = new THREE.BufferGeometry();
  particleGeo.setAttribute("position", new THREE.BufferAttribute(particlePositions, 3));
  particleGeo.setAttribute("color", new THREE.BufferAttribute(particleColors, 3));

  const particleMat = new THREE.PointsMaterial({
    size: 0.048,
    vertexColors: true,
    transparent: true,
    opacity: 0.75,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const particleField = new THREE.Points(particleGeo, particleMat);
  scene.add(particleField);

  // ── 12. TWIN HARMONIC RED-BLUE SOUNDWAVE ────────────────────────────────
  const waveLinesGroup = new THREE.Group();
  reactorRoot.add(waveLinesGroup);

  const wavePointsCount = 160;
  const numHarmonicLines = 14;

  const waveShaderMat = new THREE.ShaderMaterial({
    vertexShader: `
      attribute float alpha;
      attribute float phaseOffset;
      attribute float freqMultiplier;
      attribute float ampMultiplier;
      attribute float wavePolarity;
      varying float vAlpha;
      varying float vX;
      varying float vPolarity;
      uniform float uTime;
      uniform float uAudioLevel;
      uniform float uMid;
      uniform float uStateMode;

      void main() {
        vAlpha = alpha;
        vX = position.x;
        vPolarity = wavePolarity;

        float x = position.x;
        float leftPeak = exp(-pow((x + 0.22) * 5.2, 2.0)) * 0.36;
        float rightPeak = exp(-pow((x - 0.22) * 4.4, 2.0)) * 0.22;
        float smoothEnv = (leftPeak + rightPeak + exp(-x * x * 3.8) * 0.08);

        float sensitivity = 0.55 + (uAudioLevel * 1.9 + uMid * 1.15);
        if (uStateMode == 2.0) sensitivity *= 1.85;
        if (uStateMode == 4.0) sensitivity *= 2.05;

        float t = uTime * 4.4 + phaseOffset;
        float harmonicWave = sin(x * (6.5 * freqMultiplier) + t) * 0.7
                           + sin(x * (13.0 * freqMultiplier) - t * 0.9) * 0.25
                           + sin(x * (22.0 * freqMultiplier) + t * 1.5) * 0.05;

        float y = harmonicWave * smoothEnv * sensitivity * ampMultiplier;
        vec3 displaced = vec3(x, y, position.z);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(displaced, 1.0);
      }
    `,
    fragmentShader: `
      varying float vAlpha;
      varying float vX;
      varying float vPolarity;
      uniform float uTime;
      uniform float uAudioLevel;

      void main() {
        vec3 crimson = vec3(1.0, 0.14, 0.28);
        vec3 electricBlue = vec3(0.0, 0.85, 1.0);
        float waveBlend = clamp(vPolarity * 0.7 + (sin(vX * 3.2 + uTime * 2.4) * 0.5 + 0.5) * 0.3, 0.0, 1.0);
        vec3 waveColor = mix(crimson, electricBlue, waveBlend);

        float intensity = 1.45 + uAudioLevel * 1.25;
        gl_FragColor = vec4(waveColor * intensity, vAlpha * 0.9);
      }
    `,
    uniforms: {
      uTime: coreUniforms.uTime,
      uAudioLevel: coreUniforms.uAudioLevel,
      uMid: coreUniforms.uMid,
      uStateMode: coreUniforms.uStateMode,
    },
    transparent: true,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    depthTest: false,
  });

  for (let l = 0; l < numHarmonicLines; l++) {
    const waveGeo = new THREE.BufferGeometry();
    const wavePos = new Float32Array(wavePointsCount * 3);
    const waveAlpha = new Float32Array(wavePointsCount);
    const phaseOffsets = new Float32Array(wavePointsCount);
    const freqMultipliers = new Float32Array(wavePointsCount);
    const ampMultipliers = new Float32Array(wavePointsCount);
    const polarities = new Float32Array(wavePointsCount);

    const normL = l / (numHarmonicLines - 1);
    const phase = l * 0.48;
    const freq = 0.85 + normL * 0.40;
    const amp = 0.45 + Math.sin(normL * Math.PI) * 0.65;
    const zOffset = 0.025 * (l - numHarmonicLines / 2);
    const polarity = l % 2 === 0 ? 1.0 : 0.0;

    for (let i = 0; i < wavePointsCount; i++) {
      const t = i / (wavePointsCount - 1);
      const x = -1.14 + t * 2.28;
      wavePos[i * 3 + 0] = x;
      wavePos[i * 3 + 1] = 0;
      wavePos[i * 3 + 2] = zOffset;

      waveAlpha[i] = Math.sin(t * Math.PI) * (0.4 + amp * 0.6);
      phaseOffsets[i] = phase;
      freqMultipliers[i] = freq;
      ampMultipliers[i] = amp;
      polarities[i] = polarity;
    }

    waveGeo.setAttribute("position", new THREE.BufferAttribute(wavePos, 3));
    waveGeo.setAttribute("alpha", new THREE.BufferAttribute(waveAlpha, 1));
    waveGeo.setAttribute("phaseOffset", new THREE.BufferAttribute(phaseOffsets, 1));
    waveGeo.setAttribute("freqMultiplier", new THREE.BufferAttribute(freqMultipliers, 1));
    waveGeo.setAttribute("ampMultiplier", new THREE.BufferAttribute(ampMultipliers, 1));
    waveGeo.setAttribute("wavePolarity", new THREE.BufferAttribute(polarities, 1));

    const line = new THREE.Line(waveGeo, waveShaderMat);
    waveLinesGroup.add(line);
  }

  // ── 13. VOICE ASSISTANT GREETING LABEL ──────────────────────────────────
  const textCanvas = document.createElement("canvas");
  textCanvas.width = 2048;
  textCanvas.height = 512;
  const textCtx = textCanvas.getContext("2d")!;

  const renderTextSprite = (label: string) => {
    textCtx.clearRect(0, 0, 2048, 512);
    textCtx.font = "600 84px 'Rajdhani', 'Segoe UI', Roboto, sans-serif";
    textCtx.textAlign = "center";
    textCtx.textBaseline = "middle";
    textCtx.fillStyle = "rgba(244, 247, 255, 0.96)";
    textCtx.shadowColor = "rgba(0, 212, 255, 0.85)";
    textCtx.shadowBlur = 20;
    textCtx.fillText(label, 1024, 256);
  };

  renderTextSprite("Hi, how can i Help you ...");

  const textTexture = new THREE.CanvasTexture(textCanvas);
  const textSpriteMat = new THREE.SpriteMaterial({
    map: textTexture,
    transparent: true,
    opacity: 0.95,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
  });
  const textSprite = new THREE.Sprite(textSpriteMat);
  textSprite.scale.set(3.45, 0.86, 1);
  textSprite.position.set(0, -0.3, 0.22);
  reactorRoot.add(textSprite);

  // ── 14. CLICK-TO-TALK RAYCASTER & PARALLAX CURSOR TRACKING ──────────────
  const raycaster = new THREE.Raycaster();
  const mouse = new THREE.Vector2();

  let isDragging = false;
  let pointerDownPos = { x: 0, y: 0 };

  const onPointerDown = (e: MouseEvent) => {
    isDragging = false;
    pointerDownPos = { x: e.clientX, y: e.clientY };
  };

  const onPointerMove = (e: MouseEvent) => {
    if (Math.hypot(e.clientX - pointerDownPos.x, e.clientY - pointerDownPos.y) > 6) {
      isDragging = true;
    }
    const nx = (e.clientX / Math.max(1, window.innerWidth)) * 2 - 1;
    const ny = (e.clientY / Math.max(1, window.innerHeight)) * 2 - 1;
    targetParallaxX = nx * 0.24;
    targetParallaxY = -ny * 0.16;
  };

  const onPointerUp = (e: MouseEvent) => {
    if (isDragging) return;
    const rect = renderer.domElement.getBoundingClientRect();
    mouse.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
    mouse.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;

    raycaster.setFromCamera(mouse, camera);
    const intersects = raycaster.intersectObject(orbMesh);
    if (intersects.length > 0) {
      options?.onCoreClick?.();
    }
  };

  renderer.domElement.addEventListener("mousedown", onPointerDown);
  window.addEventListener("mousemove", onPointerMove);
  renderer.domElement.addEventListener("mouseup", onPointerUp);

  // ── 15. ANIMATION & RENDER LOOP (60+ FPS) ───────────────────────────────
  const startTime = typeof performance !== "undefined" ? performance.now() : Date.now();
  let animationFrameId: number;

  const animate = () => {
    animationFrameId = requestAnimationFrame(animate);

    const now = typeof performance !== "undefined" ? performance.now() : Date.now();
    const elapsed = (now - startTime) * 0.001;
    coreUniforms.uTime.value = elapsed;

    currentAudioLevel += (targetAudioLevel - currentAudioLevel) * 0.18;
    currentBass += (targetBass - currentBass) * 0.18;
    currentMid += (targetMid - currentMid) * 0.18;
    currentTreble += (targetTreble - currentTreble) * 0.18;

    coreUniforms.uAudioLevel.value = currentAudioLevel;
    coreUniforms.uBass.value = currentBass;
    coreUniforms.uMid.value = currentMid;
    coreUniforms.uTreble.value = currentTreble;

    coreUniforms.uActivityIntensity.value += (targetActivityIntensity - coreUniforms.uActivityIntensity.value) * 0.1;
    coreUniforms.uActivityColor.value.lerp(targetActivityColor, 0.1);
    coreUniforms.uSecondaryColor.value.lerp(targetSecondaryColor, 0.1);

    // Smooth 3D cursor tilt parallax
    currentParallaxX += (targetParallaxX - currentParallaxX) * 0.06;
    currentParallaxY += (targetParallaxY - currentParallaxY) * 0.06;
    reactorRoot.rotation.y = currentParallaxX;
    reactorRoot.rotation.x = currentParallaxY;

    const activityBoost = 1.0 + currentAudioLevel * 1.4 + (coreUniforms.uStateMode.value === 3.0 ? 0.85 : 0.0);

    // Inner core crystal counter-rotation
    crystalMesh.rotation.y = elapsed * 0.72 * activityBoost;
    crystalMesh.rotation.x = elapsed * 0.41;
    cageMesh.rotation.y = -elapsed * 0.34;
    cageMesh.rotation.z = elapsed * 0.22;
    const crystalScale = 1.0 + currentBass * 0.18 + Math.sin(elapsed * 2.4) * 0.04;
    innerCrystalGroup.scale.setScalar(crystalScale);

    // Plasma sphere organic rotation
    orbMesh.rotation.y = elapsed * 0.12;
    orbMesh.rotation.x = Math.sin(elapsed * 0.18) * 0.08;

    // 3D tilted mecha gyroscope rings
    ring1Mesh.rotation.z = elapsed * 0.38 * activityBoost;
    ring1Mesh.rotation.x = 0.45 + Math.sin(elapsed * 0.6) * 0.12;
    ring2Mesh.rotation.z = -elapsed * 0.32 * activityBoost;
    ring2Mesh.rotation.y = -0.4 + Math.cos(elapsed * 0.5) * 0.14;
    ring3Mesh.rotation.z = elapsed * 0.48 * activityBoost;
    const gyroScale = 1.0 + currentBass * 0.08;
    gyroGroup.scale.setScalar(gyroScale);

    // Orbiting 3D anime prism shards
    for (const s of shards) {
      const a = elapsed * s.speed * activityBoost + s.phase;
      s.mesh.position.set(
        Math.cos(a) * s.radius,
        Math.sin(a * 1.3) * Math.sin(s.tilt) * 0.75,
        Math.sin(a) * s.radius
      );
      s.mesh.rotation.y = -a + Math.PI * 0.5;
      s.mesh.rotation.z = elapsed * 1.1;
    }

    // Deep Z-space energy particle drift
    particleField.rotation.y = elapsed * 0.035;

    // Outer HUD reticle ring + waveform face camera cleanly
    ringGroup.lookAt(camera.position);
    const ringScale = 1.0 + Math.sin(elapsed * 1.5) * 0.015 + currentBass * 0.04;
    ringGroup.scale.set(ringScale, ringScale, 1.0);

    waveLinesGroup.lookAt(camera.position);
    textSprite.position.set(0, -0.3, 0.22);

    controls.update();
    renderer.render(scene, camera);
  };

  animate();

  // ── 16. RESIZE HANDLER ──────────────────────────────────────────────────
  const handleResize = () => {
    const w = container.clientWidth || window.innerWidth;
    const h = container.clientHeight || window.innerHeight;
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    renderer.setSize(w, h);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  };
  window.addEventListener("resize", handleResize);

  // ── 17. PUBLIC CONTROLLER INTERFACE ─────────────────────────────────────
  return {
    setActivity(activity: CoreActivity) {
      switch (activity) {
        case "connecting":
        case "wake":
          targetActivityIntensity = 1.25;
          targetActivityColor = new THREE.Color(0x00d4ff);
          targetSecondaryColor = new THREE.Color(0xff1e42);
          coreUniforms.uStateMode.value = 1.0;
          renderTextSprite("Linking neural reactor...");
          textTexture.needsUpdate = true;
          break;
        case "listening":
          targetActivityIntensity = 1.38;
          targetActivityColor = new THREE.Color(0x00e5ff);
          targetSecondaryColor = new THREE.Color(0xff2a55);
          coreUniforms.uStateMode.value = 2.0;
          targetAudioLevel = Math.max(targetAudioLevel, 0.45);
          renderTextSprite("Listening to commander...");
          textTexture.needsUpdate = true;
          break;
        case "thinking":
        case "processing":
        case "planning":
        case "executing":
        case "verifying":
          targetActivityIntensity = 1.44;
          targetActivityColor = new THREE.Color(0x2563eb);
          targetSecondaryColor = new THREE.Color(0xff1e42);
          coreUniforms.uStateMode.value = 3.0;
          renderTextSprite("Synthesizing strike plan...");
          textTexture.needsUpdate = true;
          break;
        case "responding":
          targetActivityIntensity = 1.42;
          targetActivityColor = new THREE.Color(0x00d4ff);
          targetSecondaryColor = new THREE.Color(0xff1e42);
          coreUniforms.uStateMode.value = 3.5;
          renderTextSprite("Generating response...");
          textTexture.needsUpdate = true;
          break;
        case "speaking":
          targetActivityIntensity = 1.48;
          targetActivityColor = new THREE.Color(0x00d4ff);
          targetSecondaryColor = new THREE.Color(0xff1e42);
          coreUniforms.uStateMode.value = 4.0;
          targetAudioLevel = Math.max(targetAudioLevel, 0.65);
          renderTextSprite("FUSION-AI Speaking");
          textTexture.needsUpdate = true;
          break;
        case "error":
        case "emergency_stop":
          targetActivityIntensity = 1.35;
          targetActivityColor = new THREE.Color(0xff1e42);
          targetSecondaryColor = new THREE.Color(0xb91c1c);
          coreUniforms.uStateMode.value = 5.0;
          renderTextSprite("Overdrive Alert");
          textTexture.needsUpdate = true;
          break;
        case "disabled":
          targetActivityIntensity = 0.4;
          targetActivityColor = new THREE.Color(0x475569);
          targetSecondaryColor = new THREE.Color(0x7f1d1d);
          coreUniforms.uStateMode.value = 6.0;
          renderTextSprite("System Standby");
          textTexture.needsUpdate = true;
          break;
        case "idle":
        case "standby":
        case "success":
        default:
          targetActivityIntensity = 1.08;
          targetActivityColor = new THREE.Color(0x00d4ff);
          targetSecondaryColor = new THREE.Color(0xff1e42);
          coreUniforms.uStateMode.value = 0.0;
          targetAudioLevel = 0.0;
          renderTextSprite("Hi, how can i Help you ...");
          textTexture.needsUpdate = true;
          break;
      }
    },

    setAudioLevel(level: number, bass = 0.0, mid = 0.0, treble = 0.0) {
      targetAudioLevel = THREE.MathUtils.clamp(level, 0.0, 1.0);
      targetBass = THREE.MathUtils.clamp(bass, 0.0, 1.0);
      targetMid = THREE.MathUtils.clamp(mid, 0.0, 1.0);
      targetTreble = THREE.MathUtils.clamp(treble, 0.0, 1.0);
    },

    rotateBy(deltaTheta: number, deltaPhi: number) {
      const spherical = new THREE.Spherical().setFromVector3(camera.position);
      spherical.theta += deltaTheta;
      spherical.phi = THREE.MathUtils.clamp(spherical.phi + deltaPhi, 0.1, Math.PI - 0.1);
      camera.position.setFromSpherical(spherical);
      camera.lookAt(0, 0, 0);
      controls.update();
    },

    zoomBy(factor: number) {
      const dist = camera.position.length() * factor;
      if (dist >= MIN_DISTANCE && dist <= MAX_DISTANCE) {
        camera.position.setLength(dist);
        controls.update();
      }
    },

    zoomIn() {
      this.zoomBy(0.85);
    },

    zoomOut() {
      this.zoomBy(1.18);
    },

    resetView() {
      camera.position.copy(HOME_POSITION);
      camera.lookAt(0, 0, 0);
      controls.reset();
    },

    dispose() {
      cancelAnimationFrame(animationFrameId);
      window.removeEventListener("resize", handleResize);
      renderer.domElement.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("mousemove", onPointerMove);
      renderer.domElement.removeEventListener("mouseup", onPointerUp);
      controls.dispose();

      orbGeometry.dispose();
      orbMaterial.dispose();
      crystalGeo.dispose();
      crystalMat.dispose();
      cageGeo.dispose();
      cageMat.dispose();
      ring1Geo.dispose();
      ring1Mat.dispose();
      ring2Geo.dispose();
      ring2Mat.dispose();
      ring3Geo.dispose();
      ring3Mat.dispose();
      shardGeo.dispose();
      shardRedMat.dispose();
      shardBlueMat.dispose();
      particleGeo.dispose();
      particleMat.dispose();
      floorGeo.dispose();
      floorMat.dispose();
      crescentRingGeo.dispose();
      crescentRingMat.dispose();
      waveLinesGroup.children.forEach((child) => {
        if (child instanceof THREE.Line) {
          child.geometry.dispose();
        }
      });
      waveShaderMat.dispose();
      backdropMat.dispose();
      backdropTex.dispose();
      textTexture.dispose();
      textSpriteMat.dispose();

      if (renderer.domElement && renderer.domElement.parentNode) {
        renderer.domElement.parentNode.removeChild(renderer.domElement);
      }
      renderer.dispose();
    },
  };
}

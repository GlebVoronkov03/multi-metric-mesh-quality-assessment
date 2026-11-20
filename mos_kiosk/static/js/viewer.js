import * as THREE from "three";
import { OBJLoader } from "three/addons/loaders/OBJLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const CREAM = 0xf4f1ea;
const CLAY = 0x7a7d82;
const CAM_DIST = 3.2;
const FRAME_MARGIN = 1.3;

function clayMat() {
  return new THREE.MeshStandardMaterial({
    color: CLAY,
    roughness: 0.62,
    metalness: 0.04,
    side: THREE.DoubleSide,
  });
}

function applyClay(root) {
  const mat = clayMat();
  root.traverse((ch) => {
    if (ch.isMesh) {
      ch.material = mat;
      ch.geometry.computeVertexNormals();
    }
  });
}

function wrapCentered(obj, center) {
  const wrap = new THREE.Group();
  wrap.add(obj);
  obj.position.sub(center);
  return wrap;
}

function makeScene(host, elevationDeg) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(CREAM);
  const camera = new THREE.PerspectiveCamera(32, 1, 0.05, 50);
  const elev = (elevationDeg * Math.PI) / 180;
  camera.position.set(0, Math.sin(elev) * CAM_DIST, Math.cos(elev) * CAM_DIST);
  camera.lookAt(0, 0, 0);
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  host.appendChild(renderer.domElement);
  scene.add(new THREE.AmbientLight(0xffffff, 0.55));
  const key = new THREE.DirectionalLight(0xffffff, 0.85);
  key.position.set(2.2, 3.4, 2.8);
  scene.add(key);
  const fill = new THREE.DirectionalLight(0xffffff, 0.28);
  fill.position.set(-2.4, 1.2, -1.6);
  scene.add(fill);
  const pivot = new THREE.Group();
  scene.add(pivot);
  return { scene, camera, renderer, pivot, host };
}

function resize(view) {
  const w = view.host.clientWidth || 1;
  const h = view.host.clientHeight || 1;
  view.camera.aspect = w / h;
  view.camera.updateProjectionMatrix();
  view.renderer.setSize(w, h, false);
}

const loader = new OBJLoader();

function loadObj(url) {
  return new Promise((resolve, reject) => {
    loader.load(url, resolve, undefined, reject);
  });
}

export class DualViewer {
  constructor(leftHost, rightHost, opts) {
    this.opts = opts;
    this.left = makeScene(leftHost, opts.elevationDeg);
    this.right = makeScene(rightHost, opts.elevationDeg);
    this.mode = opts.mode || "auto";
    this.orbitSeconds = opts.orbitSeconds || 12;
    this.yawAccum = 0;
    this.firstOrbitDone = false;
    this.running = false;
    this.controlsL = null;
    this.controlsR = null;
    this._syncing = false;
    this._leftWrap = null;
    this._rightWrap = null;
    this._unscaledRadius = 1;
    // --- требования 1, 2, 5 ---
    this.onOrbitComplete = opts.onOrbitComplete || null;
    this.onViewCoverageReached = opts.onViewCoverageReached || null;
    this.trajectory = [];
    this._lastLoggedYaw = null;
    this._startTime = 0;
    this.visitedSectors = new Set();
    this.viewCoverageReached = false;
    this.NUM_SECTORS = 6;   // 6 равных секторов по 60° каждый
    this.REQUIRED_SECTORS = 3; // 50% = 3 из 6 ракурсов
    this._onResize = () => {
      resize(this.left);
      resize(this.right);
      this._applyScale();
    };
    window.addEventListener("resize", this._onResize);
    this._onResize();
    if (this.mode === "interactive") {
      this.controlsL = this._orbit(this.left);
      this.controlsR = this._orbit(this.right);
      this.controlsL.addEventListener("change", () => this._linkFrom(this.controlsL, this.controlsR));
      this.controlsR.addEventListener("change", () => this._linkFrom(this.controlsR, this.controlsL));
    }
  }

  _orbit(view) {
    const controls = new OrbitControls(view.camera, view.renderer.domElement);
    controls.enablePan = false;
    controls.minDistance = 1.4;
    controls.maxDistance = 8;
    controls.target.set(0, 0, 0);
    return controls;
  }

  _linkFrom(src, dst) {
    if (this._syncing) return;
    this._syncing = true;
    dst.object.position.copy(src.object.position);
    dst.object.quaternion.copy(src.object.quaternion);
    dst.target.copy(src.target);
    dst.update();
    this._syncing = false;
  }

  _applyScale() {
    if (!this._leftWrap || !this._rightWrap) return;
    const aspect = Math.min(this.left.camera.aspect, this.right.camera.aspect) || 1;
    const vFov = (this.left.camera.fov * Math.PI) / 180;
    const halfH = Math.tan(vFov / 2);
    const halfW = halfH * aspect;
    const targetR = (CAM_DIST * Math.min(halfH, halfW)) / FRAME_MARGIN;
    const scale = targetR / this._unscaledRadius;
    this._leftWrap.scale.setScalar(scale);
    this._rightWrap.scale.setScalar(scale);
  }

  async showPair(refUrl, distUrl, onStatus) {
    onStatus?.("загрузка…");
    this.left.pivot.clear();
    this.right.pivot.clear();
    this._leftWrap = null;
    this._rightWrap = null;
    this.yawAccum = 0;
    this.firstOrbitDone = false;
    this.left.pivot.rotation.y = 0;
    this.right.pivot.rotation.y = 0;
    this.controlsL?.reset();
    this.controlsR?.reset();
    this.trajectory = [];
    this._lastLoggedYaw = null;
    this._startTime = 0;
    this.visitedSectors = new Set();
    this.viewCoverageReached = false;
    resize(this.left);
    resize(this.right);
    try {
      const [refObj, distObj] = await Promise.all([loadObj(refUrl), loadObj(distUrl)]);
      applyClay(refObj);
      applyClay(distObj);
      refObj.updateMatrixWorld(true);
      distObj.updateMatrixWorld(true);
      const box = new THREE.Box3().setFromObject(refObj);
      box.expandByObject(distObj);
      const center = box.getCenter(new THREE.Vector3());
      const size = box.getSize(new THREE.Vector3());
      this._unscaledRadius = Math.max(size.length() * 0.5, 1e-6);
      this._leftWrap = wrapCentered(refObj, center.clone());
      this._rightWrap = wrapCentered(distObj, center);
      this._applyScale();
      this.left.pivot.add(this._leftWrap);
      this.right.pivot.add(this._rightWrap);
      onStatus?.("");
    } catch (err) {
      onStatus?.("не удалось загрузить меш");
      throw err;
    }
  }

  start() {
    this.running = true;
    this._last = performance.now();
    this._startTime = performance.now();
    const tick = (now) => {
      if (!this.running) return;
      const dt = Math.min(0.05, (now - this._last) / 1000);
      this._last = now;
      if (this.mode === "auto") {
        const omega = (Math.PI * 2) / this.orbitSeconds;
        const step = omega * dt;
        this.left.pivot.rotation.y += step;
        this.right.pivot.rotation.y += step;
        this.yawAccum += step;
        if (!this.firstOrbitDone && this.yawAccum >= Math.PI * 2) {
          this.firstOrbitDone = true;
          if (this.onOrbitComplete) this.onOrbitComplete();
        }
      } else {
        this.controlsL?.update();
        this.controlsR?.update();
        // --- требование 2: логирование траектории с шагом 1° ---
        const yawRad = this.left.pivot.rotation.y;
        const yawDeg = ((THREE.MathUtils.radToDeg(yawRad) % 360) + 360) % 360;
        if (this._lastLoggedYaw === null || Math.abs(yawDeg - this._lastLoggedYaw) >= 1) {
          const pitchDeg = THREE.MathUtils.radToDeg(this.controlsL?.getPolarAngle() || 0);
          this.trajectory.push({
            yaw_deg: Math.round(yawDeg * 10) / 10,
            pitch_deg: Math.round(pitchDeg * 10) / 10,
            t_ms: Math.round(performance.now() - this._startTime),
          });
          this._lastLoggedYaw = yawDeg;
          // --- требование 5: отслеживание покрытия секторов ---
          if (!this.viewCoverageReached) {
            const sector = Math.floor(((yawDeg + 360) % 360) / (360 / this.NUM_SECTORS));
            if (!this.visitedSectors.has(sector)) {
              this.visitedSectors.add(sector);
              if (this.visitedSectors.size >= this.REQUIRED_SECTORS) {
                this.viewCoverageReached = true;
                if (this.onViewCoverageReached) this.onViewCoverageReached();
              }
            }
          }
        }
      }
      this.left.renderer.render(this.left.scene, this.left.camera);
      this.right.renderer.render(this.right.scene, this.right.camera);
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }

  dispose() {
    this.running = false;
    window.removeEventListener("resize", this._onResize);
    this.controlsL?.dispose();
    this.controlsR?.dispose();
    this.left.renderer.dispose();
    this.right.renderer.dispose();
    this.left.renderer.domElement.remove();
    this.right.renderer.domElement.remove();
  }

  getTrajectory() {
    return this.trajectory;
  }

  getVisitedSectors() {
    return Array.from(this.visitedSectors).sort((a, b) => a - b);
  }

  getViewCoverageInfo() {
    return {
      visited_sectors: this.getVisitedSectors(),
      num_visited: this.visitedSectors.size,
      total_sectors: this.NUM_SECTORS,
      percentage: (this.visitedSectors.size / this.NUM_SECTORS) * 100,
      reached: this.viewCoverageReached,
    };
  }
}

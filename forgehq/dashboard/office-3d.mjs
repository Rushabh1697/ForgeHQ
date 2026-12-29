import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";

const clipsForStatus = {
  working: "type",
  reviewing: "read",
  checkpointed: "rest",
  "off-duty": "rest",
};

export async function createOffice(container) {
  const loader = new GLTFLoader();
  const [floor, desk, employee] = await Promise.all(
    ["floor", "desk", "employee"].map((model) => loader.loadAsync("/office-model/" + model)),
  );
  const stage = new THREE.Scene();
  stage.background = new THREE.Color(0xe9eff5);
  stage.add(new THREE.HemisphereLight(0xffffff, 0x637c95, 2.2));
  const sun = new THREE.DirectionalLight(0xfff5e8, 2.2);
  sun.position.set(-3, 5, 4);
  stage.add(sun);
  for (let x = -1; x <= 1; x += 1) {
    for (let z = -1; z <= 1; z += 1) {
      const tile = floor.scene.clone();
      tile.position.set(x, 0, z);
      stage.add(tile);
    }
  }
  desk.scene.position.set(0, 0, -0.55);
  employee.scene.position.set(0, 0, 0.35);
  stage.add(desk.scene, employee.scene);

  const camera = new THREE.OrthographicCamera();
  camera.position.set(-4, 3.8, 4.5);
  camera.lookAt(0, 0.35, 0);
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  const canvas = renderer.domElement;
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", "Simulated voxel employee at a desk");
  container.replaceChildren(canvas);

  const clips = new Map(employee.animations.map((clip) => [clip.name, clip]));
  const mixer = new THREE.AnimationMixer(employee.scene);
  const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
  let currentClip;
  let previousTime;

  function draw(time) {
    const delta = previousTime === undefined ? 0 : Math.min((time - previousTime) / 1000, 0.1);
    previousTime = time;
    if (!reducedMotion.matches) mixer.update(delta);
    renderer.render(stage, camera);
  }

  function resize() {
    const { clientWidth: width, clientHeight: height } = container;
    if (!width || !height) return;
    const aspect = width / height;
    const vertical = Math.max(1.65, 2.35 / aspect);
    camera.left = -vertical * aspect;
    camera.right = vertical * aspect;
    camera.top = vertical;
    camera.bottom = -vertical;
    camera.updateProjectionMatrix();
    renderer.setSize(width, height, false);
  }

  const observer = new ResizeObserver(resize);
  observer.observe(container);

  return {
    update(status) {
      const name = clipsForStatus[status] ?? "idle";
      if (name === currentClip) return;
      const clip = clips.get(name);
      if (!clip) throw new Error("The employee GLB is missing the " + name + " clip.");
      currentClip = name;
      mixer.stopAllAction();
      mixer.clipAction(clip).reset().play();
      mixer.update(reducedMotion.matches ? Math.min(clip.duration / 2, 0.25) : 0);
      canvas.dataset.clip = clip.name;
    },
    setVisible(visible) {
      previousTime = undefined;
      if (visible) resize();
      renderer.setAnimationLoop(visible ? draw : null);
    },
  };
}

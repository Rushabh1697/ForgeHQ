import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { createNavigation, destination } from "./navigation.mjs";
import { createTraffic } from "./traffic.mjs";

function motion(worker) {
  if (worker.status === "reviewing") return "read";
  if (["checkpointed", "off-duty"].includes(worker.status)) return "rest";
  if (worker.status !== "working") return "idle";
  if (["plan", "manage"].includes(worker.capability)) return "think";
  if (["research", "review"].includes(worker.capability)) return "read";
  return "type";
}

export async function createOffice(container) {
  const loader = new GLTFLoader();
  const response = await fetch("/office-layout");
  if (!response.ok) throw new Error("Office layout unavailable");
  const { layout: room, models } = await response.json();
  const navigation = createNavigation(room);
  const [columns, rows] = room.grid_size_m;
  const library = new Map();
  const names = models.filter((id) => !["floor", "desk", "employee"].includes(id));
  await Promise.all(names.map(async (id) => {
    library.set(id, await loader.loadAsync("/office-model/" + id));
  }));
  const stage = new THREE.Scene();
  stage.background = new THREE.Color(0xe9eff5);
  stage.add(new THREE.HemisphereLight(0xffffff, 0x637c95, 2.2));
  const sun = new THREE.DirectionalLight(0xfff5e8, 2.2);
  sun.position.set(3, 5, -4);
  stage.add(sun);
  // Batch repeated tiles and furniture by model to keep the overview inexpensive.
  const placements = new Map();
  function place(id, position, degrees) {
    const transform = new THREE.Matrix4().makeRotationY(THREE.MathUtils.degToRad(degrees));
    transform.setPosition(...position);
    if (!placements.has(id)) placements.set(id, []);
    placements.get(id).push(transform);
  }
  for (let x = 0; x < columns; x += 1) {
    for (let z = 0; z < rows; z += 1) {
      const zone = room.zones.find(({ rect: [left, top, width, height] }) =>
        x >= left && x < left + width && z >= top && z < top + height);
      const floor = "floor_" + (zone?.floor ?? "wood");
      place(floor, [x + 0.5, -0.06, z + 0.5], 0);
    }
  }
  const stations = [];
  for (const item of room.objects) {
    if (item.asset_id.startsWith("char_")) {
      stations.push(item);
      continue;
    }
    place(item.asset_id, item.pos, item.rot_y_deg);
  }
  for (const [id, transforms] of placements) {
    const model = library.get(id).scene;
    model.updateMatrixWorld(true);
    model.traverse((node) => {
      if (!node.isMesh) return;
      const instances = new THREE.InstancedMesh(node.geometry, node.material, transforms.length);
      transforms.forEach((matrix, index) => instances.setMatrixAt(index, matrix.clone().multiply(node.matrixWorld)));
      stage.add(instances);
    });
  }
  const corridors = new THREE.Group();
  const tileGeometry = new THREE.PlaneGeometry(0.9, 0.9);
  const tileMaterial = new THREE.MeshBasicMaterial({ color: 0x25e3bd, transparent: true, opacity: 0.62 });
  for (const [x, z] of room.walkable_tiles) {
    const tile = new THREE.Mesh(tileGeometry, tileMaterial);
    tile.rotation.x = -Math.PI / 2;
    tile.position.set(x + 0.5, 0.015, z + 0.5);
    corridors.add(tile);
  }
  const entry = new THREE.Mesh(new THREE.PlaneGeometry(0.94, 0.28),
    new THREE.MeshBasicMaterial({ color: 0x286df7 }));
  entry.rotation.x = -Math.PI / 2;
  entry.position.fromArray(room.waypoints.entry);
  entry.position.y = 0.02;
  stage.add(entry);
  stage.add(corridors);

  const camera = new THREE.OrthographicCamera();
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  const canvas = renderer.domElement;
  canvas.setAttribute("role", "img");
  canvas.setAttribute("aria-label", "Simulated office with independently animated employees");
  container.replaceChildren(canvas);

  const actors = new Map();
  const traffic = createTraffic();
  let focus;
  const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
  let previousTime;
  let project;
  let paused = false;
  const knownWorkers = new Set();

  function play(actor, name) {
    if (actor.clip === name) return;
    const clip = THREE.AnimationClip.findByName(actor.animations, name);
    actor.mixer.stopAllAction();
    actor.mixer.clipAction(clip).reset().play();
    actor.mixer.update(reducedMotion.matches ? 0.25 : 0);
    actor.clip = name;
  }

  function settle(actor) {
    traffic.release(actor);
    const [x, z] = actor.goal;
    const atDesk = x === actor.station.pos[0] && z === actor.station.pos[2];
    actor.model.position.set(x, atDesk ? 0.42 : 0, z);
    actor.model.rotation.y = 0;
    actor.model.visible = actor.goal !== navigation.entry;
    actor.steps = [];
    play(actor, actor.activity);
    if (actor.pending) {
      const worker = actor.pending;
      actor.pending = null;
      redirect(actor, worker, false);
    }
  }

  function redirect(actor, worker, immediate) {
    if (actor.steps.length && !immediate && !reducedMotion.matches) {
      actor.pending = worker;
      return;
    }
    actor.activity = motion(worker);
    const goal = destination(worker, actor.station, navigation.entry);
    const changed = actor.goal?.join() !== goal.join();
    actor.goal = goal;
    if (immediate || reducedMotion.matches) {
      settle(actor);
      return;
    }
    if (changed) {
      // Finish the current segment before changing direction on a newer event.
      const next = actor.steps[0];
      const position = actor.model.position;
      const start = next ?? [position.x, position.z];
      actor.steps = [...(next ? [next] : []), ...navigation.route(start, goal)];
    }
    if (!actor.steps.length) settle(actor);
    else {
      actor.model.visible = actor.model.position.z !== navigation.entry[1];
      play(actor, "walk");
    }
  }

  function advance(actor, delta) {
    if (reducedMotion.matches) {
      if (actor.steps.length) settle(actor);
      return;
    }
    if (paused) return;
    actor.mixer.update(delta);
    if (!actor.steps.length) return;
    const occupied = [...actors.values()].filter(other => other !== actor && other.model.visible)
      .map(other => [other.model.position.x, other.model.position.z]);
    if (!traffic.acquire(actor, [[actor.model.position.x, actor.model.position.z], ...actor.steps], occupied)) {
      play(actor, "idle");
      return;
    }
    actor.model.visible = true;
    play(actor, "walk");
    const [x, z] = actor.steps[0];
    const position = actor.model.position;
    const dx = x - position.x;
    const dz = z - position.z;
    const distance = Math.hypot(dx, dz);
    const step = delta * 1.9;
    actor.model.rotation.y = Math.atan2(-dx, -dz);
    position.y = Math.max(0, position.y - delta * 2);
    if (distance <= step) {
      position.set(x, 0, z);
      actor.steps.shift();
      if (!actor.steps.length) settle(actor);
    } else {
      position.x += dx * step / distance;
      position.z += dz * step / distance;
    }
  }

  function draw(time) {
    if (previousTime !== undefined && time - previousTime < 1000 / 30) return;
    const delta = previousTime === undefined ? 0 : Math.min((time - previousTime) / 1000, 0.1);
    previousTime = time;
    for (const actor of actors.values()) advance(actor, delta);
    if (focus) camera.position.set(focus.model.position.x + 18, 16.68, focus.model.position.z - 18);
    const clip = focus?.clip ?? "overview";
    const motions = [...actors.values()].map((actor) => actor.clip).join(",");
    if (canvas.dataset.clip !== clip) canvas.dataset.clip = clip;
    if (canvas.dataset.motions !== motions) canvas.dataset.motions = motions;
    renderer.render(stage, camera);
  }

  function resize() {
    const { clientWidth: width, clientHeight: height } = container;
    if (!width || !height) return;
    const aspect = width / height;
    const target = focus?.model.position ?? new THREE.Vector3(columns / 2, 0, rows / 2);
    const center = target.clone();
    center.y = focus ? 0.68 : 0.95;
    camera.position.copy(center).add(new THREE.Vector3(18, 16, -18));
    camera.lookAt(center);
    const vertical = focus ? Math.max(1.65, 2.35 / aspect)
      : Math.max(6.25, (columns + rows) * 0.38 / aspect);
    camera.left = -vertical * aspect;
    camera.right = vertical * aspect;
    camera.top = vertical;
    camera.bottom = -vertical;
    camera.updateProjectionMatrix();
    const size = renderer.getSize(new THREE.Vector2());
    if (size.x !== width || size.y !== height) renderer.setSize(width, height, false);
  }

  const observer = new ResizeObserver(resize);
  observer.observe(container);

  return {
    full: true,
    update(workers, selected, showPaths, state) {
      const initial = project !== state.id;
      if (initial) knownWorkers.clear();
      project = state.id;
      paused = Boolean(state.paused);
      corridors.visible = showPaths;
      const seated = workers.slice(0, stations.length);
      if (selected && !seated.includes(selected)) seated[seated.length - 1] = selected;
      const free = new Set(stations);
      for (const [id, actor] of actors) {
        if (seated.some((worker) => worker.id === id)) {
          free.delete(actor.station);
        } else {
          actor.mixer.stopAllAction();
          stage.remove(actor.model);
          actors.delete(id);
          traffic.release(actor);
        }
      }
      for (const worker of seated) {
        let actor = actors.get(worker.id);
        if (!actor) {
          const key = "char_" + worker.provider.toLowerCase();
          const station = [...free].find((seat) => seat.asset_id === key) ?? free.values().next().value;
          free.delete(station);
          const asset = library.get(key) ?? library.get("char_generic") ?? library.get("employee");
          const model = asset.scene.clone();
          model.scale.setScalar(0.8);
          model.position.fromArray(station.pos);
          model.position.y += 0.42;
          stage.add(model);
          actor = { station, model, steps: [], mixer: new THREE.AnimationMixer(model), animations: asset.animations };
          actors.set(worker.id, actor);
        }
        const hired = !initial && !knownWorkers.has(worker.id);
        if (hired) actor.model.position.set(navigation.entry[0], 0, navigation.entry[1]);
        redirect(actor, worker, !actor.goal && !hired);
      }
      for (const worker of workers) knownWorkers.add(worker.id);
      focus = actors.get(selected?.id);
      resize();
      return seated.filter((worker) => worker.status !== "off-duty").length;
    },
    setVisible(visible) {
      previousTime = undefined;
      if (visible) resize();
      renderer.setAnimationLoop(visible ? draw : null);
    },
  };
}

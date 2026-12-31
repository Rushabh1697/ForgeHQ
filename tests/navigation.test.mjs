import assert from "node:assert/strict";
import { readFile, readdir } from "node:fs/promises";
import test from "node:test";
import { Box3, MathUtils } from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { createNavigation, destination } from "../forgehq/dashboard/navigation.mjs";

const room = JSON.parse(await readFile(new URL("../forgehq/office-layout.json", import.meta.url)));
const navigation = createNavigation(room);
const stations = room.objects.filter((item) => item.approach);

test("entrance connects to every corridor, workstation and review point", () => {
  assert.equal(stations.length, 7);
  assert.deepEqual(room.waypoints.entry, room.waypoints.exit);
  for (const [x, z] of room.walkable_tiles) {
    assert.deepEqual(navigation.route(navigation.entry, [x + 0.5, z + 0.5]).at(-1), [x + 0.5, z + 0.5]);
  }
  for (const station of stations) {
    const target = (status) => destination({ status }, station, navigation.entry);
    const desk = target("working");
    assert.deepEqual(navigation.route(navigation.entry, desk).at(-1), desk);
    assert.deepEqual(navigation.route(desk, target("reviewing")).at(-1), station.review);
    assert.deepEqual(navigation.route(station.review, target("available")).at(-1), desk);
    assert.deepEqual(navigation.route(desk, target("off-duty")).at(-1), navigation.entry);
  }
});

test("walking lanes clear the actual GLB furniture and wall bounds", async () => {
  const models = new Map();
  const loader = new GLTFLoader();
  for (const folder of ["equipment", "furniture", "decorations", "building"]) {
    const directory = new URL("../assets/" + folder + "/", import.meta.url);
    for (const file of await readdir(directory)) {
      if (!file.endsWith(".glb")) continue;
      const bytes = await readFile(new URL(file, directory));
      const gltf = await loader.parseAsync(Uint8Array.from(bytes).buffer, "");
      models.set(file.slice(0, -4), gltf.scene);
    }
  }
  const obstacles = room.objects.filter((item) => !item.approach && item.pos[1] === 0).map((item) => {
    const mesh = models.get(item.asset_id).clone();
    mesh.position.fromArray(item.pos);
    mesh.rotation.y = MathUtils.degToRad(item.rot_y_deg);
    return { item, bounds: new Box3().setFromObject(mesh).expandByScalar(0.3) };
  });
  for (const station of stations) {
    const desk = [station.pos[0], station.pos[2]];
    for (const start of [navigation.entry, station.review]) {
      let [x, z] = start;
      for (const [nextX, nextZ] of navigation.route(start, desk)) {
        assert.ok(x === nextX || z === nextZ);
        for (const { item, bounds } of obstacles) {
          // Workers sit in their assigned chair at the end of the approach.
          if (item.asset_id.startsWith("chair_") &&
              Math.hypot(item.pos[0] - desk[0], item.pos[2] - desk[1]) < 0.1) continue;
          assert.ok(Math.max(x, nextX) < bounds.min.x || Math.min(x, nextX) > bounds.max.x ||
            Math.max(z, nextZ) < bounds.min.z || Math.min(z, nextZ) > bounds.max.z,
            `${station.asset_id} meets ${item.asset_id} at ${item.pos} on ${x},${z} to ${nextX},${nextZ}`);
        }
        [x, z] = [nextX, nextZ];
      }
    }
  }
});

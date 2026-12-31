import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createTraffic } from '../forgehq/dashboard/traffic.mjs';
import { createNavigation } from '../forgehq/dashboard/navigation.mjs';

test('crossing and opposing trips yield, disjoint trips run together, release permits progress', () => {
  const traffic = createTraffic();
  assert.ok(traffic.acquire('a', [[0, 0], [4, 0]]));
  assert.equal(traffic.acquire('b', [[4, 0], [0, 0]]), false);
  assert.equal(traffic.acquire('c', [[2, -2], [2, 2]]), false);
  assert.ok(traffic.acquire('d', [[0, 2], [4, 2]]));
  traffic.release('a');
  assert.ok(traffic.acquire('b', [[4, 0], [0, 0]]));
});

test('seven simultaneous office review trips complete with separation every frame', () => {
  const room = JSON.parse(readFileSync(new URL('../forgehq/office-layout.json', import.meta.url)));
  const nav = createNavigation(room), traffic = createTraffic();
  const actors = room.objects.filter(s => s.approach).map(s => {
    const position = [s.pos[0], s.pos[2]];
    return { position, steps: nav.route(position, s.review) };
  });
  let concurrent = false;
  for (let frame = 0; frame < 10000 && actors.some(a => a.steps.length); frame++) {
    let moving = 0;
    for (const a of actors) {
      if (!a.steps.length || !traffic.acquire(a, [a.position, ...a.steps], actors.filter(b => b !== a).map(b => b.position))) continue;
      moving++;
      const target = a.steps[0], distance = Math.hypot(...target.map((v, i) => v - a.position[i]));
      if (distance <= 0.05) {
        a.position = a.steps.shift();
        if (!a.steps.length) traffic.release(a);
      } else a.position = a.position.map((v, i) => v + (target[i] - v) * 0.05 / distance);
    }
    concurrent ||= moving > 1;
    for (let i = 0; i < actors.length; i++) for (let j = i + 1; j < actors.length; j++) {
      assert.ok(Math.hypot(...actors[i].position.map((v, k) => v - actors[j].position[k])) >= 0.6);
    }
  }
  assert.ok(concurrent);
  assert.ok(actors.every(a => !a.steps.length));
});

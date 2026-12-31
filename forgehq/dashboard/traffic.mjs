// Reserve complete paths before entering narrow aisles. Disjoint trips run together.
function samples(points) {
  const result = [points[0]];
  for (let i = 1; i < points.length; i++) {
    const a = points[i - 1], b = points[i];
    const count = Math.max(1, Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / 0.1));
    for (let j = 1; j <= count; j++) result.push(a.map((v, k) => v + (b[k] - v) * j / count));
  }
  return result;
}
export function createTraffic() {
  const reservations = new Map();
  return {
    release(actor) { reservations.delete(actor); },
    acquire(actor, points, occupied = []) {
      if (reservations.has(actor)) return true;
      const path = samples(points);
      const blocked = [...reservations.values(), ...occupied.map(p => [p])];
      if (blocked.some(other => path.some(a => other.some(b => Math.hypot(a[0] - b[0], a[1] - b[1]) < 0.8)))) return false;
      reservations.set(actor, path);
      return true;
    },
  };
}

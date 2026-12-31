// Coordinates use the layout's X/Z plane in metres. The graph includes the
// final approach to each chair so returning workers retrace the same aisle.
export function createNavigation(room) {
  const graph = new Map();
  const key = (point) => point.join(",");
  function connect(a, b) {
    for (const [from, to] of [[a, b], [b, a]]) {
      if (!graph.has(key(from))) graph.set(key(from), new Map());
      graph.get(key(from)).set(key(to), to);
    }
  }
  const tiles = new Set(room.walkable_tiles.map(key));
  for (const [x, z] of room.walkable_tiles) {
    for (const [nx, nz] of [[x + 1, z], [x, z + 1]]) {
      if (tiles.has(key([nx, nz]))) connect([x + 0.5, z + 0.5], [nx + 0.5, nz + 0.5]);
    }
  }
  const [x, , z] = room.waypoints.entry;
  const entry = [x, z];
  connect(entry, [Math.floor(x) + 0.5, Math.floor(z) + 0.5]);
  for (const station of room.objects.filter((item) => item.approach)) {
    const points = [...station.approach, [station.pos[0], station.pos[2]]];
    for (let index = 1; index < points.length; index++) connect(points[index - 1], points[index]);
    connect([station.review[0], 4.5], station.review);
  }

  function route(start, destination) {
    const queue = [start];
    const previous = new Map([[key(start), null]]);
    for (const point of queue) {
      if (key(point) === key(destination)) {
        const steps = [];
        for (let current = point; previous.get(key(current)); current = previous.get(key(current))) {
          steps.push(current);
        }
        return steps.reverse();
      }
      for (const next of graph.get(key(point)).values()) {
        if (previous.has(key(next))) continue;
        previous.set(key(next), point);
        queue.push(next);
      }
    }
    throw new Error("Unreachable office destination");
  }
  return { entry, route };
}

export function destination(worker, station, entry) {
  if (worker.status === "reviewing") return station.review;
  if (worker.status === "off-duty") return entry;
  return [station.pos[0], station.pos[2]];
}

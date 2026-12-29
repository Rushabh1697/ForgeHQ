const byId = (id) => document.getElementById(id);
const view = {
  token: sessionStorage.getItem("forgehq-session") || "",
  project: "", generation: 0, etag: "", state: null, cursor: 0,
  socket: null, reconnect: null, refreshTimer: null, busy: false,
};

const notice = (text) => { byId("notice").textContent = text; };
const connection = (text) => { byId("connection").textContent = text; };
const projectPath = () => "/projects/" + view.project;
const formData = (form) => Object.fromEntries(new FormData(form));
const officeStations = [[59, 24], [71, 37], [44, 35], [58, 50], [30, 49], [44, 63]];

async function request(path, { method = "GET", data, scoped = false } = {}) {
  const headers = { Authorization: "Bearer " + view.token };
  if (method !== "GET") headers["Idempotency-Key"] = crypto.randomUUID();
  if (scoped) headers["If-Match"] = view.etag;
  if (data !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch(path, { method, headers, body: JSON.stringify(data) });
  const result = await response.json();
  if (!response.ok) {
    const detail = typeof result.detail === "string" ? result.detail : "Check the fields and try again.";
    throw Object.assign(new Error(detail), { status: response.status });
  }
  return { result, etag: response.headers.get("ETag") };
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function selectOptions(id, values) {
  const select = byId(id);
  const previous = select.value;
  select.replaceChildren(...values.map(([value, label]) => new Option(label, value)));
  if (values.some(([value]) => value === previous)) select.value = previous;
}

function employeeStatus(employee, tasks, quota) {
  const state = (status) => tasks.some((task) => task.assignee === employee.id && task.state === status);
  if (state("running")) return ["working", "Working"];
  if (state("reviewing")) return ["reviewing", "Awaiting review"];
  if (state("checkpointed")) return ["checkpointed", "Checkpointed"];
  if (quota?.remaining === 0) return ["off-duty", "Off duty"];
  if (quota?.remaining == null) return ["unknown", "Quota unknown"];
  return ["available", "Available"];
}

function taskButton(label, path, data) {
  const button = element("button", label, "secondary");
  button.type = "button";
  button.addEventListener("click", () => change(path, "POST", data));
  return button;
}

function render(state) {
  const { project, employees, tasks, quotas } = state;
  byId("project-title").textContent = project.name;
  byId("project-goal").textContent = project.goal;
  byId("pause").textContent = project.paused ? "Resume" : "Pause";
  byId("dispatch").disabled = Boolean(project.paused);
  const table = byId("workforce");
  const office = byId("office-workers");
  const scene = byId("scene-actors");
  table.replaceChildren();
  office.replaceChildren();
  scene.replaceChildren();
  for (const [x, y] of officeStations) {
    const desk = element("img", undefined, "scene-desk");
    desk.src = "/office-art/office";
    desk.alt = "";
    desk.style.setProperty("--x", x + "%");
    desk.style.setProperty("--y", y + "%");
    scene.append(desk);
  }
  for (const [index, employee] of employees.entries()) {
    const quota = quotas.find((record) => record.group_id === employee.group_id);
    const [stateKey, status] = employeeStatus(employee, tasks, quota);
    const row = element("tr");
    for (const value of [employee.name, employee.role, status, quota?.remaining ?? "Unknown"]) {
      row.append(element("td", value));
    }
    table.append(row);
    const worker = element("li", undefined, "worker");
    worker.dataset.state = stateKey;
    const portrait = element("img");
    portrait.src = "/office-art/" + employee.provider.toLowerCase();
    portrait.alt = "";
    const info = element("div", employee.name);
    info.append(element("small", status));
    worker.append(portrait, info);
    office.append(worker);
    const station = officeStations[index];
    if (station) {
      const actor = element("div", undefined, "scene-actor");
      actor.dataset.state = stateKey;
      actor.title = employee.name + " · " + status;
      actor.setAttribute("role", "img");
      actor.setAttribute("aria-label", actor.title);
      actor.style.setProperty("--x", station[0] + "%");
      actor.style.setProperty("--y", station[1] + "%");
      actor.append(portrait.cloneNode());
      scene.append(actor);
    }
  }
  selectOptions("quota-group", [...new Set(employees.map((employee) => employee.group_id))].map((group) => [group, group]));
  selectOptions("task-employee", employees.map((employee) => [employee.id, employee.name]));
  updateCapabilities();
  const list = byId("tasks");
  list.replaceChildren();
  if (tasks.length === 0) list.append(element("li", "No tasks queued."));
  for (const task of tasks) {
    const item = element("li");
    const taskPath = "/tasks/" + task.id;
    item.append(element("strong", task.title), element("span", " · " + task.state.replaceAll("_", " "), "muted"));
    if (task.result) item.append(element("span", task.result, "task-result"));
    if (task.state === "running") {
      item.append(taskButton("Report simulated result", taskPath + "/result", {
        attempt: task.attempt, result: "Mock result recorded by the local owner.",
      }));
    }
    if (task.state === "reviewing") item.append(taskButton("Accept result", taskPath + "/accept"));
    if (!["completed", "cancelled", "failed"].includes(task.state)) item.append(taskButton("Cancel task", taskPath + "/cancel"));
    list.append(item);
  }
}

function updateCapabilities() {
  const employee = view.state?.employees.find((item) => item.id === byId("task-employee").value);
  selectOptions("task-capability", (employee ? JSON.parse(employee.capabilities) : []).map((name) => [name, name]));
}

async function refresh(generation = view.generation) {
  const { result, etag } = await request(projectPath() + "/state");
  if (generation !== view.generation || result.cursor < (view.state?.cursor ?? 0)) return null;
  view.etag = etag;
  view.state = result;
  render(result);
  return result;
}

function closeProject() {
  view.generation += 1;
  clearTimeout(view.reconnect);
  clearTimeout(view.refreshTimer);
  view.refreshTimer = null;
  view.socket?.close();
  view.socket = null;
  view.etag = "";
  view.state = null;
  view.cursor = 0;
}

function connectStream(generation) {
  if (generation !== view.generation || !view.project) return;
  const address = new URL("/events", location.href);
  address.protocol = location.protocol === "https:" ? "wss:" : "ws:";
  address.searchParams.set("project_id", view.project);
  address.searchParams.set("after", view.cursor);
  const socket = new WebSocket(address, ["forgehq.v1", "bearer." + view.token]);
  view.socket = socket;
  socket.onopen = () => { if (view.socket === socket) connection("Live events"); };
  socket.onmessage = async ({ data }) => {
    if (view.socket !== socket) return;
    const event = JSON.parse(data);
    if (event.type === "stream.resync_required") {
      try {
        const state = await refresh(generation);
        if (state) view.cursor = state.cursor;
      } catch (error) { notice(error.message); }
      return;
    }
    if (event.sequence <= view.cursor) return;
    view.cursor = event.sequence;
    const activity = byId("activity");
    activity.prepend(element("li", event.type.replace(/[._]/g, " ")));
    if (activity.children.length > 20) activity.lastElementChild.remove();
    if (view.refreshTimer === null) {
      view.refreshTimer = setTimeout(() => {
        view.refreshTimer = null;
        refresh(generation).catch((error) => {
          if (generation === view.generation) notice(error.message);
        });
      }, 40);
    }
  };
  socket.onclose = () => {
    if (view.socket !== socket) return;
    connection("Reconnecting");
    view.reconnect = setTimeout(() => connectStream(generation), 1000);
  };
}

async function openProject(project) {
  closeProject();
  view.project = project;
  const generation = view.generation;
  byId("activity").replaceChildren();
  byId("project-content").hidden = true;
  if (!project) {
    byId("project-title").textContent = "Dashboard";
    byId("project-goal").textContent = "Create a project to recruit employees and queue work.";
    connection("Connected");
    return;
  }
  const state = await refresh(generation);
  if (!state) return;
  byId("project-content").hidden = false;
  view.cursor = state.cursor;
  connectStream(generation);
}

async function loadProjects(selected = "") {
  const { result } = await request("/projects");
  selectOptions("project-picker", [["", "Select a project"], ...result.projects.map((project) => [project.id, project.name])]);
  byId("project-picker").value = selected || result.projects[0]?.id || "";
  await openProject(byId("project-picker").value);
}

async function connectSession(token) {
  if (!/^[A-Za-z0-9_-]{32,}$/.test(token)) throw new Error("Enter the URL-safe local session token.");
  view.token = token;
  await loadProjects();
  sessionStorage.setItem("forgehq-session", token);
  byId("session-form").hidden = true;
  byId("workspace-nav").hidden = false;
}

async function perform(action) {
  if (view.busy) return;
  view.busy = true;
  notice("");
  try { await action(); }
  catch (error) { notice(error.message); }
  finally { view.busy = false; }
}

function change(path, method, data, form) {
  return perform(async () => {
    const generation = view.generation;
    try {
      const { result } = await request(projectPath() + path, { method, data, scoped: true });
      if (generation !== view.generation) return;
      form?.reset();
      await refresh(generation);
      if (path === "/start" && !result.dispatch) notice("No task is currently eligible to run.");
    } catch (error) {
      if (generation === view.generation && error.status === 412) await refresh(generation);
      throw error;
    }
  });
}

byId("session-form").addEventListener("submit", (event) => {
  event.preventDefault();
  perform(() => connectSession(byId("token").value.trim()));
});
byId("disconnect").addEventListener("click", () => {
  sessionStorage.removeItem("forgehq-session");
  location.reload();
});
byId("project-picker").addEventListener("change", (event) => {
  openProject(event.target.value).catch((error) => notice(error.message));
});
byId("project-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  perform(async () => {
    const { result } = await request("/projects", { method: "POST", data: formData(form) });
    form.reset();
    await loadProjects(result.project_id);
  });
});
byId("employee-form").addEventListener("submit", (event) => {
  event.preventDefault();
  change("/employees", "POST", formData(event.currentTarget), event.currentTarget);
});
byId("quota-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const { group, remaining } = formData(event.currentTarget);
  change("/quotas/" + group, "PUT", { remaining: remaining === "" ? null : Number(remaining) }, event.currentTarget);
});
byId("task-employee").addEventListener("change", updateCapabilities);
byId("task-form").addEventListener("submit", (event) => {
  event.preventDefault();
  change("/tasks", "POST", formData(event.currentTarget), event.currentTarget);
});
byId("dispatch").addEventListener("click", () => change("/start", "POST"));
byId("pause").addEventListener("click", () => change("/pause", "PUT", { paused: !view.state.project.paused }));
byId("stop").addEventListener("click", () => change("/emergency-stop", "POST"));

if (view.token) perform(() => connectSession(view.token));

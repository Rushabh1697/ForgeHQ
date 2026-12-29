const byId = (id) => document.getElementById(id);
const view = {
  token: sessionStorage.getItem("forgehq-session") || "",
  project: "", generation: 0, etag: "", state: null, cursor: 0,
  socket: null, reconnect: null, refreshTimer: null, busy: false,
  office: null, officeVisible: false,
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

function renderPrerequisites(tasks) {
  const container = byId("task-prerequisites");
  const checked = new Set(Array.from(container.querySelectorAll(":checked"), (input) => input.value));
  container.replaceChildren();
  for (const task of tasks.filter(({ state }) => !["cancelled", "failed"].includes(state))) {
    const label = element("label");
    const checkbox = element("input");
    checkbox.type = "checkbox";
    checkbox.name = "dependencies";
    checkbox.value = task.id;
    checkbox.checked = checked.has(task.id);
    label.append(checkbox, element("span", task.title + " · " + task.state.replaceAll("_", " ")));
    container.append(label);
  }
  if (!container.children.length) container.append(element("p", "No eligible prerequisites.", "muted"));
}

function fallbackForm(task, taskPath, employees, fallbackIds) {
  if (!["queued", "checkpointed", "awaiting_approval"].includes(task.state)) return null;
  const eligible = employees.filter((employee) => employee.id !== task.preferred
    && !fallbackIds.includes(employee.id)
    && JSON.parse(employee.capabilities).includes(task.capability));
  if (!eligible.length) return null;
  const form = element("form", undefined, "fallback-form");
  const label = element("label", "Fallback for " + task.title);
  const select = element("select");
  select.name = "employee";
  select.required = true;
  select.append(new Option("Select an employee", ""), ...eligible.map((employee) => new Option(employee.name, employee.id)));
  label.append(select);
  form.append(label, element("button", "Approve fallback", "secondary"));
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    change(taskPath + "/fallback", "POST", formData(form));
  });
  return form;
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
  selectOptions("office-employee", employees.map((employee) => [employee.id, employee.name]));
  updateOffice();
  updateCapabilities();
  renderPrerequisites(tasks);
  const list = byId("tasks");
  const taskTitles = new Map(tasks.map((task) => [task.id, task.title]));
  const employeeNames = new Map(employees.map((employee) => [employee.id, employee.name]));
  const fallbackSelections = new Map(Array.from(list.querySelectorAll(".fallback-form"), (form) => [
    form.closest("li").dataset.taskId, form.elements.employee.value,
  ]));
  list.replaceChildren();
  if (tasks.length === 0) list.append(element("li", "No tasks queued."));
  for (const task of tasks) {
    const item = element("li");
    item.dataset.taskId = task.id;
    const taskPath = "/tasks/" + task.id;
    item.append(element("strong", task.title), element("span", " · " + task.state.replaceAll("_", " "), "muted"));
    const dependencies = JSON.parse(task.dependencies);
    const fallbacks = JSON.parse(task.fallbacks);
    if (dependencies.length) item.append(element("div", "Requires: " + dependencies.map((id) => taskTitles.get(id) ?? id).join(", "), "task-meta"));
    if (fallbacks.length) item.append(element("div", "Approved fallback: " + fallbacks.map((id) => employeeNames.get(id) ?? id).join(", "), "task-meta"));
    const approval = fallbackForm(task, taskPath, employees, fallbacks);
    if (approval) {
      const previous = fallbackSelections.get(task.id);
      if (Array.from(approval.elements.employee.options).some((option) => option.value === previous)) {
        approval.elements.employee.value = previous;
      }
      item.append(approval);
    }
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

function updateOffice() {
  if (!view.officeVisible || !view.state || !view.office) return;
  const employee = view.state.employees.find(({ id }) => id === byId("office-employee").value);
  if (!employee) return;
  const quota = view.state.quotas.find(({ group_id }) => group_id === employee.group_id);
  const [status, label] = employeeStatus(employee, view.state.tasks, quota);
  byId("office-status").textContent = employee.name + " · " + label;
  view.office.update(status);
}

function setOfficeVisible(visible) {
  view.officeVisible = visible;
  byId("office-3d").hidden = !visible;
  byId("office-2d").hidden = visible;
  byId("office-toggle").textContent = visible ? "Return to 2D office" : "Try 3D office";
  byId("office-toggle").setAttribute("aria-pressed", String(visible));
  updateOffice();
  view.office?.setVisible(visible);
}

async function toggleOffice() {
  if (view.officeVisible) {
    setOfficeVisible(false);
    return;
  }
  const button = byId("office-toggle");
  const generation = view.generation;
  button.disabled = true;
  notice("");
  try {
    if (!view.office) {
      const { createOffice } = await import("./office-3d.mjs");
      view.office = await createOffice(byId("office-canvas"));
    }
    if (generation === view.generation) setOfficeVisible(true);
  } catch {
    setOfficeVisible(false);
    notice("3D office unavailable. Check that Three.js is installed locally and WebGL 2 is available.");
  } finally {
    button.disabled = false;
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
  setOfficeVisible(false);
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
byId("office-employee").addEventListener("change", updateOffice);
byId("office-toggle").addEventListener("click", toggleOffice);
byId("task-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const { title, preferred, capability } = formData(form);
  const dependencies = new FormData(form).getAll("dependencies");
  change("/tasks", "POST", { title, preferred, capability, dependencies }, form);
});
byId("dispatch").addEventListener("click", () => change("/start", "POST"));
byId("pause").addEventListener("click", () => change("/pause", "PUT", { paused: !view.state.project.paused }));
byId("stop").addEventListener("click", () => change("/emergency-stop", "POST"));

const launchToken = new URLSearchParams(location.hash.slice(1)).get("session");
if (launchToken !== null) history.replaceState(history.state, "", location.pathname + location.search);
if (launchToken || view.token) perform(() => connectSession(launchToken || view.token));

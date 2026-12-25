import { useState } from "react";
import {
  LayoutDashboard,
  FolderKanban,
  ListTodo,
  Users,
  Files,
  BrainCircuit,
  MessageSquare,
  Layers,
  AlertTriangle,
  CheckCircle2,
  Clock3,
} from "lucide-react";

import Projects from "./pages/Projects";
import type { Project } from "./pages/Projects";

import "./index.css";

const navigation = [
  { name: "Dashboard", icon: LayoutDashboard },
  { name: "Projects", icon: FolderKanban },
  { name: "Tasks", icon: ListTodo },
  { name: "Employees", icon: Users },
  { name: "Documents", icon: Files },
  { name: "ML Insights", icon: BrainCircuit },
  { name: "AI Assistant", icon: MessageSquare },
];

const initialProjects: Project[] = [
  {
    id: "demo-1",
    name: "Enterprise ERP",
    description: "Enterprise resource planning system.",
    status: "active",
    start_date: "2026-12-01",
    deadline: "2027-02-28",
    progress: 30,
    risk: 75,
    total: 20,
    completed: 6,
    overdue: 5,
  },
  {
    id: "demo-2",
    name: "Web Platform",
    description: "Company web application.",
    status: "active",
    start_date: "2026-12-01",
    deadline: "2027-01-31",
    progress: 70,
    risk: 43,
    total: 10,
    completed: 7,
    overdue: 2,
  },
  {
    id: "demo-3",
    name: "AI Assistant",
    description: "Document-based AI assistant.",
    status: "active",
    start_date: "2026-12-01",
    deadline: "2027-01-31",
    progress: 80,
    risk: 21,
    total: 10,
    completed: 8,
    overdue: 0,
  },
];

function App() {
  const [projects, setProjects] = useState(initialProjects);
  const [page, setPage] = useState("Dashboard");

  const totalTasks = projects.reduce(
    (sum, project) => sum + project.total,
    0
  );

  const completed = projects.reduce(
    (sum, project) => sum + project.completed,
    0
  );

  const overdue = projects.reduce(
    (sum, project) => sum + project.overdue,
    0
  );

  const atRisk = projects.find(
    (project) =>
      project.status === "active" &&
      project.risk !== null &&
      project.risk >= 60
  );

  const metrics = [
    {
      label: "Active projects",
      value: projects.filter(
        (project) => project.status === "active"
      ).length,
      icon: FolderKanban,
      color: "blue",
    },
    {
      label: "Total tasks",
      value: totalTasks,
      icon: ListTodo,
      color: "purple",
    },
    {
      label: "Completed tasks",
      value: completed,
      icon: CheckCircle2,
      color: "green",
    },
    {
      label: "Overdue tasks",
      value: overdue,
      icon: Clock3,
      color: "red",
    },
  ];

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-icon">
            <Layers size={23} />
          </div>

          <div>
            <strong>Enterprise</strong>
            <small>Intelligence</small>
          </div>
        </div>

        <p className="nav-label">WORKSPACE</p>

        <nav>
          {navigation.map(({ name, icon: Icon }) => (
            <button
              key={name}
              className={`nav-item ${
                page === name ? "active" : ""
              }`}
              disabled={!["Dashboard", "Projects"].includes(name)}
              onClick={() => setPage(name)}
            >
              <Icon size={19} />
              {name}
            </button>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div className="avatar">L</div>

          <div>
            <strong>Liza</strong>
            <small>Demo workspace</small>
          </div>
        </div>
      </aside>

      <main className="main">
        <header className="topbar">
          <span>Workspace / {page}</span>

          <div className="header-right">
            <span className="demo-badge">Demo data</span>
            <div className="avatar">L</div>
          </div>
        </header>

        {page === "Projects" ? (
          <Projects
            projects={projects}
            onChange={setProjects}
          />
        ) : (
          <section className="content">
            <div className="welcome">
              <h1>Welcome, Liza</h1>
              <p>
                Monitor project performance and identify delay risks.
              </p>
            </div>

            <div className="metrics-grid">
              {metrics.map(
                ({ label, value, icon: Icon, color }) => (
                  <article className="metric-card" key={label}>
                    <div className={`metric-icon ${color}`}>
                      <Icon size={21} />
                    </div>

                    <p>{label}</p>
                    <h2>{value}</h2>
                  </article>
                )
              )}
            </div>

            <div className="dashboard-grid">
              <section className="panel">
                <div className="panel-heading">
                  <h2>Project progress</h2>
                  <FolderKanban size={20} />
                </div>

                {projects.map((project) => (
                  <div
                    className="project-row"
                    key={project.id}
                  >
                    <div className="row-heading">
                      <strong>{project.name}</strong>
                      <span>{project.progress}%</span>
                    </div>

                    <div className="progress-track">
                      <div
                        className="progress-fill blue"
                        style={{
                          width: `${project.progress}%`,
                        }}
                      />
                    </div>

                    <small>
                      {project.completed} of {project.total} tasks
                      completed
                    </small>
                  </div>
                ))}
              </section>

              <section className="panel">
                <div className="panel-heading">
                  <h2>Project delay risk</h2>
                  <BrainCircuit size={21} />
                </div>

                <p className="panel-description">
                  Illustrative prediction results
                </p>

                {projects.map((project) => {
                  const risk = project.risk;

                  if (risk === null) {
                    return (
                      <div
                        className="project-row"
                        key={project.id}
                      >
                        <div className="row-heading">
                          <strong>{project.name}</strong>
                          <span>Not assessed</span>
                        </div>
                      </div>
                    );
                  }

                  const level =
                    risk >= 60
                      ? "red"
                      : risk >= 30
                      ? "orange"
                      : "green";

                  return (
                    <div
                      className="project-row"
                      key={project.id}
                    >
                      <div className="row-heading">
                        <strong>{project.name}</strong>

                        <span className={`risk-text ${level}`}>
                          {risk}%
                        </span>
                      </div>

                      <div className="progress-track">
                        <div
                          className={`progress-fill ${level}`}
                          style={{ width: `${risk}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </section>
            </div>

            <section className="panel insight-panel">
              <div className="panel-heading">
                <h2>
                  <BrainCircuit size={22} />
                  Project Intelligence
                </h2>
              </div>

              {atRisk ? (
                <div className="risk-alert">
                  <AlertTriangle size={25} />

                  <div>
                    <strong>
                      {atRisk.name} requires attention
                    </strong>

                    <p>
                      Review overdue tasks and remaining project
                      scope. This recommendation uses illustrative
                      demo data.
                    </p>
                  </div>
                </div>
              ) : (
                <p className="panel-description">
                  No active projects have a high illustrative
                  risk score.
                </p>
              )}
            </section>
          </section>
        )}
      </main>
    </div>
  );
}

export default App;
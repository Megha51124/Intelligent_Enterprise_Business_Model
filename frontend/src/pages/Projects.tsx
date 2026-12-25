import { useState } from "react";
import type { FormEvent } from "react";
import { Plus, Pencil, X, FolderKanban } from "lucide-react";

export type ProjectStatus =
  | "planned"
  | "active"
  | "on_hold"
  | "completed"
  | "cancelled";

export interface Project {
  id: string;
  name: string;
  description: string;
  status: ProjectStatus;
  start_date: string;
  deadline: string;
  progress: number;
  risk: number | null;
  total: number;
  completed: number;
  overdue: number;
}

interface Props {
  projects: Project[];
  onChange: (projects: Project[]) => void;
}

export default function Projects({ projects, onChange }: Props) {
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Project | null>(null);
  const [filter, setFilter] = useState("all");

  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [status, setStatus] = useState<ProjectStatus>("planned");
  const [startDate, setStartDate] = useState("");
  const [deadline, setDeadline] = useState("");
  const [error, setError] = useState("");

  function openForm(project: Project | null = null) {
    setEditing(project);
    setName(project?.name ?? "");
    setDescription(project?.description ?? "");
    setStatus(project?.status ?? "planned");
    setStartDate(
      project?.start_date ?? new Date().toISOString().slice(0, 10)
    );
    setDeadline(project?.deadline ?? "");
    setError("");
    setFormOpen(true);
  }

  function saveProject(event: FormEvent) {
    event.preventDefault();

    if (name.trim().length < 2) {
      setError("Project name must contain at least two characters.");
      return;
    }

    if (deadline < startDate) {
      setError("Deadline cannot be before the start date.");
      return;
    }

    const duplicate = projects.some(
      (project) =>
        project.id !== editing?.id &&
        project.name.trim().toLowerCase() === name.trim().toLowerCase()
    );

    if (duplicate) {
      setError("Project name already exists.");
      return;
    }

    const fields = {
      name: name.trim(),
      description: description.trim(),
      status,
      start_date: startDate,
      deadline,
    };

    if (editing) {
      onChange(
        projects.map((project) =>
          project.id === editing.id
            ? { ...project, ...fields }
            : project
        )
      );
    } else {
      onChange([
        ...projects,
        {
          ...fields,
          id: crypto.randomUUID(),
          progress: 0,
          risk: null,
          total: 0,
          completed: 0,
          overdue: 0,
        },
      ]);
    }

    setFormOpen(false);
  }

  const visibleProjects = projects.filter(
    (project) => filter === "all" || project.status === filter
  );

  return (
    <section className="content">
      <div className="page-heading">
        <div>
          <h1>Projects</h1>
          <p>Manage project scope, deadlines and progress.</p>
        </div>

        <button
          className="primary-button"
          onClick={() => openForm()}
        >
          <Plus size={18} />
          New project
        </button>
      </div>

      <div className="panel">
        <div className="page-heading">
          <h2>All projects ({projects.length})</h2>

          <select
            value={filter}
            onChange={(event) => setFilter(event.target.value)}
          >
            <option value="all">All statuses</option>
            <option value="planned">Planned</option>
            <option value="active">Active</option>
            <option value="on_hold">On hold</option>
            <option value="completed">Completed</option>
            <option value="cancelled">Cancelled</option>
          </select>
        </div>

        <div className="table-wrapper">
          <table className="data-table">
            <thead>
              <tr>
                <th>Project</th>
                <th>Status</th>
                <th>Deadline</th>
                <th>Progress</th>
                <th>Delay risk</th>
                <th>Actions</th>
              </tr>
            </thead>

            <tbody>
              {visibleProjects.map((project) => (
                <tr key={project.id}>
                  <td>
                    <div className="project-name">
                      <FolderKanban size={19} />
                      {project.name}
                    </div>
                  </td>

                  <td>
                    <span className={`status-tag ${project.status}`}>
                      {project.status.replace("_", " ")}
                    </span>
                  </td>

                  <td>{project.deadline}</td>

                  <td>
                    {project.progress}%
                    <div className="progress-track">
                      <div
                        className="progress-fill blue"
                        style={{
                          width: `${project.progress}%`,
                        }}
                      />
                    </div>
                  </td>

                  <td>
                    {project.risk === null
                      ? "Not assessed"
                      : `${project.risk}%`}
                  </td>

                  <td>
                    <button
                      className="icon-button"
                      aria-label={`Edit ${project.name}`}
                      onClick={() => openForm(project)}
                    >
                      <Pencil size={17} />
                    </button>
                  </td>
                </tr>
              ))}

              {visibleProjects.length === 0 && (
                <tr>
                  <td colSpan={6}>No projects found.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>

      {formOpen && (
        <div className="modal-overlay">
          <div
            className="modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="project-modal-title"
          >
            <div className="page-heading">
              <h2 id="project-modal-title">
                {editing ? "Edit project" : "Create project"}
              </h2>

              <button
                className="icon-button"
                aria-label="Close"
                onClick={() => setFormOpen(false)}
              >
                <X size={21} />
              </button>
            </div>

            <form className="project-form" onSubmit={saveProject}>
              <label>
                Project name
                <input
                  required
                  maxLength={120}
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                />
              </label>

              <label>
                Description
                <textarea
                  rows={3}
                  maxLength={2000}
                  value={description}
                  onChange={(event) =>
                    setDescription(event.target.value)
                  }
                />
              </label>

              <label>
                Status
                <select
                  value={status}
                  onChange={(event) =>
                    setStatus(event.target.value as ProjectStatus)
                  }
                >
                  <option value="planned">Planned</option>
                  <option value="active">Active</option>
                  <option value="on_hold">On hold</option>
                  <option value="completed">Completed</option>
                  <option value="cancelled">Cancelled</option>
                </select>
              </label>

              <label>
                Start date
                <input
                  required
                  type="date"
                  value={startDate}
                  onChange={(event) =>
                    setStartDate(event.target.value)
                  }
                />
              </label>

              <label>
                Deadline
                <input
                  required
                  type="date"
                  min={startDate}
                  value={deadline}
                  onChange={(event) =>
                    setDeadline(event.target.value)
                  }
                />
              </label>

              {error && (
                <p className="form-error" role="alert">
                  {error}
                </p>
              )}

              <button className="primary-button" type="submit">
                {editing ? "Save changes" : "Create project"}
              </button>
            </form>
          </div>
        </div>
      )}
    </section>
  );
}
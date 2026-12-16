import { useState } from "react";
import { useAuth } from "../hooks/useAuth";

const sample = [
  { id: "EX-101", name: "Aarav Example", program: "Information Technology", status: "Pending" },
  { id: "EX-102", name: "Meera Example", program: "Computer Engineering", status: "Pending" },
  { id: "EX-103", name: "Ira Example", program: "Information Technology", status: "Approved" },
];

// This view deliberately imports no API client. State lives only in this page.
export default function FacultyDemo() {
  const { logout } = useAuth();
  const [rows, setRows] = useState(sample);
  function review(id, status) {
    setRows((previous) => previous.map((row) => row.id === id ? { ...row, status } : row));
  }

  return (
    <main className="bg-light min-vh-100 py-5">
      <div className="container" style={{ maxWidth: "52rem" }}>
        <header className="d-flex flex-wrap justify-content-between align-items-start gap-3 mb-4">
          <div>
            <div className="badge text-bg-primary mb-2">SAIOTAF · Faculty demo</div>
            <h1 className="h2">Student verification</h1>
            <p className="mb-0">These records are fictional. Try reviewing them below. Your changes stay in this tab.</p>
          </div>
          <button type="button" className="btn btn-outline-secondary" onClick={logout}>Sign out</button>
        </header>
        <section className="d-grid gap-3" aria-label="Sample students">
          {rows.map((row) => (
            <article className="card p-3" key={row.id}>
              <div className="d-flex flex-wrap gap-3 justify-content-between align-items-center">
                <div>
                  <h2 className="h5 mb-1">{row.name}</h2>
                  <p className="mb-1">{row.program} · {row.id}</p>
                  <p className="mb-0 fw-semibold" aria-live="polite">Status: {row.status}</p>
                </div>
                <div className="d-flex flex-wrap gap-2">
                  <button type="button" className="btn btn-outline-success" onClick={() => review(row.id, "Approved")} disabled={row.status === "Approved"}>Approve</button>
                  <button type="button" className="btn btn-outline-danger" onClick={() => review(row.id, "Rejected")} disabled={row.status === "Rejected"}>Reject</button>
                </div>
              </div>
            </article>
          ))}
        </section>
        <button type="button" className="btn btn-outline-primary mt-4" onClick={() => setRows(sample)}>Reset sample records</button>
      </div>
    </main>
  );
}

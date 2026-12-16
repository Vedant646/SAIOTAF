import { useState } from "react";

const openings = [
  { id: "web", name: "Frontend Internship", skills: "React · JavaScript · CSS", match: 91, reason: "Matches the React and JavaScript skills in the sample profile." },
  { id: "qa", name: "Software Testing Internship", skills: "JavaScript · Testing", match: 74, reason: "JavaScript matches. Automated testing is a skill to learn next." },
  { id: "data", name: "Data Reporting Internship", skills: "SQL · Spreadsheets", match: 53, reason: "The sample profile does not list SQL or spreadsheet reporting." },
];
const students = [
  { id: "S-101", name: "Aarav Example", course: "Information Technology", status: "Pending" },
  { id: "S-102", name: "Meera Example", course: "Computer Engineering", status: "Pending" },
];

export default function PublicDemo() {
  const [role, setRole] = useState("student");
  const [saved, setSaved] = useState([]);
  const [queue, setQueue] = useState(students);
  const toggleSave = (id) => setSaved((old) => old.includes(id) ? old.filter((x) => x !== id) : [...old, id]);
  const review = (id, status) => setQueue((old) => old.map((item) => item.id === id ? { ...item, status } : item));

  return (
    <main className="bg-light min-vh-100 py-4 py-md-5">
      <div className="container" style={{ maxWidth: "52rem" }}>
        <header className="rounded-4 border bg-white p-4 p-md-5 mb-4">
          <p className="mb-2 fw-semibold text-primary">SAIOTAF · INTERACTIVE DEMO</p>
          <h1 className="display-6 fw-bold mb-2">Try both sides of SAIOTAF</h1>
          <p className="mb-0 text-secondary">No sign-in. All records are fictional. Changes only last in this tab.</p>
        </header>
        <div className="d-flex flex-wrap gap-2 justify-content-between align-items-center mb-4">
          <div className="d-flex gap-2" role="group" aria-label="Choose a demo role">
            {["student", "faculty"].map((item) => (
              <button type="button" key={item} aria-pressed={role === item} className={role === item ? "btn btn-primary" : "btn btn-outline-primary"} onClick={() => setRole(item)}>
                {item === "student" ? "Student view" : "Faculty view"}
              </button>
            ))}
          </div>
          <button type="button" className="btn btn-outline-secondary" onClick={() => { setSaved([]); setQueue(students); }}>Reset demo</button>
        </div>
        {role === "student" ? (
          <section aria-labelledby="student-heading" className="d-grid gap-3">
            <div>
              <h2 id="student-heading" className="h4 mb-1">Internship matches</h2>
              <p className="mb-0 text-secondary">Sample profile: React, JavaScript and CSS. Scores are illustrative.</p>
              <p className="mb-0 fw-semibold" aria-live="polite">{saved.length} saved</p>
            </div>
            {openings.map((item) => (
              <article className="card rounded-4 p-3 p-sm-4" key={item.id}>
                <div className="d-flex justify-content-between flex-wrap align-items-start gap-3">
                  <div>
                    <h3 className="h5 mb-1">{item.name}</h3>
                    <p className="mb-1 text-secondary">{item.skills}</p>
                    <p className="mb-2">{item.reason}</p>
                    <span className="badge text-bg-light border">{item.match}% sample match</span>
                  </div>
                  <button type="button" className="btn btn-outline-primary" onClick={() => toggleSave(item.id)} aria-pressed={saved.includes(item.id)}>
                    {saved.includes(item.id) ? "Saved" : "Save internship"}
                  </button>
                </div>
              </article>
            ))}
          </section>
        ) : (
          <section aria-labelledby="faculty-heading" className="d-grid gap-3">
            <div>
              <h2 id="faculty-heading" className="h4 mb-1">Student verification</h2>
              <p className="mb-0 text-secondary">Try approving or rejecting a sample record.</p>
            </div>
            {queue.map((item) => (
              <article className="card rounded-4 p-3 p-sm-4" key={item.id}>
                <div className="d-flex flex-wrap justify-content-between align-items-center gap-3">
                  <div>
                    <h3 className="h5 mb-1">{item.name}</h3>
                    <p className="mb-1 text-secondary">{item.course} · {item.id}</p>
                    <p className="mb-0 fw-semibold" aria-live="polite">Status: {item.status}</p>
                  </div>
                  <div className="d-flex gap-2">
                    <button type="button" className="btn btn-outline-success" onClick={() => review(item.id, "Approved")} disabled={item.status === "Approved"}>Approve</button>
                    <button type="button" className="btn btn-outline-danger" onClick={() => review(item.id, "Rejected")} disabled={item.status === "Rejected"}>Reject</button>
                  </div>
                </div>
              </article>
            ))}
          </section>
        )}
        <footer className="mt-4"><a href="/">Back to the SAIOTAF project</a></footer>
      </div>
    </main>
  );
}

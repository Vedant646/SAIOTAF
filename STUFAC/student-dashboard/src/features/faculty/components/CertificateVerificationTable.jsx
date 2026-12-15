/**
 * SAIOTAF - Faculty & Moderator Module
 * CertificateVerificationTable  (FR-FAC-05)
 *
 * Database-backed Certificate Verification dashboard.
 */

import React, { useState, useEffect, useCallback } from "react";
import { certificateApi } from "../api/facultyApi";
import { downloadCertificateFile } from "../../../utils/certificateGenerator";

const STATUS_BADGE = {
  PENDING: "badge-pill-custom badge-pending",
  VERIFIED: "badge-pill-custom badge-verified",
  REJECTED: "badge-pill-custom badge-rejected",
};

export const resolveStudentName = (c) => {
  if (!c) return "Student";
  if (c.student_name && c.student_name.trim()) return c.student_name.trim();
  if (c.full_name && c.full_name.trim()) return c.full_name.trim();
  if (c.name && c.name.trim()) return c.name.trim();
  const id = String(c.student_id || c.roll_number || "").trim();
  return id ? `Student ${id}` : "Student";
};

const INITIAL_FORM = {
  student_id: "",
  student_name: "",
  cert_type: "CERTIFICATE OF INTERNSHIP",
  organization: "",
  course_title: "",
  department: "",
  duration: "",
  file_name: "",
  issue_date: new Date().toISOString().split("T")[0],
  status: "VERIFIED"
};

export default function CertificateVerificationTable() {
  const [certs, setCerts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState("");
  const [error, setError] = useState(null);
  const [actioningId, setActioningId] = useState(null);

  // Modal states
  const [showAddModal, setShowAddModal] = useState(false);
  const [viewingCert, setViewingCert] = useState(null);
  const [formData, setFormData] = useState(INITIAL_FORM);
  const [fileObject, setFileObject] = useState(null);
  const [submitting, setSubmitting] = useState(false);

  const fetchCerts = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await certificateApi.list({ verification_status: statusFilter || undefined });
      const apiData = res?.data?.results ?? res?.data ?? [];
      const mapped = Array.isArray(apiData)
        ? apiData.map((item) => ({
            ...item,
            id: item.id,
            student_id: item.student_id || item.roll_number || "",
            student_name: item.student_name || "",
            file: item.file || (item.file_url ? item.file_url.split("/").pop() : "Certificate.pdf"),
            file_url: item.file_url || "#",
            issue_date: item.issue_date || "",
            verification_status: (item.verification_status || "PENDING").toUpperCase(),
          }))
        : [];
      setCerts(mapped);
    } catch (err) {
      setError(err.response?.data?.detail || "Certificates could not be loaded from the server.");
      setCerts([]);
    } finally {
      setLoading(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    fetchCerts();
  }, [fetchCerts]);

  // Filter records dynamically
  const filteredCerts = certs.filter(c => {
    if (!statusFilter || statusFilter === "ALL") return true;
    return c.verification_status.toUpperCase() === statusFilter.toUpperCase();
  });

  // Action Handlers
  const handleVerify = async (id) => {
    setActioningId(id);
    setError(null);
    try {
      await certificateApi.review(id, "VERIFY");
      setCerts(prev => prev.map(c => c.id === id ? { ...c, verification_status: "VERIFIED" } : c));
      if (viewingCert && viewingCert.id === id) {
        setViewingCert(prev => ({ ...prev, verification_status: "VERIFIED" }));
      }
    } catch (e) {
      setError(e.response?.data?.detail || "Could not verify certificate.");
    } finally {
      setActioningId(null);
    }
  };

  const handleReject = async (id) => {
    const reason = window.prompt("Reason for rejection:");
    if (!reason || !reason.trim()) return;
    setActioningId(id);
    setError(null);
    try {
      await certificateApi.review(id, "REJECT", reason.trim());
      setCerts(prev => prev.map(c => c.id === id ? { ...c, verification_status: "REJECTED" } : c));
      if (viewingCert && viewingCert.id === id) {
        setViewingCert(prev => ({ ...prev, verification_status: "REJECTED" }));
      }
    } catch (e) {
      setError(e.response?.data?.detail || "Could not reject certificate.");
    } finally {
      setActioningId(null);
    }
  };

  const handleDelete = async (id) => {
    if (!window.confirm("Are you sure you want to delete this certificate record?")) return;
    setActioningId(id);
    setError(null);
    try {
      await certificateApi.remove(id);
      setCerts(prev => prev.filter(c => c.id !== id));
      if (viewingCert && viewingCert.id === id) {
        setViewingCert(null);
      }
    } catch (e) {
      setError(e.response?.data?.detail || "Could not delete certificate.");
    } finally {
      setActioningId(null);
    }
  };

  // Submit new certificate directly to backend
  const handleAddSubmit = async (e) => {
    e.preventDefault();
    if (!formData.student_id.trim()) {
      setError("Please enter a valid student roll number, email, or UUID.");
      return;
    }

    setSubmitting(true);
    setError(null);
    const fileNameToUse = fileObject ? fileObject.name : ((formData.file_name || "").trim() || "Certificate.pdf");
    const issueDate = formData.issue_date || new Date().toISOString().split("T")[0];
    const verificationStatus = (formData.status || "PENDING").toUpperCase();

    try {
      let payload;
      if (fileObject) {
        payload = new FormData();
        payload.append("student_id", formData.student_id.trim());
        if (formData.organization.trim()) {
          payload.append("organization", formData.organization.trim());
        }
        payload.append("file", fileObject);
        payload.append("file_name", fileNameToUse);
        payload.append("issue_date", issueDate);
        payload.append("verification_status", verificationStatus);
      } else {
        payload = {
          student_id: formData.student_id.trim(),
          organization: formData.organization.trim() || undefined,
          file_name: fileNameToUse,
          file_url: fileNameToUse,
          issue_date: issueDate,
          verification_status: verificationStatus,
        };
      }
      await certificateApi.create(payload);
      await fetchCerts();
      setShowAddModal(false);
      setFormData(INITIAL_FORM);
      setFileObject(null);
    } catch (err) {
      setError(err.response?.data?.detail || "Could not save certificate. Verify the student roll number exists in Student Verification.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleDownloadCert = async (c) => {
    await downloadCertificateFile(c, resolveStudentName(c));
  };

  return (
    <div>
      {/* Top Header */}
      <div className="d-flex justify-content-between align-items-center mb-3 flex-wrap gap-2">
        <h4 className="mb-0 fw-bold" style={{ color: "var(--text-main)" }}>Certificates</h4>

        <div className="d-flex align-items-center gap-2 flex-wrap">
          <select
            className="form-select faculty-select-filter"
            style={{ width: 180 }}
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
          >
            <option value="">All statuses</option>
            <option value="PENDING">Pending</option>
            <option value="VERIFIED">Verified</option>
            <option value="REJECTED">Rejected</option>
          </select>

          <button
            className="btn btn-sm btn-primary fw-semibold px-3"
            onClick={() => setShowAddModal(true)}
          >
            + Add Certificate
          </button>
        </div>
      </div>

      {error && <div className="alert alert-danger">{error}</div>}

      {/* Main Table Layout Matching Organizations */}
      <div className="faculty-table-container">
        <table className="table table-hover faculty-table align-middle mb-0">
          <thead>
            <tr>
              <th className="fw-bold">Student Details</th>
              <th className="fw-bold">File</th>
              <th className="fw-bold">Issue Date</th>
              <th className="fw-bold">Status</th>
              <th className="text-end fw-bold">Actions</th>
            </tr>
          </thead>
          <tbody>
            {loading && certs.length === 0 && (
              <tr>
                <td colSpan={5} className="text-center py-4 text-muted">
                  Loading…
                </td>
              </tr>
            )}

            {!loading && filteredCerts.length === 0 && (
              <tr>
                <td colSpan={5} className="text-center py-4 text-muted">
                  No certificates found.
                </td>
              </tr>
            )}

            {filteredCerts.map((c) => (
              <tr key={c.id}>
                <td className="fw-semibold">
                  <div className="d-flex flex-column">
                    <span style={{ color: "var(--text-main)", fontWeight: 600 }}>{resolveStudentName(c)}</span>
                    <small className="text-muted"><code className="px-1 py-0.5 rounded border" style={{ fontSize: "0.78rem" }}>{c.student_id}</code></small>
                  </div>
                </td>

                <td>
                  <button
                    className="btn btn-link p-0 fw-semibold text-decoration-none text-primary"
                    onClick={() => setViewingCert(c)}
                  >
                    {c.file}{" "}
                    <span className="small text-primary">↗</span>
                  </button>
                </td>

                <td className="text-muted small">{c.issue_date || "—"}</td>

                <td>
                  <span className={`badge ${STATUS_BADGE[c.verification_status] || "badge-closed"}`}>
                    {c.verification_status}
                  </span>
                </td>

                <td className="text-end">
                  <div className="btn-group btn-group-sm">
                    <button
                      className="btn btn-action-custom btn-outline-secondary"
                      onClick={() => setViewingCert(c)}
                    >
                      View
                    </button>

                    <button
                      className="btn btn-action-custom btn-outline-info"
                      onClick={() => handleDownloadCert(c)}
                    >
                      Download
                    </button>

                    <button
                      className="btn btn-action-custom btn-outline-success"
                      disabled={actioningId === c.id || c.verification_status === "VERIFIED"}
                      onClick={() => handleVerify(c.id)}
                    >
                      Verify
                    </button>

                    <button
                      className="btn btn-action-custom btn-outline-danger"
                      disabled={actioningId === c.id || c.verification_status === "REJECTED"}
                      onClick={() => handleReject(c.id)}
                    >
                      Reject
                    </button>

                    <button
                      className="btn btn-action-custom btn-outline-secondary"
                      disabled={actioningId === c.id}
                      onClick={() => handleDelete(c.id)}
                    >
                      Delete
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Add Certificate Modal */}
      {showAddModal && (
        <div
          className="modal show d-block faculty-modal-backdrop"
          tabIndex="-1"
        >
          <div className="modal-dialog modal-dialog-centered">
            <div className="modal-content faculty-modal-content">
              <div className="modal-header border-bottom border-secondary">
                <h5 className="modal-title fw-bold">+ Add Certificate</h5>
                <button
                  type="button"
                  className="btn-close"
                  onClick={() => setShowAddModal(false)}
                ></button>
              </div>
              <form onSubmit={handleAddSubmit}>
                <div className="modal-body" style={{ maxHeight: '70vh', overflowY: 'auto' }}>
                  <div className="row g-2 mb-3">
                    <div className="col-6">
                      <label className="form-label fw-semibold">Student ID *</label>
                      <input
                        type="text"
                        className="form-control faculty-search-input"
                        required
                        placeholder="e.g. DEMO-CS01 or student@raisoni.net"
                        value={formData.student_id}
                        onChange={(e) =>
                          setFormData((prev) => ({ ...prev, student_id: e.target.value }))
                        }
                      />
                    </div>
                    <div className="col-6">
                      <label className="form-label fw-semibold">Student Full Name</label>
                      <input
                        type="text"
                        className="form-control faculty-search-input"
                        placeholder="e.g. Aarav Mehta"
                        value={formData.student_name}
                        onChange={(e) =>
                          setFormData((prev) => ({ ...prev, student_name: e.target.value }))
                        }
                      />
                    </div>
                  </div>

                  <div className="row g-2 mb-3">
                    <div className="col-6">
                      <label className="form-label fw-semibold">Certificate Type *</label>
                      <select
                        className="form-select faculty-select-filter"
                        value={formData.cert_type}
                        onChange={(e) =>
                          setFormData((prev) => ({ ...prev, cert_type: e.target.value }))
                        }
                      >
                        <option value="CERTIFICATE OF INTERNSHIP">CERTIFICATE OF INTERNSHIP</option>
                        <option value="CERTIFICATE OF PARTICIPATION">CERTIFICATE OF PARTICIPATION</option>
                        <option value="CERTIFICATE OF ACHIEVEMENT">CERTIFICATE OF ACHIEVEMENT</option>
                        <option value="CERTIFICATE OF COMPLETION">CERTIFICATE OF COMPLETION</option>
                        <option value="CERTIFICATE OF SPECIALIZATION">CERTIFICATE OF SPECIALIZATION</option>
                      </select>
                    </div>
                    <div className="col-6">
                      <label className="form-label fw-semibold">Organization / Issuer *</label>
                      <input
                        type="text"
                        className="form-control faculty-search-input"
                        required
                        placeholder="e.g. NovaTech Labs"
                        value={formData.organization}
                        onChange={(e) =>
                          setFormData((prev) => ({ ...prev, organization: e.target.value }))
                        }
                      />
                    </div>
                  </div>

                  <div className="row g-2 mb-3">
                    <div className="col-6">
                      <label className="form-label fw-semibold">Course / Technology Title *</label>
                      <input
                        type="text"
                        className="form-control faculty-search-input"
                        required
                        placeholder="e.g. React JS & Fullstack Development"
                        value={formData.course_title}
                        onChange={(e) =>
                          setFormData((prev) => ({ ...prev, course_title: e.target.value }))
                        }
                      />
                    </div>
                    <div className="col-6">
                      <label className="form-label fw-semibold">Department *</label>
                      <input
                        type="text"
                        className="form-control faculty-search-input"
                        placeholder="e.g. Development Department"
                        value={formData.department}
                        onChange={(e) =>
                          setFormData((prev) => ({ ...prev, department: e.target.value }))
                        }
                      />
                    </div>
                  </div>

                  <div className="mb-3">
                    <label className="form-label fw-semibold">Internship / Event Duration *</label>
                    <input
                      type="text"
                      className="form-control faculty-search-input"
                      placeholder="e.g. 45-day internship from 5th Jan 2026 to 12th Mar 2026"
                      value={formData.duration}
                      onChange={(e) =>
                        setFormData((prev) => ({ ...prev, duration: e.target.value }))
                      }
                    />
                  </div>

                  <div className="mb-3">
                    <label className="form-label fw-semibold">Certificate File *</label>
                    <input
                      type="file"
                      className="form-control faculty-search-input mb-2"
                      accept=".pdf,.png,.jpg,.jpeg,.docx"
                      onChange={(e) => {
                        const file = e.target.files[0];
                        if (file) {
                          setFileObject(file);
                          setFormData((prev) => ({ ...prev, file_name: file.name }));
                        }
                      }}
                    />
                    <input
                      type="text"
                      className="form-control faculty-search-input"
                      placeholder="Or enter filename (e.g. Internship_Cert.pdf)"
                      value={formData.file_name}
                      onChange={(e) =>
                        setFormData((prev) => ({ ...prev, file_name: e.target.value }))
                      }
                    />
                  </div>

                  <div className="mb-3">
                    <label className="form-label fw-semibold">Issue Date *</label>
                    <input
                      type="date"
                      className="form-control faculty-search-input"
                      required
                      value={formData.issue_date}
                      onChange={(e) =>
                        setFormData((prev) => ({ ...prev, issue_date: e.target.value }))
                      }
                    />
                  </div>
                </div>

                <div className="modal-footer border-top border-secondary">
                  <button
                    type="button"
                    className="btn btn-secondary btn-sm"
                    onClick={() => setShowAddModal(false)}
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    className="btn btn-primary btn-sm fw-semibold"
                    disabled={submitting}
                  >
                    {submitting ? "Saving…" : "Save Certificate"}
                  </button>
                </div>
              </form>
            </div>
          </div>
        </div>
      )}

      {/* Viewing Certificate Document Modal */}
      {viewingCert && (
        <div
          className="modal show d-block faculty-modal-backdrop"
          tabIndex="-1"
        >
          <div className="modal-dialog modal-dialog-centered modal-lg">
            <div className="modal-content faculty-modal-content">
              <div className="modal-header border-bottom border-secondary">
                <h5 className="modal-title fw-bold">
                  📄 {viewingCert.file}
                </h5>
                <button
                  type="button"
                  className="btn-close"
                  onClick={() => setViewingCert(null)}
                ></button>
              </div>
              <div className="modal-body p-4">
                <div className="row mb-3 g-2 p-3 rounded border" style={{ background: "var(--input-bg)" }}>
                  <div className="col-4">
                    <small className="text-muted d-block fw-bold uppercase">Student Name</small>
                    <span className="fw-bold" style={{ color: "var(--text-main)" }}>{resolveStudentName(viewingCert)}</span>
                  </div>
                  <div className="col-4">
                    <small className="text-muted d-block fw-bold uppercase">Student ID</small>
                    <span className="fw-bold">{viewingCert.student_id}</span>
                  </div>
                  <div className="col-4">
                    <small className="text-muted d-block fw-bold uppercase">Issue Date</small>
                    <span>{viewingCert.issue_date}</span>
                  </div>
                </div>

                <div className="p-4 rounded text-center my-3 border" style={{ background: "var(--bg-card-subtle)" }}>
                  <div className="fs-1 mb-2">📜</div>
                  <h5 className="fw-bold" style={{ color: "var(--text-main)" }}>ACADEMIC & CREDENTIAL CERTIFICATE</h5>
                  <p className="text-muted small mb-3">
                    Verified Institutional Document for Student <strong>{viewingCert.student_id}</strong>
                  </p>
                  <span className="badge badge-cyan p-2">{viewingCert.file}</span>
                </div>
              </div>
              <div className="modal-footer border-top border-secondary justify-content-between">
                <div>
                  <button
                    type="button"
                    className="btn btn-sm btn-action-custom btn-outline-info me-2 fw-semibold"
                    onClick={() => handleDownloadCert(viewingCert)}
                  >
                    Download
                  </button>
                  {viewingCert.verification_status !== "VERIFIED" && (
                    <button
                      className="btn btn-sm btn-action-custom btn-outline-success me-2 fw-semibold"
                      onClick={() => handleVerify(viewingCert.id)}
                    >
                      Verify
                    </button>
                  )}
                  {viewingCert.verification_status !== "REJECTED" && (
                    <button
                      className="btn btn-sm btn-action-custom btn-outline-danger me-2 fw-semibold"
                      onClick={() => handleReject(viewingCert.id)}
                    >
                      Reject
                    </button>
                  )}
                </div>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={() => setViewingCert(null)}
                >
                  Close
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

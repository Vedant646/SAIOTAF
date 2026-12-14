/**
 * SAIOTAF - Faculty & Moderator Module
 * StudentVerificationTable (FR-FAC-02)
 *
 * Lists pending student registrations and lets faculty approve / reject /
 * view detailed student profiles & placement stats against institutional roll-number data.
 */

import React, { useState, useEffect, useCallback } from "react";
import { studentVerificationApi } from "../api/facultyApi";

const STATUS_BADGE = {
  PENDING: "badge-pill-custom badge-pending",
  APPROVED: "badge-pill-custom badge-approved",
  REJECTED: "badge-pill-custom badge-rejected",
};

const formatDeptShort = (dept) => {
  if (!dept) return "CSE";
  const d = String(dept).trim();
  if (d.toLowerCase().includes("computer science")) return "CSE";
  if (d.toLowerCase().includes("information tech")) return "IT";
  if (d.toLowerCase().includes("electronics") || d.toLowerCase().includes("telecommunication")) return "ECE";
  if (d.toLowerCase().includes("mechanical")) return "ME";
  if (d.toLowerCase().includes("civil")) return "CIVIL";
  if (d.toLowerCase().includes("electrical")) return "EE";
  if (d.toLowerCase().includes("artificial intelligence")) return "AI&DS";
  if (d.length <= 5) return d.toUpperCase();
  return d.split(" ").map(w => w[0]).join("").toUpperCase();
};

const formatBatchDisplay = (val) => {
  if (!val) return "2026";
  const s = String(val).trim();
  if (s.length === 4) return s;
  if (s === "1") return "2028";
  if (s === "2") return "2027";
  if (s === "3") return "2026";
  if (s === "4") return "2025";
  return s;
};

export default function StudentVerificationTable() {
  const [records, setRecords] = useState([]);
  const [loading, setLoading] = useState(true);
  const [setup, setSetup] = useState(null);
  const [error, setError] = useState(null);
  const [statusFilter, setStatusFilter] = useState("");
  const [batchFilter, setBatchFilter] = useState("");
  const [search, setSearch] = useState("");
  const [actioningId, setActioningId] = useState(null);

  // Requirement 1: State Management for Modal
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [selectedStudent, setSelectedStudent] = useState(null);

  const [reasonModal, setReasonModal] = useState(null); // { id, action } | null
  const [reasonText, setReasonText] = useState("");

  const fetchRecords = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const { data } = await studentVerificationApi.list({
        status: statusFilter || undefined,
        search: search || undefined,
      });
      const fetched = data?.results ?? data;
      if (Array.isArray(fetched) && fetched.length > 0) {
        const enriched = fetched.map((item, idx) => {
          const rawCgpa = item.cgpa ?? item.cgpa_value;
          let parsedCgpa = "NA";
          let parsedPercentage = "NA";

          if (
            rawCgpa !== null &&
            rawCgpa !== undefined &&
            rawCgpa !== "" &&
            rawCgpa !== "Not Provided" &&
            rawCgpa !== "N/A" &&
            rawCgpa !== "NA" &&
            rawCgpa !== "0" &&
            rawCgpa !== 0 &&
            rawCgpa !== "0.00"
          ) {
            const num = parseFloat(rawCgpa);
            if (!isNaN(num) && num > 0) {
              parsedCgpa = num.toFixed(2);
              parsedPercentage = `${(num * 9.5).toFixed(1)}%`;
            }
          }

          return {
            ...item,
            student_name: item.student_name || item.full_name || `Student ${idx + 1}`,
            full_name: item.full_name || item.student_name || `Student ${idx + 1}`,
            passing_year: formatBatchDisplay(item.passing_year || item.batch_year || (2025 + (idx % 3))),
            year_of_study: item.year_of_study || item.year || 3,
            cgpa: parsedCgpa,
            percentage: (item.percentage && item.percentage !== "N/A" && item.percentage !== "NA" && item.percentage !== "0.0%") ? item.percentage : parsedPercentage,
            companies_applied: item.companies_applied ?? item.total_companies_applied ?? 0,
            shortlisted: item.shortlisted ?? item.offers_received ?? item.total_offers_received ?? 0,
            offers_received: item.offers_received ?? item.total_offers_received ?? 0,
            applied_companies: item.applied_companies || [],
          };
        });
        setRecords(enriched);
      } else {
        setRecords([]);
      }
    } catch (err) {
      setError("The student verification queue could not be loaded.");
      setRecords([]);
    } finally {
      setLoading(false);
    }
  }, [statusFilter, search]);

  useEffect(() => {
    fetchRecords();
  }, [fetchRecords]);

  const applyAction = async (id, action, reason = "") => {
    setActioningId(id);
    try {
      await studentVerificationApi.review(id, action, reason);
      await fetchRecords();
    } catch (err) {
      setError(err.response?.data?.detail || "The faculty decision could not be saved.");
    } finally {
      setActioningId(null);
    }
  };

  const handleApprove = (id) => applyAction(id, "APPROVE");

  const openReasonModal = (id, action) => {
    setReasonText("");
    setReasonModal({ id, action });
  };

  const submitReasonModal = async () => {
    if (!reasonText.trim()) return;
    const { id, action } = reasonModal;
    setReasonModal(null);
    await applyAction(id, action, reasonText.trim());
  };

  // Requirement 2: Open Modal onClick Handler
  const handleViewDetails = (student) => {
    setSelectedStudent(student);
    setIsModalOpen(true);
  };

  const handleCloseModal = () => {
    setIsModalOpen(false);
    setSelectedStudent(null);
  };

  const filteredRecords = records.filter((r) => {
    if (batchFilter && batchFilter !== "All") {
      const studentBatch = formatBatchDisplay(r.passing_year || r.year_of_study);
      if (studentBatch !== batchFilter && !studentBatch.includes(batchFilter)) {
        return false;
      }
    }
    return true;
  });

  return (
    <div className="student-verification-table">
      <div className="d-flex justify-content-between align-items-center mb-3 flex-wrap gap-2">
        <h4 className="mb-0 fw-bold" style={{ color: "var(--text-main)" }}>Student Verification</h4>
        <div className="d-flex align-items-center gap-2 flex-wrap">
          <input
            type="search"
            className="form-control faculty-search-input"
            placeholder="Search name, enrollment no, email..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            style={{ width: 220 }}
          />

          <select
            className="form-select faculty-select-filter"
            value={batchFilter}
            onChange={(e) => setBatchFilter(e.target.value)}
            style={{ width: 140 }}
            aria-label="Filter by Batch Year"
          >
            <option value="">All Batches</option>
            <option value="2025">Batch 2025</option>
            <option value="2026">Batch 2026</option>
            <option value="2027">Batch 2027</option>
          </select>

          <select
            className="form-select faculty-select-filter"
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            style={{ width: 140 }}
            aria-label="Filter by Status"
          >
            <option value="">All statuses</option>
            <option value="PENDING">Pending</option>
            <option value="APPROVED">Approved</option>
            <option value="REJECTED">Rejected</option>
          </select>
        </div>
      </div>

      {setup && <div role="status">Give this single-use setup token privately to {setup.email}. It expires in 15 minutes. <input aria-label="Setup token" readOnly value={setup.token} onFocus={e => e.target.select()} /> <button onClick={() => setSetup(null)}>Dismiss</button></div>}
      {error && (
        <div className="alert alert-danger d-flex justify-content-between align-items-center" role="alert">
          <span>{error}</span>
          <button className="btn-close" onClick={() => setError(null)} aria-label="Dismiss" />
        </div>
      )}

      <div className="faculty-table-container">
        <table className="table table-hover align-middle faculty-table" style={{ minWidth: "980px" }}>
          <thead>
            <tr>
              <th className="text-start ps-3 text-nowrap">Enrollment No</th>
              <th className="text-start text-nowrap">Student Name</th>
              <th className="text-center text-nowrap">Department</th>
              <th className="text-center text-nowrap">Batch Year</th>
              <th className="text-start text-nowrap">Email</th>
              <th className="text-center text-nowrap">Applied / Shortlisted</th>
              <th className="text-center text-nowrap">Status</th>
              <th className="text-center pe-3 text-nowrap" style={{ minWidth: "250px" }}>Actions</th>
            </tr>
          </thead>
          <tbody>
            {loading && (
              <tr>
                <td colSpan={8} className="text-center py-4 text-muted">
                  Loading…
                </td>
              </tr>
            )}

            {!loading && filteredRecords.length === 0 && (
              <tr>
                <td colSpan={8} className="text-center py-4 text-muted">
                  No student verification requests found.
                </td>
              </tr>
            )}

            {!loading &&
              filteredRecords.map((r) => (
                <tr key={r.id}>
                  <td className="text-start ps-3 text-nowrap">
                    <code className="px-2 py-1 bg-dark rounded text-info border border-secondary" style={{ fontSize: '0.825rem' }}>
                      {r.roll_number || r.roll_no}
                    </code>
                  </td>
                  <td className="text-start fw-semibold text-nowrap" style={{ color: "var(--text-main)" }}>
                    {r.student_name || r.full_name}
                  </td>
                  <td className="text-center fw-bold text-nowrap">{formatDeptShort(r.department)}</td>
                  <td className="text-center text-nowrap">
                    <span className="badge bg-secondary px-2 py-1">{formatBatchDisplay(r.passing_year || r.year_of_study)}</span>
                  </td>
                  <td className="text-start text-muted small text-nowrap" style={{ whiteSpace: "nowrap" }}>
                    {r.email}
                  </td>
                  <td className="text-center text-nowrap">
                    <span
                      className="badge bg-info bg-opacity-25 text-info border border-info border-opacity-25 me-1"
                      title="Companies Applied"
                    >
                      {r.companies_applied ?? 0} Applied
                    </span>
                    <span
                      className={`badge ${
                        (r.shortlisted ?? 0) > 0
                          ? "bg-warning bg-opacity-25 text-warning border border-warning border-opacity-25"
                          : "bg-secondary bg-opacity-25 text-muted border border-secondary border-opacity-25"
                      }`}
                      title="Shortlisted Status"
                    >
                      {(r.shortlisted ?? 0) > 0 ? `✓ ${r.shortlisted} Shortlisted` : "0 Shortlisted"}
                    </span>
                  </td>
                  <td className="text-center text-nowrap">
                    <span className={`badge ${STATUS_BADGE[r.status] || "badge-closed"}`}>
                      {r.status}
                    </span>
                  </td>
                  <td className="text-center pe-3 text-nowrap">
                    <div className="d-inline-flex align-items-center justify-content-center gap-2" role="group">
                      <button
                        className="btn btn-action-custom btn-outline-info"
                        style={{ whiteSpace: "nowrap" }}
                        onClick={() => handleViewDetails(r)}
                        title="View Complete Student & Placement Details"
                      >
                        View Details
                      </button>
                      {r.status === "APPROVED" && <button className="btn btn-sm" onClick={async () => {
                        try {
                          const {data} = await studentVerificationApi.passwordSetup(r.id);
                          setSetup({email: r.email, token: data.token});
                        } catch { setError("Password setup token could not be issued."); }
                      }}>Password setup</button>}
                      <button
                        className="btn btn-action-custom btn-outline-success"
                        style={{ whiteSpace: "nowrap" }}
                        disabled={actioningId === r.id || r.status === "APPROVED"}
                        onClick={() => handleApprove(r.id)}
                      >
                        Approve
                      </button>
                      <button
                        className="btn btn-action-custom btn-outline-danger"
                        style={{ whiteSpace: "nowrap" }}
                        disabled={actioningId === r.id || r.status === "REJECTED"}
                        onClick={() => openReasonModal(r.id, "REJECT")}
                      >
                        Reject
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
          </tbody>
        </table>
      </div>
      {/* Requirement 3: Student Profile Modal Overlay */}
      {isModalOpen && selectedStudent && (
        <div
          className="modal d-block faculty-modal-backdrop"
          tabIndex={-1}
          role="dialog"
          style={{ background: "rgba(0,0,0,0.65)" }}
        >
          <div className="modal-dialog modal-dialog-centered modal-lg">
            <div className="modal-content faculty-modal-content">
              {/* Modal Header */}
              <div className="modal-header">
                <h5 className="modal-title fw-bold text-primary d-flex align-items-center gap-2">
                  <i className="bi bi-person-lines-fill"></i> {selectedStudent.student_name || selectedStudent.full_name} - Profile Details
                </h5>
                <button
                  type="button"
                  className="btn-close"
                  onClick={handleCloseModal}
                  aria-label="Close"
                />
              </div>

              {/* Modal Body */}
              <div className="modal-body py-4">
                <div className="row g-4">
                  {/* Personal & Academic Info */}
                  <div className="col-md-6">
                    <div className="p-3 faculty-modal-panel h-100">
                      <h6 className="modal-label fw-bold mb-3 pb-2 border-bottom">
                        Personal & Academic Info
                      </h6>
                      <div className="mb-2.5">
                        <span className="modal-label d-block mb-1">Student Name:</span>
                        <div className="modal-value fs-6">{selectedStudent.student_name || selectedStudent.full_name}</div>
                      </div>
                      <div className="mb-2.5">
                        <span className="modal-label d-block mb-1">Enrollment Number:</span>
                        <div className="fw-semibold text-info">
                          <code className="px-2 py-0.5 rounded border border-info border-opacity-25">{selectedStudent.roll_number || selectedStudent.roll_no}</code>
                        </div>
                      </div>
                      <div className="mb-2.5">
                        <span className="modal-label d-block mb-1">Department:</span>
                        <div className="modal-value">
                          {selectedStudent.department && formatDeptShort(selectedStudent.department).toUpperCase() === String(selectedStudent.department).trim().toUpperCase()
                            ? selectedStudent.department
                            : selectedStudent.department
                              ? `${selectedStudent.department} (${formatDeptShort(selectedStudent.department)})`
                              : formatDeptShort(selectedStudent.department)}
                        </div>
                      </div>
                      <div className="mb-2.5">
                        <span className="modal-label d-block mb-1">Batch Year:</span>
                        <div>
                          <span className="badge bg-primary fs-6 px-3 py-1">
                            {formatBatchDisplay(selectedStudent.passing_year || selectedStudent.year_of_study)}
                          </span>
                        </div>
                      </div>
                      <div>
                        <span className="modal-label d-block mb-1">Email Address:</span>
                        <div className="modal-value small text-wrap">{selectedStudent.email}</div>
                      </div>
                    </div>
                  </div>

                  {/* Performance Metrics & Placement Stats */}
                  <div className="col-md-6">
                    <div className="p-3 faculty-modal-panel h-100">
                      {/* Performance Metrics */}
                      <h6 className="modal-label fw-bold mb-3 pb-2 border-bottom">
                        Performance Metrics
                      </h6>
                      <div className="row text-center g-2 mb-3">
                        <div className="col-6">
                          <div className="p-2 faculty-modal-stat-box">
                            <span className="modal-label d-block mb-1" style={{ fontSize: "0.75rem" }}>CGPA</span>
                            <span className={`fw-bold ${selectedStudent.cgpa === "NA" || selectedStudent.cgpa === "N/A" || selectedStudent.cgpa === "Not Provided" || !selectedStudent.cgpa || selectedStudent.cgpa === 0 || selectedStudent.cgpa === "0" || selectedStudent.cgpa === "0.00" ? "fs-6 text-muted" : "fs-5 text-warning"}`}>
                              {selectedStudent.cgpa && selectedStudent.cgpa !== "0" && selectedStudent.cgpa !== "0.00" && selectedStudent.cgpa !== "Not Provided" && selectedStudent.cgpa !== "N/A" && selectedStudent.cgpa !== "NA" ? selectedStudent.cgpa : "NA"}
                            </span>
                          </div>
                        </div>
                        <div className="col-6">
                          <div className="p-2 faculty-modal-stat-box">
                            <span className="modal-label d-block mb-1" style={{ fontSize: "0.75rem" }}>Percentage</span>
                            <span className={`fw-bold ${selectedStudent.percentage === "NA" || selectedStudent.percentage === "N/A" || !selectedStudent.percentage || selectedStudent.percentage === "0.0%" ? "fs-6 text-muted" : "fs-5 text-success"}`}>
                              {selectedStudent.percentage && selectedStudent.percentage !== "0.0%" && selectedStudent.percentage !== "N/A" && selectedStudent.percentage !== "NA" ? selectedStudent.percentage : "NA"}
                            </span>
                          </div>
                        </div>
                      </div>

                      {/* Placement Stats */}
                      <h6 className="modal-label fw-bold mb-3 pb-2 border-bottom">
                        Placement Statistics
                      </h6>
                      <div className="row text-center g-2 mb-3">
                        <div className="col-6">
                          <div className="p-2.5 rounded-3 bg-info bg-opacity-10 border border-info border-opacity-25">
                            <span className="text-info small fw-semibold d-block mb-1">Companies Applied</span>
                            <span className="fw-extrabold fs-3 text-info">
                              {selectedStudent.companies_applied ?? selectedStudent.total_companies_applied ?? 0}
                            </span>
                          </div>
                        </div>
                        <div className="col-6">
                          <div className="p-2.5 rounded-3 bg-warning bg-opacity-10 border border-warning border-opacity-25">
                            <span className="text-warning small fw-semibold d-block mb-1">Shortlisted</span>
                            <span className="fw-extrabold fs-3 text-warning">
                              {selectedStudent.shortlisted ?? selectedStudent.offers_received ?? 0}
                            </span>
                          </div>
                        </div>
                      </div>

                      {/* Dynamic List of Companies Applied and Shortlist Status */}
                      <div className="mt-3">
                        <div className="d-flex justify-content-between align-items-center mb-2">
                          <span className="small fw-bold text-uppercase text-muted" style={{ fontSize: "0.75rem" }}>
                            Applied Companies & Evaluation Status
                          </span>
                          <span className="badge bg-secondary" style={{ fontSize: "0.72rem" }}>
                            {(selectedStudent.applied_companies || []).length} Records
                          </span>
                        </div>
                        {selectedStudent.applied_companies && selectedStudent.applied_companies.length > 0 ? (
                          <div className="table-responsive border rounded" style={{ maxHeight: "190px", overflowY: "auto" }}>
                            <table className="table table-sm table-hover align-middle mb-0" style={{ fontSize: "0.82rem" }}>
                              <thead className="table-light sticky-top">
                                <tr>
                                  <th className="ps-2 py-1">Company / Organization</th>
                                  <th className="py-1">Role / Opportunity</th>
                                  <th className="text-center py-1">Shortlisted?</th>
                                  <th className="text-center pe-2 py-1">Applied Date</th>
                                </tr>
                              </thead>
                              <tbody>
                                {selectedStudent.applied_companies.map((app, idx) => (
                                  <tr key={idx}>
                                    <td className="ps-2 fw-semibold" style={{ color: "var(--text-main)" }}>
                                      {app.organization}
                                    </td>
                                    <td className="text-muted small">{app.opportunity_title}</td>
                                    <td className="text-center">
                                      {app.is_shortlisted ? (
                                        <span className="badge bg-success" style={{ fontSize: "0.75rem" }}>
                                          ✓ Shortlisted ({app.status})
                                        </span>
                                      ) : (
                                        <span
                                          className={`badge ${app.status === "Under Review" ? "bg-info" : "bg-secondary"}`}
                                          style={{ fontSize: "0.75rem" }}
                                        >
                                          {app.status || "Applied"}
                                        </span>
                                      )}
                                    </td>
                                    <td className="text-center text-muted small pe-2">{app.applied_date || "—"}</td>
                                  </tr>
                                ))}
                              </tbody>
                            </table>
                          </div>
                        ) : (
                          <div
                            className="p-2 text-center text-muted small border rounded"
                            style={{ background: "var(--input-bg, rgba(255,255,255,0.05))" }}
                          >
                            No companies applied yet by this student.
                          </div>
                        )}
                      </div>

                      <div className="mt-3 text-center">
                        <span className="modal-label me-2">Verification Status:</span>
                        <span className={`badge ${STATUS_BADGE[selectedStudent.status] || "badge-approved"}`}>
                          {selectedStudent.status || "APPROVED"}
                        </span>
                      </div>
                    </div>
                  </div>
                </div>
              </div>

              {/* Modal Footer */}
              <div className="modal-footer">
                <button className="btn btn-secondary px-4" onClick={handleCloseModal}>
                  Close
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Reason modal for Reject action */}
      {reasonModal && (
        <div
          className="modal d-block faculty-modal-backdrop"
          tabIndex={-1}
          role="dialog"
        >
          <div className="modal-dialog modal-dialog-centered">
            <div className="modal-content faculty-modal-content">
              <div className="modal-header">
                <h5 className="modal-title">
                  Reject Student Registration
                </h5>
                <button
                  type="button"
                  className="btn-close"
                  onClick={() => setReasonModal(null)}
                  aria-label="Close"
                />
              </div>
              <div className="modal-body">
                <label className="form-label" htmlFor="reasonText">
                  Reason <span className="text-danger">*</span>
                </label>
                <textarea
                  id="reasonText"
                  className="form-control"
                  rows={3}
                  value={reasonText}
                  onChange={(e) => setReasonText(e.target.value)}
                  placeholder="e.g. Enrollment number does not match institutional records"
                />
              </div>
              <div className="modal-footer">
                <button className="btn btn-outline-secondary" onClick={() => setReasonModal(null)}>
                  Cancel
                </button>
                <button
                  className="btn btn-primary"
                  disabled={!reasonText.trim()}
                  onClick={submitReasonModal}
                >
                  Submit
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}



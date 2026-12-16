/**
 * SAIOTAF - Faculty & Moderator Module
 * Route guard: redirects to /faculty/login if no valid JWT is present.
 * (Server-side permission classes remain the real enforcement boundary --
 * this exists purely for UX; backend APIs still enforce role checks on every request.
 * frontend checks alone.)
 */

import React from "react";
import { Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";
import FacultyDemo from "./FacultyDemo";

export default function RequireFacultyAuth({ children }) {
  const { isAuthenticated } = useAuth();
  const location = useLocation();

  const storedUserStr = localStorage.getItem("saiotaf_user");
  let userRole = null;
  let isDemo = false;
  const demoUsers = ["faculty.demo", "tpo.demo"];
  if (storedUserStr) {
    try {
      const parsedUser = JSON.parse(storedUserStr);
      userRole = parsedUser?.role;
      isDemo = parsedUser?.demo === true || demoUsers.includes(parsedUser?.username?.toLowerCase());
    } catch (e) {
      console.error("Error parsing saiotaf_user", e);
    }
  }

  // Fallback: check JWT token payload role directly
  if (!userRole) {
    const token = localStorage.getItem("saiotaf_access_token");
    if (token) {
      try {
        const payload = JSON.parse(window.atob(token.split(".")[1]));
        userRole = payload?.role;
        isDemo = payload?.demo === true || demoUsers.includes(payload?.username?.toLowerCase());
      } catch (e) {}
    }
  }

  if (!isAuthenticated) {
    return <Navigate to="/faculty/login" replace state={{ from: location }} />;
  }

  // Strictly deny access to students attempting to access Faculty portal
  if (userRole === "Student") {
    return <Navigate to="/student" replace />;
  }

  if (isDemo) return <FacultyDemo />;

  return children;
}

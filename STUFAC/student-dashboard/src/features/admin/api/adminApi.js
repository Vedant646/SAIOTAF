import { backendOrigin } from "../../../services/backendOrigin.js";
/**
 * SAIOTAF - Super Admin Module
 * Centralized Admin API service layer.
 */

import axios from "axios";

const API_BASE_URL = `${backendOrigin}/api/admin`;

const adminClient = axios.create({
  baseURL: API_BASE_URL,
  headers: { "Content-Type": "application/json" },
});

adminClient.interceptors.request.use((config) => {
  const token = localStorage.getItem("saiotaf_admin_token") || localStorage.getItem("saiotaf_access_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

export const adminApi = {
  getStats: async () => {
    const res = await adminClient.get("/stats/");
    return res.data;
  },

  getUsers: async (params) => {
    const res = await adminClient.get("/users/", { params });
    return res.data?.results ?? res.data ?? [];
  },

  performUserAction: async (userId, action, payload = {}) => {
    const res = await adminClient.patch(`/users/${userId}/action/`, { action, ...payload });
    return res.data;
  },

  deleteUser: async (userId) => {
    await adminClient.delete(`/users/${userId}/`);
    return { status: "deleted", userId };
  },

  getOverrides: async () => {
    const res = await adminClient.get("/overrides/");
    return res.data?.results ?? res.data ?? [];
  },

  submitOverride: async (overrideId, action, reason = "") => {
    const res = await adminClient.post("/overrides/", { override_id: overrideId, action, reason });
    return res.data;
  }
};

export default adminApi;

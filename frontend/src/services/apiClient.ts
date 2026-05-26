import axios from "axios";

const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

export const apiClient = {
  async startWebSession(): Promise<{ session_id: string }> {
    const { data } = await axios.post(`${API_URL}/api/v1/calls/web-session`);
    return data;
  },

  async listCalls() {
    const { data } = await axios.get(`${API_URL}/api/v1/calls/`);
    return data;
  },

  async healthCheck() {
    const { data } = await axios.get(`${API_URL}/api/v1/health`);
    return data;
  },
};

import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import {
  apiClient,
  getStoredToken,
  setStoredToken,
  type BackendComplaintDetail,
  type BackendComplaintSummary,
  type BackendUploadBatch,
  type LocalIntelRecord,
  type UserProfile,
} from '../api/client';

interface AppStateContextValue {
  currentUser: UserProfile | null;
  authChecked: boolean;
  complaints: BackendComplaintSummary[];
  uploadBatches: BackendUploadBatch[];
  loading: boolean;
  backendError: string | null;
  login: (email: string, password: string) => Promise<UserProfile>;
  logout: () => void;
  refreshAll: () => Promise<void>;
  uploadFile: (
    file: File,
    columnMapping?: Record<string, string>
  ) => Promise<BackendUploadBatch>;
  getComplaintDetail: (id: string) => Promise<BackendComplaintDetail>;
  submitVerification: (
    complaintId: string,
    payload: {
      officer_name: string;
      action_type?: string;
      decision: string;
      final_category: string;
      decision_reason?: string;
      recommended_action?: string;
      confirmed_red_flags?: string[];
      rejected_red_flags?: string[];
      remarks: string;
      submit_to_admin?: boolean;
    }
  ) => Promise<void>;
  saveLocalIntelligence: (payload: {
    indicator_type: string;
    normalized_value: string;
    status: string;
    source: string;
    reference?: string;
    reason?: string;
  }) => Promise<LocalIntelRecord>;
}

const AppStateContext = createContext<AppStateContextValue | null>(null);

export const AppStateProvider: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const [currentUser, setCurrentUser] = useState<UserProfile | null>(null);
  const [authChecked, setAuthChecked] = useState<boolean>(() => !getStoredToken());
  const [complaints, setComplaints] = useState<BackendComplaintSummary[]>([]);
  const [uploadBatches, setUploadBatches] = useState<BackendUploadBatch[]>([]);
  const [loading, setLoading] = useState<boolean>(false);
  const [backendError, setBackendError] = useState<string | null>(null);

  const refreshAll = useCallback(async () => {
    setLoading(true);
    setBackendError(null);
    try {
      const [batchesData, complaintsData] = await Promise.all([
        apiClient.listUploads(),
        apiClient.listComplaints(),
      ]);
      setUploadBatches(batchesData);
      setComplaints(complaintsData);
    } catch (err) {
      setBackendError(
        err instanceof Error ? err.message : 'Unable to reach backend API.'
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    const token = getStoredToken();
    if (!token) {
      return;
    }
    apiClient
      .getMe()
      .then(async (user) => {
        if (!active) return;
        setCurrentUser(user);
        const [batchesData, complaintsData] = await Promise.all([
          apiClient.listUploads(),
          apiClient.listComplaints(),
        ]);
        if (!active) return;
        setUploadBatches(batchesData);
        setComplaints(complaintsData);
      })
      .catch(() => {
        if (!active) return;
        setStoredToken(null);
        setCurrentUser(null);
      })
      .finally(() => {
        if (active) setAuthChecked(true);
      });
    return () => {
      active = false;
    };
  }, []);

  const login = async (email: string, password: string): Promise<UserProfile> => {
    const res = await apiClient.login(email, password);
    setCurrentUser(res.user);
    await refreshAll();
    return res.user;
  };

  const logout = () => {
    setStoredToken(null);
    setCurrentUser(null);
    setComplaints([]);
    setUploadBatches([]);
  };

  const uploadFile = async (
    file: File,
    columnMapping?: Record<string, string>
  ) => {
    const batch = await apiClient.uploadFile(file, columnMapping);
    await refreshAll();
    return batch;
  };

  const getComplaintDetail = async (id: string) => {
    return apiClient.getComplaintDetail(id);
  };

  const submitVerification = async (
    complaintId: string,
    payload: {
      officer_name: string;
      action_type?: string;
      decision: string;
      final_category: string;
      decision_reason?: string;
      recommended_action?: string;
      confirmed_red_flags?: string[];
      rejected_red_flags?: string[];
      remarks: string;
      submit_to_admin?: boolean;
    }
  ) => {
    await apiClient.verifyComplaint(complaintId, payload);
    await refreshAll();
  };

  const saveLocalIntelligence = async (payload: {
    indicator_type: string;
    normalized_value: string;
    status: string;
    source: string;
    reference?: string;
    reason?: string;
  }) => {
    const rec = await apiClient.upsertIntelligence(payload);
    await refreshAll();
    return rec;
  };

  return (
    <AppStateContext.Provider
      value={{
        currentUser,
        authChecked,
        complaints,
        uploadBatches,
        loading,
        backendError,
        login,
        logout,
        refreshAll,
        uploadFile,
        getComplaintDetail,
        submitVerification,
        saveLocalIntelligence,
      }}
    >
      {children}
    </AppStateContext.Provider>
  );
};

// eslint-disable-next-line react-refresh/only-export-components
export const useAppState = () => {
  const ctx = useContext(AppStateContext);
  if (!ctx) throw new Error('useAppState must be used inside AppStateProvider');
  return ctx;
};

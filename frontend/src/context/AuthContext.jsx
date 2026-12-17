import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import {
  createUserWithEmailAndPassword,
  onIdTokenChanged,
  signInWithEmailAndPassword,
  signOut as firebaseSignOut,
  updateProfile,
} from "firebase/auth";
import { api, getStoredToken, setStoredToken } from "../lib/api";
import { firebaseAuth, isFirebaseConfigured } from "../lib/firebase";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [authConfig, setAuthConfig] = useState({
    firebase_enabled: isFirebaseConfigured,
    firestore_sync_enabled: false,
    local_demo_auth_enabled: true,
    demo_accounts: [],
  });
  const [loading, setLoading] = useState(true);

  const loadMe = useCallback(async () => {
    try {
      const { data } = await api.get("/auth/me");
      setUser(data);
    } catch {
      setUser(null);
      setStoredToken(null);
    }
  }, []);

  useEffect(() => {
    let mounted = true;
    let unsubAuth = null;

    async function bootstrap() {
      let cfg = { firebase_enabled: isFirebaseConfigured };
      try {
        const cfgRes = await api.get("/auth/config");
        cfg = cfgRes.data;
        if (mounted) setAuthConfig(cfgRes.data);
      } catch {
        // Backend might still be starting up
      }

      if (firebaseAuth && cfg.firebase_enabled) {
        unsubAuth = onIdTokenChanged(firebaseAuth, async (fbUser) => {
          if (fbUser) {
            const idToken = await fbUser.getIdToken();
            setStoredToken(idToken);
            await loadMe();
          } else if (getStoredToken()) {
            // Preserve local demo dev session when active alongside Firebase config
            await loadMe();
          } else {
            if (mounted) setUser(null);
          }
          if (mounted) setLoading(false);
        });
      } else {
        if (getStoredToken()) {
          await loadMe();
        }
        if (mounted) setLoading(false);
      }
    }

    bootstrap();

    const onUnauthorized = () => {
      setStoredToken(null);
      setUser(null);
    };
    window.addEventListener("gridguard:unauthorized", onUnauthorized);

    return () => {
      mounted = false;
      window.removeEventListener("gridguard:unauthorized", onUnauthorized);
      if (unsubAuth) unsubAuth();
    };
  }, [loadMe]);

  const signInWithLocalDemo = async (email, password) => {
    const { data } = await api.post("/auth/login", { email, password });
    setStoredToken(data.access_token);
    setUser(data.user);
  };

  const signInWithPassword = async (email, password) => {
    if (firebaseAuth && authConfig.firebase_enabled) {
      const cred = await signInWithEmailAndPassword(firebaseAuth, email, password);
      const idToken = await cred.user.getIdToken();
      setStoredToken(idToken);
      await loadMe();
      return;
    }

    await signInWithLocalDemo(email, password);
  };

  const signUpWithFirebase = async (email, password, fullName) => {
    if (!firebaseAuth) {
      throw new Error("Firebase Auth is not configured in this environment.");
    }
    const cred = await createUserWithEmailAndPassword(firebaseAuth, email, password);
    if (fullName?.trim()) {
      await updateProfile(cred.user, { displayName: fullName.trim() });
    }
    const idToken = await cred.user.getIdToken(true);
    setStoredToken(idToken);
    await loadMe();
  };

  const signOut = async () => {
    if (firebaseAuth) {
      await firebaseSignOut(firebaseAuth);
    }
    setStoredToken(null);
    setUser(null);
  };

  const canEditOperations = user?.role === "Admin" || user?.role === "Operator";
  const canInvestigate = canEditOperations || user?.role === "Inspector";
  const isAdmin = user?.role === "Admin";

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        authConfig,
        signInWithPassword,
        signInWithLocalDemo,
        signUpWithFirebase,
        signOut,
        canEditOperations,
        canInvestigate,
        isAdmin,
        refreshUser: loadMe,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

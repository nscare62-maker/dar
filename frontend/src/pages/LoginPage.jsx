import React, { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { zodResolver } from "@hookform/resolvers/zod";
import { AlertCircle, KeyRound, ShieldCheck } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { GridGuardLogo } from "../components/layout/Sidebar";
import { extractErrorMessage } from "../lib/formatters";

const loginSchema = z.object({
  email: z.string().email("Enter a valid email address"),
  password: z.string().min(6, "Password must be at least 6 characters"),
});

const DEMO_DEFAULT_PASSWORDS = {
  "admin@gridguard.ai": "GridGuardAdmin!2026",
  "operator@gridguard.ai": "GridGuardOper!2026",
  "inspector@gridguard.ai": "GridGuardInsp!2026",
  "viewer@gridguard.ai": "GridGuardView!2026",
};

export default function LoginPage() {
  const { signInWithPassword, signInWithLocalDemo, signUpWithFirebase, authConfig } = useAuth();
  const [mode, setMode] = useState("login");
  const [fullName, setFullName] = useState("");
  const [errorMsg, setErrorMsg] = useState("");
  const [infoMsg, setInfoMsg] = useState("");
  const [demoBusy, setDemoBusy] = useState("");

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm({
    resolver: zodResolver(loginSchema),
    defaultValues: { email: "", password: "" },
  });

  const onSubmit = async (values) => {
    setErrorMsg("");
    setInfoMsg("");
    try {
      if (mode === "signup" && authConfig.firebase_enabled) {
        await signUpWithFirebase(values.email, values.password, fullName);
        setInfoMsg("Firebase Auth account created and signed in.");
      } else {
        await signInWithPassword(values.email, values.password);
      }
    } catch (err) {
      setErrorMsg(extractErrorMessage(err, "Authentication failed."));
    }
  };

  const loginDemoRole = async (email) => {
    const pw = DEMO_DEFAULT_PASSWORDS[email] || "";
    setValue("email", email, { shouldValidate: true });
    setValue("password", pw, { shouldValidate: true });
    setErrorMsg("");
    setDemoBusy(email);
    try {
      await signInWithLocalDemo(email, pw);
    } catch (err) {
      setErrorMsg(extractErrorMessage(err, "Demo sign-in failed."));
    } finally {
      setDemoBusy("");
    }
  };

  return (
    <div className="flex min-h-screen flex-col justify-center bg-[#FAFCFB] px-4 py-12">
      <div className="mx-auto w-full max-w-md">
        <div className="mb-6 flex justify-center">
          <GridGuardLogo />
        </div>

        <div className="rounded-2xl border border-[#E5EAE7] bg-white p-7 shadow-card">
          <div className="mb-5">
            <h1 className="text-xl font-semibold text-[#17221D]">
              {mode === "signup" ? "Create Operator Account" : "Sign in to GRIDGUARD AI"}
            </h1>
            <p className="mt-1 text-xs text-[#4E6158]">
              {authConfig.firebase_enabled
                ? `Connected to Firebase Authentication (${authConfig.firebase_project_id || import.meta.env.VITE_FIREBASE_PROJECT_ID || "cloud"}) & Firestore rules.`
                : "Local development authentication mode (configure Firebase env vars for cloud auth)."}
            </p>
          </div>

          {errorMsg && (
            <div className="mb-4 flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-800">
              <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{errorMsg}</span>
            </div>
          )}

          {infoMsg && (
            <div className="mb-4 flex items-start gap-2 rounded-lg border border-[#A7F3D0] bg-[#ECFDF5] p-3 text-xs text-[#047857]">
              <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{infoMsg}</span>
            </div>
          )}

          <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
            {mode === "signup" && (
              <div>
                <label className="mb-1 block text-xs font-medium text-[#17221D]">Full Name</label>
                <input
                  type="text"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  placeholder="Grid Operations Specialist"
                  className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm focus:border-[#059669] focus:outline-none"
                />
              </div>
            )}

            <div>
              <label className="mb-1 block text-xs font-medium text-[#17221D]">Email Address</label>
              <input
                type="email"
                {...register("email")}
                placeholder="operator@gridguard.ai"
                className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm focus:border-[#059669] focus:outline-none"
              />
              {errors.email && (
                <p className="mt-1 text-xs text-red-600">{errors.email.message}</p>
              )}
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-[#17221D]">Password</label>
              <input
                type="password"
                {...register("password")}
                placeholder="••••••••••••"
                className="w-full rounded-lg border border-[#E5EAE7] px-3 py-2 text-sm focus:border-[#059669] focus:outline-none"
              />
              {errors.password && (
                <p className="mt-1 text-xs text-red-600">{errors.password.message}</p>
              )}
            </div>

            <button
              type="submit"
              disabled={isSubmitting}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-[#059669] px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-[#047857] disabled:opacity-60"
            >
              <KeyRound className="h-4 w-4" />
              {isSubmitting
                ? "Verifying..."
                : mode === "signup"
                ? "Create Firebase Account"
                : authConfig.firebase_enabled
                ? "Sign In with Firebase"
                : "Sign In"}
            </button>
          </form>

          {authConfig.firebase_enabled && (
            <div className="mt-4 text-center">
              <button
                type="button"
                onClick={() => setMode(mode === "login" ? "signup" : "login")}
                className="text-xs font-medium text-[#059669] hover:underline"
              >
                {mode === "login"
                  ? "Need an account? Register with Firebase Auth"
                  : "Already registered? Sign in"}
              </button>
            </div>
          )}

          {authConfig.local_demo_auth_enabled && authConfig.demo_accounts?.length > 0 && (
            <div className="mt-6 border-t border-[#E5EAE7] pt-4">
              <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-[#5A6D63]">
                One-Click Local Demo Profiles (Dev)
              </p>
              <div className="grid grid-cols-2 gap-2">
                {authConfig.demo_accounts.map((acc) => (
                  <button
                    key={acc.email}
                    type="button"
                    disabled={Boolean(demoBusy)}
                    onClick={() => loginDemoRole(acc.email)}
                    className="rounded-lg border border-[#E5EAE7] bg-[#FAFCFB] px-2.5 py-2 text-left text-xs transition-colors hover:border-[#059669] hover:bg-[#ECFDF5] disabled:opacity-60"
                  >
                    <span className="block font-semibold text-[#17221D]">
                      {demoBusy === acc.email ? "Signing in..." : acc.role}
                    </span>
                    <span className="block truncate text-[10px] text-[#5A6D63]">{acc.email}</span>
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

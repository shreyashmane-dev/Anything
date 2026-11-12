"use client";

import React, { useState } from "react";

interface AuthUser {
  id: string;
  email: string;
  role: string;
}

interface AuthenticationScreenProps {
  onAuthenticated: (user: AuthUser) => void;
  isTransitioning?: boolean;
}

export default function AuthenticationScreen({
  onAuthenticated,
  isTransitioning = false,
}: AuthenticationScreenProps) {
  const [tab, setTab] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("commander@fusion.local");
  const [password, setPassword] = useState("FusionCommander2026!");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [rememberMe, setRememberMe] = useState(true);
  const [isLoading, setIsLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const validateForm = (): boolean => {
    setErrorMsg(null);
    setSuccessMsg(null);

    const emailTrim = email.trim();
    if (!emailTrim || !emailTrim.includes("@") || !emailTrim.includes(".")) {
      setErrorMsg("Please enter a valid operator email address.");
      return false;
    }

    if (!password || password.length < 8) {
      setErrorMsg("Password must be at least 8 characters in length.");
      return false;
    }

    if (tab === "register" && password !== confirmPassword) {
      setErrorMsg("Passwords do not match. Please re-enter.");
      return false;
    }

    return true;
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!validateForm()) return;

    setIsLoading(true);
    setErrorMsg(null);

    const apiHost = typeof window !== "undefined" ? window.location.hostname || "localhost" : "localhost";

    try {
      const res = await fetch(`http://${apiHost}:8000/api/auth/login`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          origin: window.location.origin,
        },
        credentials: "include",
        body: JSON.stringify({
          email: email.trim(),
          password,
          remember_me: rememberMe,
        }),
      });

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Authentication rejected. Verify credentials.");
      }

      setSuccessMsg("Operator identity verified. Establishing neural bridge...");
      setTimeout(() => {
        onAuthenticated(data.user);
      }, 400);
    } catch (err: any) {
      setErrorMsg(err.message || "Unable to reach local authentication subsystem.");
    } finally {
      setIsLoading(false);
    }
  };

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!validateForm()) return;

    setIsLoading(true);
    setErrorMsg(null);

    const apiHost = typeof window !== "undefined" ? window.location.hostname || "localhost" : "localhost";

    try {
      const res = await fetch(`http://${apiHost}:8000/api/auth/register`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          origin: window.location.origin,
        },
        credentials: "include",
        body: JSON.stringify({
          email: email.trim(),
          password,
        }),
      });

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Registration failed. Account may already exist.");
      }

      setSuccessMsg("Operator account created successfully. Initializing session...");
      setTimeout(() => {
        onAuthenticated(data.user);
      }, 500);
    } catch (err: any) {
      setErrorMsg(err.message || "Failed to register local operator credentials.");
    } finally {
      setIsLoading(false);
    }
  };

  const handleQuickAccess = async () => {
    setIsLoading(true);
    setErrorMsg(null);
    const apiHost = typeof window !== "undefined" ? window.location.hostname || "localhost" : "localhost";
    try {
      const res = await fetch(`http://${apiHost}:8000/api/auth/guest`, {
        method: "POST",
        headers: { origin: window.location.origin },
        credentials: "include",
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Loopback quick access rejected.");
      }
      setSuccessMsg("Loopback session authorized. Initializing command cockpit...");
      setTimeout(() => {
        onAuthenticated(data.user);
      }, 400);
    } catch (err: any) {
      setErrorMsg(err.message || "Quick access failed.");
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div
      className={`auth-container ${isTransitioning ? "auth-exit" : ""}`}
      style={{
        position: "fixed",
        inset: 0,
        zIndex: 100,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        background: "radial-gradient(ellipse at 35% 30%, #1c0b18 0%, #091026 52%, #05060b 100%)",
        color: "#f4f7ff",
        fontFamily: "var(--font-display), -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
        overflow: "hidden",
        transition: "opacity 650ms cubic-bezier(0.16, 1, 0.3, 1), transform 650ms cubic-bezier(0.16, 1, 0.3, 1)",
      }}
    >
      {/* Crimson Red & Electric Blue Anime Ambient Glow Orbs */}
      <div
        style={{
          position: "absolute",
          top: "18%",
          left: "28%",
          transform: "translate(-50%, -50%)",
          width: 520,
          height: 380,
          background: "radial-gradient(circle, rgba(255, 30, 66, 0.24) 0%, rgba(225, 29, 72, 0.06) 52%, transparent 72%)",
          filter: "blur(68px)",
          pointerEvents: "none",
        }}
      />
      <div
        style={{
          position: "absolute",
          bottom: "12%",
          right: "18%",
          width: 480,
          height: 360,
          background: "radial-gradient(circle, rgba(0, 212, 255, 0.22) 0%, rgba(37, 99, 235, 0.08) 50%, transparent 72%)",
          filter: "blur(76px)",
          pointerEvents: "none",
        }}
      />

      {/* Subtle Geometric Background Grid Overlay */}
      <div
        style={{
          position: "absolute",
          inset: 0,
          backgroundImage: `
            linear-gradient(to right, rgba(255, 30, 66, 0.045) 1px, transparent 1px),
            linear-gradient(to bottom, rgba(0, 212, 255, 0.045) 1px, transparent 1px)
          `,
          backgroundSize: "48px 48px",
          pointerEvents: "none",
        }}
      />

      {/* Main Glassmorphic Authentication Card */}
      <div
        style={{
          position: "relative",
          width: "100%",
          maxWidth: 440,
          margin: "0 20px",
          padding: "36px 32px",
          background: "linear-gradient(155deg, rgba(18, 9, 22, 0.84) 0%, rgba(8, 15, 34, 0.86) 100%)",
          backdropFilter: "blur(28px) saturate(180%)",
          WebkitBackdropFilter: "blur(28px) saturate(180%)",
          borderRadius: 20,
          border: "1px solid rgba(0, 212, 255, 0.28)",
          boxShadow: "0 24px 60px -12px rgba(0, 0, 0, 0.78), 0 0 42px -10px rgba(255, 30, 66, 0.25), 0 0 42px -10px rgba(0, 212, 255, 0.22)",
          zIndex: 10,
          transition: "transform 400ms ease, opacity 400ms ease",
          transform: isTransitioning ? "scale(0.95) translateY(-8px)" : "scale(1) translateY(0)",
          opacity: isTransitioning ? 0 : 1,
        }}
      >
        {/* Branding & Tactical Emblem */}
        <div style={{ textAlign: "center", marginBottom: 26 }}>
          <div
            style={{
              display: "inline-flex",
              alignItems: "center",
              justifyContent: "center",
              width: 54,
              height: 54,
              borderRadius: 16,
              background: "linear-gradient(135deg, rgba(255, 30, 66, 0.28) 0%, rgba(0, 212, 255, 0.2) 100%)",
              border: "1px solid rgba(255, 30, 66, 0.52)",
              boxShadow: "0 0 24px rgba(255, 30, 66, 0.35), 0 0 20px rgba(0, 212, 255, 0.28)",
              marginBottom: 12,
            }}
          >
            <svg style={{ width: 26, height: 26, color: "#00d4ff" }} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8}>
              <path strokeLinecap="round" strokeLinejoin="round" d="M12 2L15.09 8.26L22 9.27L17 14.14L18.18 21.02L12 17.77L5.82 21.02L7 14.14L2 9.27L8.91 8.26L12 2Z" />
            </svg>
          </div>

          <h1
            style={{
              fontSize: 22,
              fontWeight: 700,
              letterSpacing: "0.14em",
              color: "#f8fafc",
              textTransform: "uppercase",
              margin: 0,
            }}
          >
            FUSION-AI
          </h1>
          <p
            style={{
              fontSize: 11,
              letterSpacing: "0.08em",
              color: "#93a3c7",
              marginTop: 4,
              textTransform: "uppercase",
              fontFamily: "monospace",
            }}
          >
            Tactical Operator Authentication
          </p>

          <div
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 6,
              padding: "4px 10px",
              borderRadius: 999,
              background: "rgba(255, 30, 66, 0.12)",
              border: "1px solid rgba(0, 212, 255, 0.32)",
              marginTop: 10,
              fontSize: 10,
              fontFamily: "monospace",
              color: "#00d4ff",
              letterSpacing: "0.05em",
            }}
          >
            <span style={{ width: 6, height: 6, borderRadius: "50%", background: "#ff1e42", boxShadow: "0 0 8px #ff1e42" }} />
            <span>LOCAL SECURE ENCLAVE</span>
          </div>
        </div>

        {/* Tab Switcher: Sign In / Create Account */}
        <div
          style={{
            display: "flex",
            background: "rgba(10, 14, 28, 0.72)",
            border: "1px solid rgba(0, 212, 255, 0.2)",
            borderRadius: 12,
            padding: 3,
            marginBottom: 20,
          }}
        >
          <button
            type="button"
            onClick={() => {
              setTab("login");
              setErrorMsg(null);
              setSuccessMsg(null);
            }}
            style={{
              flex: 1,
              padding: "8px 0",
              fontSize: 12,
              fontWeight: 600,
              borderRadius: 9,
              transition: "all 200ms ease",
              background: tab === "login" ? "linear-gradient(135deg, rgba(255, 30, 66, 0.26) 0%, rgba(0, 212, 255, 0.2) 100%)" : "transparent",
              color: tab === "login" ? "#f4f7ff" : "#93a3c7",
              border: tab === "login" ? "1px solid rgba(255, 30, 66, 0.48)" : "1px solid transparent",
            }}
          >
            Operator Sign In
          </button>
          <button
            type="button"
            onClick={() => {
              setTab("register");
              setErrorMsg(null);
              setSuccessMsg(null);
            }}
            style={{
              flex: 1,
              padding: "8px 0",
              fontSize: 12,
              fontWeight: 600,
              borderRadius: 9,
              transition: "all 200ms ease",
              background: tab === "register" ? "linear-gradient(135deg, rgba(255, 30, 66, 0.26) 0%, rgba(0, 212, 255, 0.2) 100%)" : "transparent",
              color: tab === "register" ? "#f4f7ff" : "#93a3c7",
              border: tab === "register" ? "1px solid rgba(0, 212, 255, 0.48)" : "1px solid transparent",
            }}
          >
            Register Operator
          </button>
        </div>

        {/* Notification / Alert Banners */}
        {errorMsg && (
          <div
            style={{
              padding: "10px 14px",
              borderRadius: 12,
              background: "rgba(239, 68, 68, 0.14)",
              border: "1px solid rgba(239, 68, 68, 0.35)",
              color: "#fca5a5",
              fontSize: 11,
              marginBottom: 16,
              display: "flex",
              alignItems: "center",
              gap: 8,
            }}
          >
            <span style={{ fontSize: 13 }}>⚠️</span>
            <span>{errorMsg}</span>
          </div>
        )}

        {successMsg && (
          <div
            style={{
              padding: "10px 14px",
              borderRadius: 12,
              background: "rgba(14, 165, 233, 0.15)",
              border: "1px solid rgba(56, 189, 248, 0.4)",
              color: "#7dd3fc",
              fontSize: 11,
              marginBottom: 16,
              display: "flex",
              alignItems: "center",
              gap: 8,
            }}
          >
            <span style={{ fontSize: 13 }}>✓</span>
            <span>{successMsg}</span>
          </div>
        )}

        {/* Credentials Form */}
        <form onSubmit={tab === "login" ? handleLogin : handleRegister} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          {/* Email Input */}
          <div>
            <label
              style={{
                display: "block",
                fontSize: 10,
                fontWeight: 600,
                letterSpacing: "0.06em",
                color: "#94a3b8",
                textTransform: "uppercase",
                marginBottom: 6,
                fontFamily: "monospace",
              }}
            >
              Operator Email
            </label>
            <div style={{ position: "relative" }}>
              <input
                type="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="commander@fusion.local"
                required
                disabled={isLoading}
                style={{
                  width: "100%",
                  padding: "11px 14px",
                  fontSize: 12,
                  background: "rgba(15, 23, 42, 0.75)",
                  border: "1px solid rgba(56, 189, 248, 0.2)",
                  borderRadius: 12,
                  color: "#f8fafc",
                  outline: "none",
                  transition: "border-color 200ms ease, box-shadow 200ms ease",
                }}
                onFocus={(e) => {
                  e.target.style.borderColor = "#38bdf8";
                  e.target.style.boxShadow = "0 0 0 3px rgba(14, 165, 233, 0.22)";
                }}
                onBlur={(e) => {
                  e.target.style.borderColor = "rgba(56, 189, 248, 0.2)";
                  e.target.style.boxShadow = "none";
                }}
              />
            </div>
          </div>

          {/* Password Input */}
          <div>
            <label
              style={{
                display: "block",
                fontSize: 10,
                fontWeight: 600,
                letterSpacing: "0.06em",
                color: "#94a3b8",
                textTransform: "uppercase",
                marginBottom: 6,
                fontFamily: "monospace",
              }}
            >
              Passphrase / Cipher Key
            </label>
            <div style={{ position: "relative" }}>
              <input
                type={showPassword ? "text" : "password"}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••••••"
                required
                disabled={isLoading}
                style={{
                  width: "100%",
                  padding: "11px 40px 11px 14px",
                  fontSize: 12,
                  background: "rgba(15, 23, 42, 0.75)",
                  border: "1px solid rgba(56, 189, 248, 0.2)",
                  borderRadius: 12,
                  color: "#f8fafc",
                  outline: "none",
                  transition: "border-color 200ms ease, box-shadow 200ms ease",
                }}
                onFocus={(e) => {
                  e.target.style.borderColor = "#38bdf8";
                  e.target.style.boxShadow = "0 0 0 3px rgba(14, 165, 233, 0.22)";
                }}
                onBlur={(e) => {
                  e.target.style.borderColor = "rgba(56, 189, 248, 0.2)";
                  e.target.style.boxShadow = "none";
                }}
              />
              <button
                type="button"
                onClick={() => setShowPassword(!showPassword)}
                style={{
                  position: "absolute",
                  right: 12,
                  top: "50%",
                  transform: "translateY(-50%)",
                  color: "#64748b",
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  padding: 2,
                }}
                title={showPassword ? "Hide passphrase" : "Show passphrase"}
              >
                {showPassword ? (
                  <svg style={{ width: 16, height: 16 }} fill="none" stroke="currentColor" strokeWidth={1.8} viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" d="M13.875 18.825A10.05 10.05 0 0112 19c-4.478 0-8.268-2.943-9.543-7a9.97 9.97 0 011.563-3.029m5.858.908a3 3 0 114.243 4.243M9.878 9.878l4.242 4.242M9.88 9.88l-3.29-3.29m7.532 7.532l3.29 3.29M3 3l18 18" />
                  </svg>
                ) : (
                  <svg style={{ width: 16, height: 16 }} fill="none" stroke="currentColor" strokeWidth={1.8} viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
                    <path strokeLinecap="round" strokeLinejoin="round" d="M2.458 12C3.732 7.943 7.523 5 12 5c4.478 0 8.268 2.943 9.542 7-1.274 4.057-5.064 7-9.542 7-4.477 0-8.268-2.943-9.542-7z" />
                  </svg>
                )}
              </button>
            </div>
          </div>

          {/* Confirm Password (Register mode only) */}
          {tab === "register" && (
            <div>
              <label
                style={{
                  display: "block",
                  fontSize: 10,
                  fontWeight: 600,
                  letterSpacing: "0.06em",
                  color: "#94a3b8",
                  textTransform: "uppercase",
                  marginBottom: 6,
                  fontFamily: "monospace",
                }}
              >
                Confirm Passphrase
              </label>
              <input
                type={showPassword ? "text" : "password"}
                value={confirmPassword}
                onChange={(e) => setConfirmPassword(e.target.value)}
                placeholder="Re-enter cipher key"
                required
                disabled={isLoading}
                style={{
                  width: "100%",
                  padding: "11px 14px",
                  fontSize: 12,
                  background: "rgba(15, 23, 42, 0.75)",
                  border: "1px solid rgba(56, 189, 248, 0.2)",
                  borderRadius: 12,
                  color: "#f8fafc",
                  outline: "none",
                }}
              />
            </div>
          )}

          {/* Remember Me Checkbox */}
          {tab === "login" && (
            <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", marginTop: 2 }}>
              <label style={{ display: "flex", alignItems: "center", gap: 8, cursor: "pointer", fontSize: 11, color: "#94a3b8" }}>
                <input
                  type="checkbox"
                  checked={rememberMe}
                  onChange={(e) => setRememberMe(e.target.checked)}
                  style={{
                    accentColor: "#0ea5e9",
                    cursor: "pointer",
                    width: 14,
                    height: 14,
                    borderRadius: 4,
                  }}
                />
                <span>Remember this terminal session</span>
              </label>
            </div>
          )}

          {/* Submit Action Button */}
          <button
            type="submit"
            disabled={isLoading}
            style={{
              width: "100%",
              marginTop: 6,
              padding: "12px 16px",
              background: "linear-gradient(135deg, #ff1e42 0%, #2563eb 100%)",
              border: "1px solid rgba(0, 212, 255, 0.48)",
              borderRadius: 12,
              color: "#ffffff",
              fontSize: 12,
              fontWeight: 700,
              letterSpacing: "0.06em",
              textTransform: "uppercase",
              boxShadow: "0 8px 24px -4px rgba(255, 30, 66, 0.45), 0 0 18px rgba(0, 212, 255, 0.28)",
              transition: "all 200ms ease",
              cursor: isLoading ? "not-allowed" : "pointer",
              opacity: isLoading ? 0.7 : 1,
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              gap: 8,
            }}
          >
            {isLoading ? (
              <>
                <span
                  style={{
                    width: 14,
                    height: 14,
                    border: "2px solid #ffffff",
                    borderTopColor: "transparent",
                    borderRadius: "50%",
                    display: "inline-block",
                    animation: "spin 0.8s linear infinite",
                  }}
                />
                <span>Authenticating Enclave...</span>
              </>
            ) : (
              <span>{tab === "login" ? "Verify & Unlock FUSION-AI" : "Commit Operator Registration"}</span>
            )}
          </button>
        </form>

        {/* Local Fast Loopback Access Option */}
        <div style={{ marginTop: 20, paddingTop: 16, borderTop: "1px solid rgba(56, 189, 248, 0.12)", textAlign: "center" }}>
          <button
            type="button"
            onClick={handleQuickAccess}
            disabled={isLoading}
            style={{
              fontSize: 11,
              color: "#38bdf8",
              fontFamily: "monospace",
              background: "transparent",
              border: "none",
              cursor: "pointer",
              opacity: 0.85,
              textDecoration: "underline",
              transition: "opacity 200ms ease",
            }}
            onMouseEnter={(e) => (e.currentTarget.style.opacity = "1")}
            onMouseLeave={(e) => (e.currentTarget.style.opacity = "0.85")}
          >
            ⚡ Quick Local Access (Loopback Session)
          </button>
          <div style={{ fontSize: 10, color: "#64748b", marginTop: 4 }}>
            Local cryptographic verification · Zero cloud identity dependencies
          </div>
        </div>
      </div>
    </div>
  );
}


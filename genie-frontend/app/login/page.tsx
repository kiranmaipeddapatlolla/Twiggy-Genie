
"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import type { FormEvent } from "react";

export default function LoginPage() {
  const router = useRouter();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleLogin(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();

    if (loading) return;

    setError("");
    setLoading(true);

    try {
      const response = await fetch("/api/login", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          email: email.trim(),
          password,
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(
          data.detail || data.error || "Invalid email or password."
        );
      }

      if (!data.token) {
        throw new Error("Login successful, but authentication token is missing.");
      }

      // Save authentication token
      localStorage.setItem("accessToken", data.token);

      // Navigate to homepage
      router.replace("/");
      router.refresh();

    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Something went wrong. Please try again."
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="flex min-h-screen items-center justify-center bg-[#fffaf5] px-4">
      <div className="w-full max-w-md rounded-2xl border bg-white p-8 shadow-lg">

        <h1 className="text-center text-3xl font-bold text-orange-600">
          🍔 Twiggy Genie
        </h1>

        <h2 className="mt-6 text-center text-2xl font-bold">
          Welcome Back!
        </h2>

        <p className="mt-2 text-center text-gray-500">
          Login to continue ordering your favourite food.
        </p>

        <form onSubmit={handleLogin} className="mt-8 space-y-5">

          <div>
            <label className="mb-2 block font-medium">
              Email
            </label>

            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              autoComplete="email"
              placeholder="Enter your registered email"
              className="w-full rounded-xl border px-4 py-3 outline-none focus:border-orange-500"
            />
          </div>

          <div>
            <label className="mb-2 block font-medium">
              Password
            </label>

            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              autoComplete="current-password"
              placeholder="Enter your password"
              className="w-full rounded-xl border px-4 py-3 outline-none focus:border-orange-500"
            />
          </div>

          {error && (
            <p className="rounded-lg bg-red-50 p-3 text-sm text-red-600">
              {error}
            </p>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-xl bg-orange-500 py-3 font-semibold text-white hover:bg-orange-600 disabled:cursor-not-allowed disabled:bg-gray-300"
          >
            {loading ? "Logging in..." : "Login"}
          </button>

        </form>

        <button
          onClick={() => router.push("/")}
          className="mt-5 w-full text-sm text-orange-600 hover:underline"
        >
          Back to Home
        </button>

        <p className="mt-5 text-center text-sm text-gray-500">
          Don't have an account?{" "}
          <button
            onClick={() => router.push("/register")}
            className="font-semibold text-orange-600 hover:underline"
          >
            Sign Up
          </button>
        </p>

      </div>
    </main>
  );
}

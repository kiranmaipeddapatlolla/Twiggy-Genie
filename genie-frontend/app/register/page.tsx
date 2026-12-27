"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

export default function RegisterPage() {
  const router = useRouter();

  const [form, setForm] = useState({
    name: "",
    email: "",
    password: "",
    diet: "veg",
    allergens: "",
    city: "",
    address: "",
    default_budget: "500",
  });

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  function handleChange(
    e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>
  ) {
    setForm({
      ...form,
      [e.target.name]: e.target.value,
    });
  }

  async function handleRegister(e: React.FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    setSuccess("");
    setLoading(true);

    try {
      const response = await fetch("/api/register", {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          ...form,
          allergens: form.allergens
            .split(",")
            .map((item) => item.trim().toLowerCase())
            .filter(Boolean),
          default_budget: Number(form.default_budget),
          address: form.address.trim() || null,
        }),
      });

      const data = await response.json();

      if (!response.ok) {
        throw new Error(data.detail || "Registration failed.");
      }

      setSuccess("Registration successful! Redirecting to login...");

      setTimeout(() => {
        router.push("/login");
      }, 1500);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Something went wrong."
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="min-h-screen bg-[#fffaf5] px-4 py-10">
      <div className="mx-auto max-w-xl rounded-2xl border bg-white p-8 shadow-lg">
        <h1 className="text-center text-3xl font-bold text-orange-600">
          🍔 Twiggy Genie
        </h1>

        <h2 className="mt-5 text-center text-2xl font-bold">
          Create Your Account
        </h2>

        <p className="mt-2 text-center text-gray-500">
          Join Twiggy Genie and discover your favourite food!
        </p>

        <form onSubmit={handleRegister} className="mt-8 space-y-4">
          <div>
            <label className="mb-2 block font-medium">Full Name</label>
            <input
              name="name"
              value={form.name}
              onChange={handleChange}
              required
              minLength={2}
              maxLength={100}
              placeholder="Enter your name"
              className="w-full rounded-xl border px-4 py-3 outline-none focus:border-orange-500"
            />
          </div>

          <div>
            <label className="mb-2 block font-medium">Email</label>
            <input
              type="email"
              name="email"
              value={form.email}
              onChange={handleChange}
              required
              placeholder="Enter your email"
              className="w-full rounded-xl border px-4 py-3 outline-none focus:border-orange-500"
            />
          </div>

          <div>
            <label className="mb-2 block font-medium">Password</label>
            <input
              type="password"
              name="password"
              value={form.password}
              onChange={handleChange}
              required
              minLength={8}
              maxLength={128}
              placeholder="Create a password (minimum 8 characters)"
              className="w-full rounded-xl border px-4 py-3 outline-none focus:border-orange-500"
            />
          </div>

          <div>
            <label className="mb-2 block font-medium">Diet Preference</label>
            <select
              name="diet"
              value={form.diet}
              onChange={handleChange}
              className="w-full rounded-xl border bg-white px-4 py-3 outline-none focus:border-orange-500"
            >
              <option value="veg">Vegetarian</option>
              <option value="jain">Jain</option>
              <option value="eggetarian">Eggetarian</option>
              <option value="nonveg">Non-Vegetarian</option>
            </select>
          </div>

          <div>
            <label className="mb-2 block font-medium">
              Allergens (comma separated)
            </label>
            <input
              name="allergens"
              value={form.allergens}
              onChange={handleChange}
              placeholder="Example: peanuts, dairy, gluten"
              className="w-full rounded-xl border px-4 py-3 outline-none focus:border-orange-500"
            />
          </div>

          <div>
            <label className="mb-2 block font-medium">City</label>
            <input
              name="city"
              value={form.city}
              onChange={handleChange}
              required
              placeholder="Example: Bengaluru"
              className="w-full rounded-xl border px-4 py-3 outline-none focus:border-orange-500"
            />
          </div>

          <div>
            <label className="mb-2 block font-medium">
              Delivery Address
            </label>
            <input
              name="address"
              value={form.address}
              onChange={handleChange}
              placeholder="Enter your delivery address"
              className="w-full rounded-xl border px-4 py-3 outline-none focus:border-orange-500"
            />
          </div>

          <div>
            <label className="mb-2 block font-medium">
              Default Food Budget (₹)
            </label>
            <input
              type="number"
              name="default_budget"
              value={form.default_budget}
              onChange={handleChange}
              required
              min="1"
              step="1"
              className="w-full rounded-xl border px-4 py-3 outline-none focus:border-orange-500"
            />
          </div>

          {error && (
            <p className="text-sm text-red-600">{error}</p>
          )}

          {success && (
            <p className="text-sm text-green-600">{success}</p>
          )}

          <button
            type="submit"
            disabled={loading}
            className="w-full rounded-xl bg-orange-500 py-3 font-semibold text-white hover:bg-orange-600 disabled:bg-gray-300"
          >
            {loading ? "Creating Account..." : "Register"}
          </button>
        </form>

        <p className="mt-6 text-center text-sm text-gray-600">
          Already have an account?{" "}
          <button
            onClick={() => router.push("/login")}
            className="font-semibold text-orange-600 hover:underline"
          >
            Login
          </button>
        </p>

        <button
          onClick={() => router.push("/")}
          className="mt-4 w-full text-sm text-gray-500 hover:underline"
        >
          Back to Home
        </button>
      </div>
    </main>
  );
}
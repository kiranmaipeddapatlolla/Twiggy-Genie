
"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

type UserProfile = {
  id: number;
  name: string;
  email: string;
  diet: string;
  allergens: string[];
  city: string;
  address: string | null;
  default_budget: number;
};

export default function ProfilePage() {
  const router = useRouter();

  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    async function loadProfile() {
      try {
        const token = localStorage.getItem("accessToken");

        if (!token) {
          router.replace("/login");
          return;
        }

        const response = await fetch("/api/me", {
          method: "GET",
          headers: {
            Authorization: `Bearer ${token}`,
          },
          cache: "no-store",
        });

        if (response.status === 401) {
          localStorage.removeItem("accessToken");
          router.replace("/login");
          return;
        }

        const data = await response.json();

        if (!response.ok) {
          throw new Error(
            data.detail || "Unable to load profile."
          );
        }

        if (!data.user) {
          throw new Error("Profile information was not found.");
        }

        setUser(data.user);
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : "Something went wrong."
        );
      } finally {
        setLoading(false);
      }
    }

    loadProfile();
  }, [router]);

  if (loading) {
    return (
      <main style={{ padding: 30 }}>
        Loading profile...
      </main>
    );
  }

  if (error) {
    return (
      <main style={{ padding: 30 }}>
        <p style={{ color: "red" }}>{error}</p>
        <button onClick={() => router.push("/")}>
          Back to Home
        </button>
      </main>
    );
  }

  if (!user) return null;

  const fields: [string, string][] = [
    ["Full Name", user.name || "Not provided"],
    ["Email", user.email || "Not provided"],
    ["Dietary Preference", user.diet || "Not provided"],
    ["City", user.city || "Not provided"],
    ["Delivery Address", user.address || "Not provided"],
    [
      "Default Budget",
      `₹${Number(user.default_budget || 0).toFixed(2)}`,
    ],
    [
      "Food Allergies",
      user.allergens?.length
        ? user.allergens.join(", ")
        : "No allergies listed",
    ],
  ];

  return (
    <main
      style={{
        maxWidth: 750,
        margin: "40px auto",
        padding: 24,
        fontFamily: "Arial, sans-serif",
        color: "#222",
      }}
    >
      <button
        onClick={() => router.push("/")}
        style={{
          marginBottom: 25,
          padding: "10px 18px",
          borderRadius: 8,
          border: "none",
          background: "#f97316",
          color: "white",
          cursor: "pointer",
        }}
      >
        ← Back to Home
      </button>

      <h1 style={{ fontSize: 30, fontWeight: "bold" }}>
        My Profile
      </h1>

      <p style={{ color: "#777", marginBottom: 25 }}>
        Your Twiggy Genie account information
      </p>

      <section
        style={{
          border: "1px solid #ddd",
          borderRadius: 14,
          padding: 24,
          background: "#fff",
        }}
      >
        <div
          style={{
            width: 75,
            height: 75,
            borderRadius: "50%",
            background: "#6d28d9",
            color: "white",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            fontSize: 30,
            fontWeight: "bold",
            marginBottom: 15,
          }}
        >
          {user.name?.charAt(0).toUpperCase() || "U"}
        </div>

        <h2 style={{ fontSize: 23, fontWeight: "bold" }}>
          {user.name}
        </h2>

        <p style={{ color: "#777", marginBottom: 25 }}>
          User ID: {user.id}
        </p>

        {fields.map(([label, value]) => (
          <div
            key={label}
            style={{
              padding: "15px 0",
              borderTop: "1px solid #eee",
            }}
          >
            <p style={{ color: "#777", fontSize: 13 }}>
              {label}
            </p>

            <p style={{ fontSize: 16, fontWeight: 500 }}>
              {value}
            </p>
          </div>
        ))}
      </section>
    </main>
  );
}

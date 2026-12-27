
"use client";

import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";

type CartItem = {
  dish_id: string;
  name?: string;
  dish_name?: string;
  quantity: number;
  price: number;
  subtotal?: number;
};

export default function CartPage() {
  const router = useRouter();

  const [items, setItems] = useState<CartItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    async function loadCart() {
      try {
        const token = localStorage.getItem("accessToken");

        if (!token) {
          router.replace("/login");
          return;
        }

        const response = await fetch("/api/cart", {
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

        const responseText = await response.text();
        let data: any = {};

        if (responseText.trim()) {
          try {
            data = JSON.parse(responseText);
          } catch {
            throw new Error(
              `Cart API returned invalid JSON. Status: ${response.status}`
            );
          }
        }

        if (!response.ok) {
          throw new Error(
            data.detail || data.error || "Unable to load cart."
          );
        }

        if (!responseText.trim()) {
          throw new Error("Cart API returned an empty response.");
        }

        const cartItems = data.items || data.cart?.items || [];

        if (!Array.isArray(cartItems)) {
          throw new Error("Invalid cart data received from server.");
        }

        setItems(cartItems);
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

    loadCart();
  }, [router]);

  const total = items.reduce(
    (sum, item) =>
      sum + Number(item.subtotal ?? item.price * item.quantity),
    0
  );

  if (loading) {
    return (
      <main className="flex min-h-screen items-center justify-center bg-gradient-to-br from-orange-50 via-amber-50 to-orange-100">
        <div className="rounded-2xl bg-white p-8 text-center shadow-lg">
          <div className="mb-3 text-4xl">🍲</div>
          <p className="font-semibold text-orange-700">
            Loading your delicious cart...
          </p>
        </div>
      </main>
    );
  }

  return (
    <main className="relative min-h-screen overflow-hidden bg-gradient-to-br from-orange-50 via-amber-50 to-orange-100 px-4 py-8 sm:px-6">

      {/* Decorative background circles */}
      <div className="pointer-events-none absolute -left-24 top-20 h-72 w-72 rounded-full bg-orange-200/40 blur-3xl" />
      <div className="pointer-events-none absolute -right-24 bottom-10 h-80 w-80 rounded-full bg-yellow-200/50 blur-3xl" />

      <div className="relative mx-auto max-w-4xl">

        {/* Header */}
        <button
          onClick={() => router.push("/")}
          className="mb-8 rounded-xl border border-orange-200 bg-white/80 px-5 py-3 font-semibold text-orange-700 shadow-sm transition hover:bg-orange-100"
        >
          ← Back to Home
        </button>

        <div className="mb-8 text-center">
          <div className="mb-3 text-5xl">🛒</div>

          <h1 className="text-4xl font-extrabold text-gray-800">
            My Cart
          </h1>

          <p className="mt-2 text-gray-600">
            Review your selected food items.
          </p>

          <div className="mx-auto mt-4 h-1.5 w-20 rounded-full bg-orange-500" />
        </div>

        {/* Error */}
        {error && (
          <div className="mb-5 rounded-2xl border border-red-200 bg-red-50 p-5 text-center text-red-600 shadow-sm">
            {error}
          </div>
        )}

        {/* Empty cart */}
        {!error && items.length === 0 && (
          <div className="rounded-3xl border border-orange-100 bg-white/90 p-10 text-center shadow-xl backdrop-blur-sm">
            <div className="mb-5 text-7xl">🍽️</div>

            <h2 className="text-2xl font-bold text-gray-800">
              Your cart is empty!
            </h2>

            <p className="mt-2 text-gray-500">
              Looks like you haven't added any delicious food yet.
            </p>

            <button
              onClick={() => router.push("/")}
              className="mt-7 rounded-xl bg-gradient-to-r from-orange-500 to-orange-600 px-7 py-3 font-bold text-white shadow-lg transition hover:scale-105 hover:from-orange-600 hover:to-red-500"
            >
              Explore Food 🍕
            </button>
          </div>
        )}

        {/* Cart items */}
        {items.length > 0 && (
          <section className="space-y-5">

            {items.map((item, index) => (
              <div
                key={item.dish_id || index}
                className="flex items-center justify-between gap-4 rounded-2xl border border-orange-100 bg-white/90 p-5 shadow-md backdrop-blur-sm transition hover:-translate-y-1 hover:shadow-lg"
              >
                <div className="flex items-center gap-4">
                  <div className="flex h-14 w-14 items-center justify-center rounded-xl bg-orange-100 text-3xl">
                    🍛
                  </div>

                  <div>
                    <h2 className="font-bold text-gray-800">
                      {item.name || item.dish_name || item.dish_id}
                    </h2>

                    <p className="mt-1 text-sm text-gray-500">
                      Quantity: {item.quantity}
                    </p>
                  </div>
                </div>

                <p className="whitespace-nowrap font-bold text-orange-600">
                  ₹
                  {Number(
                    item.subtotal ?? item.price * item.quantity
                  ).toFixed(2)}
                </p>
              </div>
            ))}

            {/* Total */}
            <div className="rounded-2xl border border-orange-200 bg-white p-6 shadow-lg">
              <div className="flex items-center justify-between">
                <span className="text-lg font-semibold text-gray-700">
                  Total Amount
                </span>

                <span className="text-2xl font-extrabold text-orange-600">
                  ₹{total.toFixed(2)}
                </span>
              </div>

              <div className="mt-5 border-t border-dashed border-orange-200 pt-4">
                <p className="text-center text-sm text-gray-500">
                  ❤️ Fresh food, delivered with care by Twiggy Genie.
                </p>
              </div>
            </div>

          </section>
        )}

        <footer className="mt-10 pb-4 text-center text-sm text-gray-500">
          © 2026 Twiggy Genie | Delicious food, happy moments 🍴
        </footer>

      </div>
    </main>
  );
}
